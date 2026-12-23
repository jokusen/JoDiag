"""Stationary-only bounded FastInit logger for the proven Clio adapter path.

A single explicitly selected physical ECU per session. No automatic ECU scan,
road authorization, writes, DTC clearing, alternate protocol or reconnect.
"""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import shutil
import time

from . import drive_logger, elm_probe, kwp_live, telemetry
from .live_run import open_serial

SCHEMA = "jodiag.kwp_long.v1"
MAX_SECONDS = 300
MAX_REQUESTS = 600
MIN_PAUSE = .3
TARGETS = ("7A", "6E")  # observed Clio responders; not inferred ECU names
# Desired periods in seconds, not guaranteed rates. Serial requests share one bus.
PERIODS = {"010D": 1.5, "010C": 1.5, "0104": 3, "010B": 4,
           "0111": 4, "010E": 5, "0114": 5, "0115": 5, "0106": 6,
           "0105": 8, "0103": 10, "0107": 15, "010F": 15,
           "0101": 30, "0113": 30}
assert set(PERIODS) <= kwp_live.READS

SCHEDULER = "adaptive_capacity_v1"
INITIAL_SERVICE_S = .65  # conservative start from measured Clio timing
UTILIZATION = .85       # budget based on complete request+storage+pause time


class CapacitySchedule:
    """One outstanding request, observed full-cycle cost, no catch-up bursts.

    Desired periods are retained as a separate reference. Actual planned
    periods stretch proportionally when aggregate demand exceeds capacity.
    A first sample per supported PID is scheduled; subsequent deadlines are
    anchored to the last actual start, not an accumulating backlog.
    """
    def __init__(self, active, start):
        self.active = dict(active)
        self.start = start
        self.service_s = INITIAL_SERVICE_S
        self.last = {}
        self.first_due = {k: start+i*INITIAL_SERVICE_S
                          for i,k in enumerate(self.active)}
        self.scale = 1.
        self._budget()

    def _budget(self):
        demand = sum(1/p for p in self.active.values())
        self.scale = max(1., self.service_s*demand/UTILIZATION)

    def period(self, cmd):
        return self.active[cmd]*self.scale

    def due(self, cmd):
        if cmd in self.last:
            return self.last[cmd]+self.period(cmd)
        return self.first_due[cmd]

    def next(self, now):
        # Normalize overdue deadlines by their period to avoid a fast channel
        # monopolizing the bus. Speed is always the first actual request.
        if not self.last and "010D" in self.active:
            return "010D", self.due("010D")
        ready = [k for k in self.active if self.due(k)<=now]
        if ready:
            cmd = min(ready,key=lambda k:((self.due(k)-now)/self.period(k),
                                         self.due(k), list(PERIODS).index(k)))
        else:
            cmd = min(self.active,key=lambda k:(self.due(k),list(PERIODS).index(k)))
        return cmd,self.due(cmd)

    def observe(self, cmd, started, service_s):
        if not math.isfinite(service_s) or service_s<MIN_PAUSE:
            raise ValueError("Invalid observed service time")
        # React immediately to slower service, recover gradually after faster
        # replies. Never shorten the independently selected minimum pause.
        self.service_s=max(service_s, .9*self.service_s+.1*service_s)
        self.last[cmd]=started
        self._budget()

    def disable(self,cmd):
        del self.active[cmd]
        self._budget()



def _write(f, row):
    f.write(json.dumps(row, ensure_ascii=False, allow_nan=False)+"\n")
    f.flush()
    os.fsync(f.fileno())


def _wait(until, clock, sleep, cancelled):
    while clock() < until:
        if cancelled():
            return False
        sleep(min(.1, max(0, until-clock())))
    return not cancelled()


