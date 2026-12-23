"""Offline-only road recording and storage trial.

Uses the existing KWP decoder and scheduler, but never opens a serial port.
Synthetic values and virtual time are not vehicle or qualification evidence.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import shutil

from . import drive_logger as d, kwp_long_logger as l, kwp_live as k
from .kwp_lab import frame

SCHEMA="jodiag.road_storage_sim.v1"
MAX_SECONDS=4*3600
MAX_ROWS=20000
SEGMENT_ROWS=600
SCENARIOS=("normal","host_pause","link_loss")
PROFILE=l.PREP_PROFILE
PIDS=l.profile_periods(PROFILE)


def _line(f,row):
    f.write(json.dumps(row,ensure_ascii=True,allow_nan=False)+"\n")
    f.flush()
    os.fsync(f.fileno())


def _digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _payload(cmd,t):
    # Deliberately artificial repeating driving cycle, not a Clio model.
    phase=t%120
    speed=round(min(phase,120-phase,50)) if 10<=phase<110 else 0
    rpm=800+speed*32
    values={"010D":f"{speed:02X}","010C":f"{rpm*4:04X}",
            "0104":f"{30+speed:02X}","010B":f"{29+speed:02X}",
            "0111":f"{13+speed:02X}","0105":f"{94+min(35,int(t/60)):02X}"}
    return frame("41 "+cmd[2:]+" "+values[cmd],0x7A)


class Segments:
    """Exclusive files, per-row flush/fsync and per-segment sealing."""
    def __init__(self,path):
        self.path=path
        self.f=None
        self.count=0
        self.entries=[]
        self.n=0

    def seal(self):
        if self.f is None:return
        p=Path(self.f.name)
        self.f.close()
        self.f=None
        self.entries.append({"name":p.name,"rows":self.n,"sha256":_digest(p)})
        self.n=0

    def append(self,row):
        if self.count>=MAX_ROWS:raise ValueError("Simulation row limit")
        if self.n>=SEGMENT_ROWS:self.seal()
        if self.f is None:
            if shutil.disk_usage(self.path).free<d.RESERVE:raise OSError("Disk reserve")
            self.f=(self.path/f"measurements-{len(self.entries)+1:04d}.jsonl").open("x",encoding="ascii",newline="\n")
        _line(self.f,row)
        self.count+=1
        self.n+=1

    def close(self):
        self.seal()


def simulate(path,seconds=60,scenario="normal"):
    if type(seconds) is not int or not 1<=seconds<=MAX_SECONDS or scenario not in SCENARIOS:
        raise ValueError("Choose 1–14400 virtual seconds and an offline scenario")
    p=Path(path)
    if not p.parent.is_dir() or shutil.disk_usage(p.parent).free<2*d.RESERVE:
        raise OSError("Output directory or disk reserve")
    p.mkdir(mode=0o700,exist_ok=False)
    d._json_file(p/"session.json",{"schema":SCHEMA,"kind":"simulation","hardware_access":False,
        "vehicle_requests_sent":0,"road_qualified":False,"clock":"virtual_seconds",
        "target":"7A","profile":PROFILE,"periods_s":PIDS,"duration_s":seconds,
        "scenario":scenario,"minimum_pause_s":l.PREP_PAUSE})
    s=Segments(p)
    schedule=l.CapacitySchedule(PIDS,0.)
    now=l.PREP_PAUSE
    trigger=seconds/2
    paused=False
    status="duration_limit"
    simulated_end=seconds
    events=[]
    try:
        with (p/"events.jsonl").open("x",encoding="ascii",newline="\n") as log:
            def event(name,**kw):
                row={"event":name,**kw}
                _line(log,row)
                events.append(row)
            event("start",elapsed_s=0.)
            while now<seconds:
                cmd,due=schedule.next(now)
                now=max(now,due)
                if now>=seconds:break
                if scenario=="host_pause" and not paused and now>=trigger:
                    end=min(seconds,now+15.)
                    event("data_gap",start_s=now,end_s=end,reason="simulated_host_pause")
                    now=end
                    paused=True
                    # Re-evaluate the schedule at the new time, no backlog replay.
                    continue
                failed=scenario=="link_loss" and now>=trigger
                latency=.218 if not failed else 3.
                row={"sequence":s.count+1,"command":cmd,"protocol":"kwp_fast","target":"7A",
                     "kind":"simulation","elapsed_s":now,"response_elapsed_s":now+latency,
                     "effective_period_s":schedule.period(cmd)}
                if failed:
                    row.update(status="error",error="SimulatedLinkLoss",records=[{"status":"error"}])
                else:
                    raw=_payload(cmd,now)
                    row.update(raw=raw,**k.target_reply(cmd,raw,"7A"))
                s.append(row)
                if failed:
                    simulated_end=now+latency
                    event("link_loss",elapsed_s=simulated_end)
                    status="communication_stop"
                    break
                cost=latency+l.PREP_PAUSE
                schedule.observe(cmd,now,cost)
                now+=cost
            event("end",elapsed_s=simulated_end,status=status)
    finally:
        s.close()
    result={"schema":SCHEMA,"kind":"simulation","status":status,"rows":s.count,
            "segments":s.entries,"events_sha256":_digest(p/"events.jsonl"),
            "hardware_access":False,"vehicle_requests_sent":0,"road_qualified":False}
    d._json_file(p/"result.json",result)
    return result


def review(path):
    p=Path(path)
    def read(name):
        f=p/name
        if f.is_symlink() or f.stat().st_size>1024*1024:raise ValueError("Invalid metadata")
        return json.loads(f.read_text(encoding="utf-8"))
    h=read("session.json")
    if (h.get("schema")!=SCHEMA or h.get("kind")!="simulation"
            or h.get("hardware_access") is not False or h.get("road_qualified") is not False
            or h.get("vehicle_requests_sent")!=0 or h.get("periods_s")!=PIDS
            or h.get("target")!="7A" or h.get("clock")!="virtual_seconds"
            or h.get("profile")!=PROFILE or h.get("minimum_pause_s")!=l.PREP_PAUSE
            or type(h.get("duration_s")) is not int or not 1<=h["duration_s"]<=MAX_SECONDS
            or h.get("scenario") not in SCENARIOS):
        raise ValueError("Unknown simulation scope")
    # Missing final manifest is not a completed run. Read-only inspection below
    # preserves full, valid lines but does not silently repair a partial file.
    complete=(p/"result.json").is_file()
    result=read("result.json") if complete else None
    files=sorted(p.glob("measurements-*.jsonl"))
    if len(files)>math.ceil(MAX_ROWS/SEGMENT_ROWS):raise ValueError("Too many segments")
    if complete:
        if (result.get("schema")!=SCHEMA or result.get("kind")!="simulation"
                or result.get("hardware_access") is not False or result.get("road_qualified") is not False
                or result.get("vehicle_requests_sent")!=0
                or result.get("status") not in ("duration_limit","communication_stop")
                or not isinstance(result.get("segments"),list) or len(result["segments"])!=len(files)
                or _digest(p/"events.jsonl")!=result.get("events_sha256")):
            raise ValueError("Invalid final manifest")
    rows=[];partial=False
    for i,f in enumerate(files):
        if f.name!=f"measurements-{i+1:04d}.jsonl" or f.is_symlink() or f.stat().st_size>2*1024*1024:
            raise ValueError("Invalid segment")
        raw=f.read_bytes()
        if raw and not raw.endswith(b"\n"):
            if complete or i!=len(files)-1:raise ValueError("Incomplete sealed segment")
            partial=True
            # Reuse the parser via a temporary file containing only whole rows.
            from tempfile import TemporaryDirectory
            with TemporaryDirectory() as tmp:
                q=Path(tmp)/"prefix.jsonl"
                q.write_bytes(raw[:raw.rfind(b"\n")+1])
                parsed=k.replay(q)
        else:parsed=k.replay(f)
        if len(parsed)>SEGMENT_ROWS or (i<len(files)-1 and len(parsed)!=SEGMENT_ROWS):
            raise ValueError("Invalid segment row count")
        if complete and result["segments"][i]!={"name":f.name,"rows":len(parsed),"sha256":_digest(f)}:
            raise ValueError("Segment manifest mismatch")
        rows.extend(parsed)
    if len(rows)>MAX_ROWS or complete and result.get("rows")!=len(rows):
        raise ValueError("Row count mismatch")
    counts=Counter();previous=None
    for i,r in enumerate(rows):
        begin,end=r.get("elapsed_s"),r.get("response_elapsed_s")
        if (r.get("kind")!="simulation" or r.get("sequence")!=i+1
                or r.get("target")!="7A" or r.get("protocol")!="kwp_fast"
                or r.get("command") not in PIDS
                or any(type(t) not in (int,float) or not math.isfinite(t) for t in (begin,end))
                or not 0<=begin< h["duration_s"] or end<begin
                or previous is not None and begin-previous<l.PREP_PAUSE-1e-8
                or r["status"] not in ("ok","error")
                or r["status"]=="error" and i!=len(rows)-1):
            raise ValueError("Invalid simulation row or continued after error")
        previous=end
        counts[r["status"]]+=1
    if complete and (bool(counts["error"])!=(result["status"]=="communication_stop")):
        raise ValueError("Final outcome differs")
    event_file=p/"events.jsonl"
    if event_file.is_symlink() or event_file.stat().st_size>64*1024:
        raise ValueError("Invalid event file")
    raw=event_file.read_bytes()
    if raw and not raw.endswith(b"\n"):
        if complete:raise ValueError("Incomplete final events")
        partial=True
        raw=raw[:raw.rfind(b"\n")+1]
    events=[json.loads(line) for line in raw.splitlines()]
    if len(events)>4 or any(e.get("event") not in ("start","data_gap","link_loss","end") for e in events):
        raise ValueError("Invalid simulation events")
    if events and events[0]!={"event":"start","elapsed_s":0.}:
        raise ValueError("Missing simulation start")
    outages=[]
    for e in events:
        if e["event"]=="data_gap":
            start,end=e.get("start_s"),e.get("end_s")
            if (h["scenario"]!="host_pause" or e.get("reason")!="simulated_host_pause"
                    or any(type(t) not in (int,float) or not math.isfinite(t) for t in (start,end))
                    or not 0<=start<end<=h["duration_s"]
                    or any(start<=r["elapsed_s"]<end for r in rows)):
                raise ValueError("Invalid simulated data gap")
            outages.append(e)
    if len(outages)>1:raise ValueError("Too many simulated gaps")
    if complete:
        end=events[-1] if events else {}
        if end.get("event")!="end" or end.get("status")!=result["status"]:
            raise ValueError("Missing final event")
        if result["status"]=="communication_stop":
            if (h["scenario"]!="link_loss" or len(events)!=3 or events[1].get("event")!="link_loss"
                    or end.get("elapsed_s")!=previous or events[1].get("elapsed_s")!=previous):
                raise ValueError("Invalid simulated link-loss outcome")
        elif end.get("elapsed_s")!=h["duration_s"] or any(e["event"]=="link_loss" for e in events):
            raise ValueError("Invalid simulated duration outcome")
    gaps=[]
    # Distinguish gaps from missing samples; never fill with fake zeros.
    for cmd in PIDS:
        times=[r["elapsed_s"] for r in rows if r["command"]==cmd and r["status"]=="ok"]
        intervals=[b-a for a,b in zip(times,times[1:])]
        gaps.append({"pid":cmd,"samples":len(times),"max_interval_s":max(intervals,default=None)})
    return {"schema":SCHEMA,"kind":"simulation","status":result["status"] if complete else "incomplete",
            "manifest_verified":complete,"partial_tail":partial,"rows":len(rows),
            "segments":len(files),"statuses":dict(counts),"channels":gaps,"recorded_data_gaps":outages,
            "hardware_access":False,"vehicle_requests_sent":0,"road_qualified":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("simulate");a.add_argument("out",type=Path)
    a.add_argument("--seconds",type=int,default=60);a.add_argument("--scenario",choices=SCENARIOS,default="normal")
    a=sub.add_parser("review");a.add_argument("path",type=Path)
    args=parser.parse_args()
    if args.action=="simulate":
        simulate(args.out,args.seconds,args.scenario)
        r=review(args.out)
    else:r=review(args.path)
    print(json.dumps(r,ensure_ascii=True,indent=2))


if __name__=="__main__":main()
