"""Offline profile comparison calibrated with a completed recorded stand test.

Observed gaps include storage, OS and scheduler waiting; use them only as
timing proxies. No claim that stand reply times apply during movement.
"""
import argparse
import json
import math
from pathlib import Path
import statistics
from . import kwp_long_logger as l, schedule_study as s, recording_sync

BALANCED={"010D":2.5,"010C":2.5,"0104":7,"010B":6,"0111":9,"0105":12}


def quantile(values,fraction):
    values=sorted(values)
    if not values:raise ValueError("Missing timing observations")
    return values[math.floor((len(values)-1)*fraction)]


def timing(rows,events):
    requested=l.profile_periods(l.PREP_PROFILE)
    replies={k:[] for k in requested}
    traffic=[]
    for r in rows:
        k=r["command"]
        if k not in replies:continue
        start,end=r["elapsed_s"],r["response_elapsed_s"]
        if r["status"]!="ok" or not math.isfinite(start) or not math.isfinite(end) or not 0<=start<=end:
            raise ValueError("Successful timed observations required")
        replies[k].append(round(end-start,3))
        traffic.append((start,end))
    volt=[]
    for event in events:
        if event["event"]!="voltage_check":continue
        start,end=event["started_elapsed_s"],event["elapsed_s"]
        if event["accepted"] is not True or not math.isfinite(start) or not math.isfinite(end) or not 0<=start<=end:
            raise ValueError("Accepted timed voltage observations required")
        volt.append(round(end-start,3))
        traffic.append((start,end))
    if any(len(v)<5 for v in replies.values()) or len(volt)<4:
        raise ValueError("Insufficient measured timing")
    traffic.sort()
    gaps=[round(b[0]-a[1],3) for a,b in zip(traffic,traffic[1:])]
    if not gaps or min(gaps)<l.PREP_PAUSE:raise ValueError("Observed pause invalid")
    return {"reply_median_s":{k:statistics.median(v) for k,v in replies.items()},
            "reply_p95_s":{k:quantile(v,.95) for k,v in replies.items()},
            "reply_max_s":{k:max(v) for k,v in replies.items()},
            "voltage_median_s":statistics.median(volt),
            "voltage_p95_s":quantile(volt,.95),
            "gap_p10_s":quantile(gaps,.1),"gap_median_s":statistics.median(gaps),
            "minimum_observed_gap_s":min(gaps)}


class OfflineSchedule(l.CapacitySchedule):
    """Stable offline budget sum; leave the live scheduler unchanged."""
    def _budget(self):
        demand=math.fsum(1/p for p in self.active.values())
        self.scale=max(1.,self.service_s*demand/l.UTILIZATION)

    def due(self,cmd):
        return round(super().due(cmd),6)


def model(periods,t,seconds,scenario):
    if scenario not in ("median","slower"):raise ValueError("Unknown timing scenario")
    latency=t["reply_median_s" if scenario=="median" else "reply_p95_s"]
    voltage=t["voltage_median_s" if scenario=="median" else "voltage_p95_s"]
    # Observed low/median gaps are proxies, not separately measured fsync costs.
    pause=t["gap_p10_s" if scenario=="median" else "gap_median_s"]
    if set(periods)!=set(latency) or pause<l.PREP_PAUSE:
        raise ValueError("Invalid measured model inputs")
    schedule=OfflineSchedule(periods,0.)
    now=0.;next_allowed=pause;next_voltage=l.PREP_VOLTAGE_INTERVAL
    times={k:[] for k in periods}
    checks=0
    while now<seconds:
        cmd,due=schedule.next(now)
        earliest=max(due,next_allowed,now)
        is_voltage=bool(schedule.last) and max(next_voltage,next_allowed,now)<=earliest
        started=max(next_voltage,next_allowed,now) if is_voltage else earliest
        if started>=seconds:break
        end=round(started+(voltage if is_voltage else latency[cmd]),6)
        if is_voltage:
            checks+=1
            next_voltage=round(end+l.PREP_VOLTAGE_INTERVAL,6)
        else:
            times[cmd].append(started)
            schedule.observe(cmd,started,latency[cmd]+pause)
        next_allowed=round(end+pause,6)
        now=end
    return {"requests":sum(map(len,times.values())),"voltage_checks":checks,"pause_proxy_s":pause,
            "channels":{k:{"samples":len(points),
                           "mean_interval_s":statistics.mean([b-a for a,b in zip(points,points[1:])]) if len(points)>1 else None,
                           "max_interval_s":max((b-a for a,b in zip(points,points[1:])),default=None)}
                        for k,points in times.items()}}


def review(path):
    p=Path(path)
    q,_=l.analyze(p)
    result=q["result"]
    if (q["kind"]!="recorded" or q.get("test_scope")!=l.ENDURANCE_SCOPE
            or q["target"]!="7A" or result is None or result["status"]!="duration_limit"
            or result["close_confirmed"] is not True or q["statuses"]!={"ok":q["requests"]}):
        raise ValueError("Select completed recorded endurance session")
    rows,_=l.read_measurements(p)
    events=[json.loads(line) for line in (p/"events.jsonl").read_text().splitlines()]
    t=timing(rows,events)
    seconds=result["measurement_window_s"]
    profiles={**s.PROFILES,"balanced_candidate":BALANCED}
    return {"schema":"jodiag.measured_schedule.v1","source_key":recording_sync.source_key(p),
            "kind":"simulation","reference_kind":"recorded","virtual_seconds":seconds,
            "timing":t,"observed_intervals":q["intervals"],"observed_requests":q["requests"],
            "models":[{"profile":name,"scenario":scenario,**model(periods,t,seconds,scenario)}
                      for scenario in ("median","slower") for name,periods in profiles.items()],
            "vehicle_requests_sent":0,"road_qualified":False,
            "note":"Stand timing proxies; no live profile change, no prediction of moving ECU behavior."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session",type=Path)
    print(json.dumps(review(parser.parse_args().session),indent=2,allow_nan=False))

if __name__=="__main__":main()