def capture(port, target, path, *, seconds=60, confirmed=False,
            cancelled=lambda:False, notify=lambda n:None, factory=open_serial,
            kind="recorded", clock=time.monotonic, sleep=time.sleep):
    if (confirmed is not True or not isinstance(port,str) or not port.strip()
            or target not in TARGETS or type(seconds) is not int
            or not 1<=seconds<=MAX_SECONDS):
        raise ValueError("Standbestätigung, beobachtete ECU-Adresse, Port und 1–300 s erforderlich")
    if (kind not in ("recorded","simulation") or
            (factory is open_serial) != (kind=="recorded")):
        raise ValueError("Transport provenance mismatch")
    if cancelled():
        return {"status":"cancelled_before_start"}
    p=Path(path)
    if not p.parent.is_dir() or shutil.disk_usage(p.parent).free < 2*drive_logger.RESERVE:
        raise OSError("Aufzeichnungsordner oder Speicherreserve fehlt")
    p.mkdir(mode=0o700,exist_ok=False)
    drive_logger._json_file(p/"session.json",{
        "schema":SCHEMA,"kind":kind,"target":target,"port":port,"baud":115200,
        "duration_limit_s":seconds,"periods_s":PERIODS,"minimum_pause_s":MIN_PAUSE,
        "stationary_only":True,"road_qualified":False,"scheduler":SCHEDULER})
    origin=clock()
    count=0
    close_ok=None
    status="setup_failed"
    missed=Counter()
    disabled={}
    supported=set()
    schedule=None
    sampled=Counter()
    measuring_s=0.
    with (p/"measurements.jsonl").open("x",encoding="utf-8") as log, \
         (p/"events.jsonl").open("x",encoding="utf-8") as events:
        def event(name, **kwargs):
            _write(events,{"event":name,"elapsed_s":clock()-origin,**kwargs})
        def query(t, cmd, due=None, effective_period=None):
            nonlocal count
            row={"command":cmd,"protocol":"kwp_fast","target":target,"focused":False,
                 "time_unix_s":time.time(),"elapsed_s":clock()-origin}
            if due is not None:
                row["scheduled_elapsed_s"]=due-origin
                row["lateness_s"]=max(0,clock()-due)
                row["effective_period_s"]=effective_period
            count+=1
            try:
                row["raw"]=elm_probe._exchange(t,cmd,timeout=8 if cmd=="0100" else 3)
                row.update(kwp_live.target_reply(cmd,row["raw"],target))
            except (OSError,ValueError,TimeoutError) as exc:
                row.update(status="error",error=type(exc).__name__,records=[{"status":"error"}])
            row["response_elapsed_s"]=clock()-origin
            _write(log,row)
            notify(count)
            return row
        try:
            with factory(port,115200) as t:
                setup_started=False
                try:
                    def run():
                        nonlocal setup_started,supported,schedule,measuring_s
                        if cancelled():return "cancelled"
                        info=elm_probe.probe(t)
                        event("adapter",info=info)
                        if (info["device_identity"]!="vLinker FS r2"
                                or info["firmware"]!="MIC3322 V2.3.04"
                                or info["voltage_v"] is None
                                or not 11.8<=info["voltage_v"]<=15):
                            return "adapter_or_voltage_unqualified"
                        for cmd in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1"):
                            if cancelled():return "cancelled"
                            setup_started=True
                            reply=elm_probe._exchange(t,cmd)
                            event("setup",command=cmd,reply=reply)
                            if reply!="OK":return "setup_failed"
                        if cancelled():return "cancelled"
                        first=query(t,"0100")
                        if first["status"]!="ok":return "discovery_failed"
                        known=first["records"]
                        if len(known)!=1 or known[0].get("ecu")!=target:
                            return "unexpected_source"
                        supported={"01"+v for v in known[0].get("supported",[])}
                        active={k:v for k,v in PERIODS.items() if k in supported}
                        event("inventory",supported=sorted(supported),selected=active)
                        if "010D" not in active:return "stationary_speed_unavailable"
                        # Check speed first; not a vehicle-motion safety interlock.
                        start=clock()
                        deadline=start+seconds
                        schedule=CapacitySchedule(active,start)
                        next_allowed=start+MIN_PAUSE
                        try:
                            while schedule.active and count<MAX_REQUESTS:
                                if cancelled():return "cancelled"
                                if clock()>=deadline:return "duration_limit"
                                cmd,due=schedule.next(clock())
                                earliest=max(due,next_allowed)
                                if not _wait(min(earliest,deadline),clock,sleep,cancelled):
                                    return "cancelled"
                                if clock()>=deadline:return "duration_limit"
                                if shutil.disk_usage(p).free<drive_logger.RESERVE:
                                    return "disk_reserve"
                                period=schedule.period(cmd)
                                started=clock()
                                row=query(t,cmd,due,period)
                                next_allowed=clock()+MIN_PAUSE
                                schedule.observe(cmd,started,max(MIN_PAUSE,next_allowed-started))
                                sampled[cmd]+=1
                                if row["status"]!="ok":
                                    rec=row["records"]
                                    if (cmd!="010D" and row["status"]=="negative_response"
                                            and len(rec)==1 and rec[0].get("ecu")==target
                                            and rec[0].get("nrc") in ("12","31")):
                                        disabled[cmd]=rec[0]["nrc"]
                                        event("channel_disabled",command=cmd,nrc=disabled[cmd])
                                        schedule.disable(cmd)
                                        continue
                                    event("communication_stop",command=cmd,status=row["status"])
                                    return "communication_stop"
                                if cmd=="010D" and row["records"][0].get("value")!=0:
                                    event("motion_detected")
                                    return "motion_detected"
                                slots=max(0,math.floor(max(0,started-due)/period))
                                if slots:
                                    missed[cmd]+=slots
                                    event("missed_slots",command=cmd,count=slots)
                            return "request_limit" if schedule.active else "no_channels"
                        finally:
                            measuring_s=max(0.,min(seconds,clock()-start))
                    status=run()
                finally:
                    if setup_started:
                        try:
                            close_ok=elm_probe._exchange(t,"ATPC")=="OK"
                        except (OSError,ValueError,TimeoutError):
                            close_ok=False
                        event("close",confirmed=close_ok)
        except KeyboardInterrupt:
            status="cancelled"
        except (OSError,ValueError,TimeoutError,ImportError) as exc:
            event("error",category=type(exc).__name__)
            status="capture_error"
        if close_ok is False:
            status="session_close_unconfirmed"
        event("end",status=status)
    result={"status":status,"requests":count,"close_confirmed":close_ok,
            "supported":sorted(supported),"disabled":disabled,"missed_slots":dict(missed),
            "road_qualified":False,"scheduler":SCHEDULER,
            "measurement_window_s":measuring_s,
            "sample_counts":dict(sampled),
            "original_target_shortfall":{k:max(0,int(measuring_s/v)-sampled[k])
                                         for k,v in PERIODS.items() if k in supported},
            "final_service_s":schedule.service_s if schedule else None,
            "final_effective_periods_s":{k:schedule.period(k) for k in schedule.active}
                                         if schedule else {}}
    drive_logger._json_file(p/"result.json",result)
    return result


