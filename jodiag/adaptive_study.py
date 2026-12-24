"""Offline-only adaptive channel-priority experiment.

Use only observations available at the time of each simulated request.
CSV frame times are historical display times, not ECU sample times.
No serial access, live profile changes or driving qualification.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import json
import math
import statistics

from . import icarsoft_import as i, kwp_long_logger as l, schedule_study as study

# Explicit display labels and units, not a manufacturer PID mapping.
INPUTS={"010D":("FAHRGESCHW","km/h"),"010C":("Motordrehzahl","rpm"),
        "0105":("KÜHLFLÜSSIGKEITSTEMPERATUR","degC"),
        "010B":("DRUCK KOLLEKTOR","mbar")}
SPEED="010D"; RPM="010C"; TEMP="0105"
MAX_FRAME_AGE=2.
MIN_DWELL=12.
DYNAMIC_HOLD=15.
# Planning heuristics only, not fault criteria or OEM temperature targets.
WARM_THRESHOLD=65.
MAX_AGE={SPEED:10.,RPM:10.,TEMP:45.}


class Trace:
    def __init__(self,frames,kind):
        if not frames or len(frames)>100000:
            raise ValueError("Invalid trace size")
        self.times=[f[0] for f in frames]
        if (self.times[0]!=0 or any(not math.isfinite(t) for t in self.times)
                or any(b<a for a,b in zip(self.times,self.times[1:]))
                or not 60<=self.times[-1]<=14400):
            raise ValueError("Expected 60–14400 s ordered trace")
        self.frames=frames
        self.kind=kind
    def at(self,cmd,t):
        j=bisect_right(self.times,t)-1
        if j<0 or t-self.times[j]>MAX_FRAME_AGE:return None
        return self.frames[j][1].get(cmd)


def csv_trace(path):
    report=i.csv_record(path)
    frames=report["frames"]
    origin=frames[0]["time_s"]
    selected={}
    for pid,(label,unit) in INPUTS.items():
        matches=[c for c in frames[0]["channels"] if c["label"]==label and c["unit"]==unit]
        if len(matches)!=1:raise ValueError("Missing or ambiguous source channel: "+label)
        selected[pid]=matches[0]["id"]
    result=[]
    for f in frames:
        by_id={c["id"]:c for c in f["channels"]}
        row={}
        for pid,cid in selected.items():
            c=by_id[cid]
            if (c["label"],c["unit"])!=INPUTS[pid]:raise ValueError("Channel identity changed")
            v=c["value"]
            if v is not None:
                # Unit conversion only. No inferred motor load or throttle unit.
                row[pid]=v/10 if pid=="010B" else v
        result.append((f["time_s"]-origin,row))
    trace=Trace(result,"external_historical_recording")
    trace.sha=report["source_sha256"]
    return trace


def synthetic_trace(seconds=900):
    if type(seconds) is not int or not 60<=seconds<=14400:raise ValueError("Invalid duration")
    frames=[]
    for t in range(seconds+1):
        phase=t%180
        speed=min(60,max(0,(phase-30)*2),max(0,(155-phase)*3))
        rpm=800+speed*27
        # Artificial operating pattern, not a Clio model.
        frames.append((t,{SPEED:speed,RPM:rpm,TEMP:min(82,30+t*.09),
                         "0104":20+speed/2,"010B":30+speed/3,"0111":5+speed/3}))
    return Trace(frames,"synthetic")


class Planner:
    def __init__(self):
        self.state="baseline"
        self.last_switch=0.
        self.dynamic_until=0.
        self.samples={}
        self.transitions=[]
    def observe(self,cmd,value,t):
        if cmd not in MAX_AGE:return
        old=self.samples.get(cmd)
        if value is None or not math.isfinite(value):
            self.samples.pop(cmd,None);return
        if (cmd==SPEED and value<0) or (cmd==RPM and value<0):
            self.samples.pop(cmd,None);return
        if old is not None and cmd in (SPEED,RPM):
            dt=t-old[0]
            threshold=5 if cmd==SPEED else 300
            if 0<dt<=8 and abs(value-old[1])>=threshold:
                self.dynamic_until=t+DYNAMIC_HOLD
        self.samples[cmd]=(t,value)
    def update(self,t):
        fresh=all(k in self.samples and 0<=t-self.samples[k][0]<=age for k,age in MAX_AGE.items())
        running=fresh and self.samples[RPM][1]>0
        if not running:
            if all(k in self.samples for k in MAX_AGE) or self.state!="baseline":
                self.dynamic_until=0.
            desired="baseline"
        elif t<self.dynamic_until:desired="dynamics_priority"
        elif self.samples[TEMP][1]<WARM_THRESHOLD:desired="temperature_priority"
        else:desired="baseline"
        # Stale/engine-off data falls back immediately. Other changes dwell.
        if desired!=self.state and (not running or t-self.last_switch>=MIN_DWELL):
            self.state=desired;self.last_switch=t
            self.transitions.append({"elapsed_s":t,"profile":desired})
        return self.state


class StudySchedule(study.OfflineSchedule):
    def reweight(self,profile,periods=None):
        periods=study.PROFILES[profile] if periods is None else periods
        if set(periods)!=set(self.active):raise ValueError("Channel set changed")
        self.active=dict(periods)
        self._budget()


def replay(trace,scenario="nominal",adaptive=True,*,events=False):
    if (scenario not in study.SCENARIOS or type(adaptive) is not bool
            or type(events) is not bool or events and not adaptive):
        raise ValueError("Invalid study option")
    schedule=StudySchedule(study.PROFILES["baseline"],0.)
    planner=Planner()
    event_planner=None
    if events:
        from .event_study import EventPlanner
        event_planner=EventPlanner()
    end_time=trace.times[-1]
    now=0.;next_allowed=l.PREP_PAUSE;next_voltage=l.PREP_VOLTAGE_INTERVAL
    times={k:[] for k in schedule.active}
    missing=Counter();profiles=Counter()
    requests=voltage_checks=0;previous_end=0.;min_pause=None
    while now<end_time:
        state=planner.update(now) if adaptive else "baseline"
        periods=None
        if event_planner is not None:
            state,periods=event_planner.priority(now,state,planner.samples)
        schedule.reweight(state,periods)
        choice=schedule.next(now)
        if event_planner is not None:
            choice=event_planner.choose(schedule,max(now,next_allowed),choice)
        cmd,due=choice
        earliest=max(due,next_allowed,now)
        voltage=max(next_voltage,next_allowed,now)<=earliest and bool(schedule.last)
        started=max(next_voltage,next_allowed,now) if voltage else earliest
        if started>=end_time:break
        gap=started-previous_end
        min_pause=gap if min_pause is None else min(min_pause,gap)
        if voltage:
            end=started+.110
            voltage_checks+=1
            next_voltage=end+l.PREP_VOLTAGE_INTERVAL
        else:
            latency=.450 if scenario=="variable_latency" and requests%12==11 else .218
            end=started+latency
            value=trace.at(cmd,started)
            requests+=1;profiles[state]+=1
            times[cmd].append(started)
            if value is None:missing[cmd]+=1
            # Only the scheduled observation is revealed, and only after reply.
            planner.observe(cmd,value,end)
            if event_planner is not None:
                event_planner.observe(cmd,value,started,end)
            schedule.observe(cmd,started,latency+l.PREP_PAUSE)
        next_allowed=end+l.PREP_PAUSE
        previous_end=now=end
    channels={}
    for cmd,points in times.items():
        gaps=[b-a for a,b in zip(points,points[1:])]
        channels[cmd]={"requests":len(points),"source_values":len(points)-missing[cmd],
                       "missing_source_values":missing[cmd],
                       "mean_interval_s":statistics.mean(gaps) if gaps else None,
                       "max_interval_s":max(gaps,default=None)}
    return {"kind":"simulation","reference_kind":trace.kind,
            "reference_sha256":getattr(trace,"sha",None),"scenario":scenario,
            "adaptive":adaptive,"virtual_seconds":end_time,"requests":requests,
            "voltage_checks":voltage_checks,"minimum_observed_pause_s":min_pause,
            "requests_by_profile":dict(profiles),"transitions":planner.transitions if adaptive else [],
            "channels":channels,"vehicle_requests_sent":0,"road_qualified":False,
            **({"event_review":event_planner.report(min(previous_end,end_time))} if event_planner is not None else {})}


def compare(trace):
    return [replay(trace,scenario,adaptive) for scenario in study.SCENARIOS for adaptive in (False,True)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv",help="Private iCarsoft CSV; optional, otherwise synthetic")
    parser.add_argument("--seconds",type=int,default=900,help="Synthetic duration")
    parser.add_argument("--events",action="store_true",help="Compare adaptive and event-driven offline replay")
    parser.add_argument("--review",action="store_true",help="Review observed event windows (requires --events)")
    args=parser.parse_args()
    if args.review and not args.events:parser.error("--review requires --events")
    if args.events:
        from .event_study import synthetic_trace as event_trace
        trace=csv_trace(args.csv) if args.csv else event_trace(args.seconds)
        reports=[replay(trace,scenario,True,events=enabled)
                 for scenario in study.SCENARIOS for enabled in (False,True)]
    else:
        trace=csv_trace(args.csv) if args.csv else synthetic_trace(args.seconds)
        reports=compare(trace)
    if args.review:
        from . import event_review
        for report in reports:
            if "event_review" in report:report["diagnostic_review"]=event_review.review(report)
    print(json.dumps(reports,indent=2,allow_nan=False))

if __name__=="__main__":main()