def demo(path, target="7A", seconds=30, *, cancelled=lambda:False):
    """Existing simulator plus virtual scheduler clock; no hardware."""
    from .simulator import SimTransport
    from .kwp_lab import frame
    if target not in TARGETS:raise ValueError("Invalid target")
    pids={"010D":"41 0D 00","010C":"41 0C 0C 80","0105":"41 05 5A",
          "0104":"41 04 10","010B":"41 0B 24"}
    mask=sum(1<<(32-int(c[2:],16)) for c in pids)
    replies={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1","ATPC")}
    replies.update({"ATI":"ELM327 v2.3","STDI":"vLinker FS r2",
                    "VTVERS":"MIC3322 V2.3.04","ATRV":"14.2V",
                    "0100":frame("41 00 "+mask.to_bytes(4,"big").hex(),int(target,16))})
    replies.update({k:frame(v,int(target,16)) for k,v in pids.items()})
    tick=[0.]
    def sleep(n):tick[0]+=n
    return capture("SIM",target,path,seconds=seconds,confirmed=True,kind="simulation",
                   factory=lambda *_:SimTransport(replies),clock=lambda:tick[0],sleep=sleep,cancelled=cancelled)


def analyze(path):
    p=Path(path)
    scope=json.loads((p/"session.json").read_text(encoding="utf-8"))
    if (scope.get("schema")!=SCHEMA or scope.get("kind") not in ("recorded","simulation")
            or scope.get("target") not in TARGETS or scope.get("stationary_only") is not True):
        raise ValueError("Unbekannte Aufzeichnung")
    rows=kwp_live.replay(p/"measurements.jsonl")
    if len(rows)>MAX_REQUESTS or any(r.get("target")!=scope["target"] for r in rows):
        raise ValueError("Aufzeichnung außerhalb des Umfangs")
    if rows and (rows[0]["command"]!="0100" or
                 any(r["command"] not in PERIODS for r in rows[1:])):
        raise ValueError("Unerwartete Abfrage")
    result=json.loads((p/"result.json").read_text(encoding="utf-8")) if (p/"result.json").is_file() else None
    if result is not None and result.get("requests")!=len(rows):
        raise ValueError("Anzahl der Abfragen stimmt nicht")
    series=telemetry.obd_series(rows)
    # A missing scheduling window breaks a plotted curve rather than inserting zero.
    by_label={}
    actual_times={}
    planned_periods={}
    for r in rows:
        if r["command"] in PERIODS:
            t=r.get("elapsed_s")
            if type(t) not in (int,float) or not math.isfinite(t):raise ValueError("Invalid timestamp")
            actual_times.setdefault(r["command"],[]).append(t)
            if scope.get("scheduler")==SCHEDULER:
                v=r.get("effective_period_s")
                if type(v) not in (int,float) or not math.isfinite(v) or v<PERIODS[r["command"]]:
                    raise ValueError("Invalid effective period")
                planned_periods.setdefault(r["command"],[]).append((t,v))
        for record in r["records"]:
            if record.get("status")=="ok" and "value" in record:
                label=f"{record['ecu']} / {record['label']}"
                by_label[label]=r["command"]
                by_label[label+" / Gemischkorrektur"]=r["command"]
    adjusted=[]
    for s in series:
        cmd=by_label.get(s.label)
        period=PERIODS.get(cmd)
        effective=dict(planned_periods.get(cmd,[]))
        points=[]
        for x,y in s.points:
            threshold=max(period or 0,effective.get(x,0),
                          effective.get(points[-1][0],0) if points else 0)
            if threshold and points and x-points[-1][0]>threshold*1.5:
                points.append(((x+points[-1][0])/2,None))
            points.append((x,y))
        adjusted.append(telemetry.Series(s.label,s.unit,s.axis,tuple(points)))
    series=adjusted
    channels=[]
    for s in series:
        values=[v for _,v in s.points if v is not None]
        if values:
            channels.append({"label":s.label,"unit":s.unit,"samples":len(values),
                             "min":min(values),"max":max(values),"last":values[-1]})
    intervals={}
    for cmd,times in actual_times.items():
        gaps=[b-a for a,b in zip(times,times[1:])]
        intervals[cmd]={"samples":len(times),"original_target_s":PERIODS[cmd],
                        "mean_interval_s":sum(gaps)/len(gaps) if gaps else None,
                        "max_interval_s":max(gaps) if gaps else None}
    return {"kind":scope["kind"],"target":scope["target"],"requests":len(rows),
            "scheduler":scope.get("scheduler","fixed_v1"),"intervals":intervals,
            "statuses":dict(Counter(r["status"] for r in rows)),
            "channels":channels,"result":result,"road_qualified":False},series


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for action in ("demo","record"):
        a=sub.add_parser(action)
        a.add_argument("--target",choices=TARGETS,required=True)
        a.add_argument("--seconds",type=int,default=60)
        a.add_argument("--out",type=Path)
        if action=="record":
            a.add_argument("--port",required=True)
            a.add_argument("--confirm-stationary",action="store_true")
    a=sub.add_parser("analyze");a.add_argument("path",type=Path)
    args=parser.parse_args()
    if args.action=="analyze":p=args.path
    else:
        p=args.out or drive_logger.new_path()
        if args.action=="demo":demo(p,args.target,args.seconds)
        else:capture(args.port,args.target,p,seconds=args.seconds,confirmed=args.confirm_stationary)
    report,_=analyze(p)
    print(json.dumps({"path":str(p),**report},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
