"""One locally confirmed, bounded stationary check of missing KWP profiles.

Reuses the existing logger. Each planned stage is a separate, cleanly closed
session. No retry, reconnect after failure, or road qualification.
"""
from pathlib import Path
import json
import time

from . import kwp_long_logger as logger, drive_logger

SCHEMA="jodiag.kwp_profile_check.v1"
# Overall profile already qualified in the earlier real stationary runs.
PLAN=(("lambda",60,None),("dynamik",30,None),("warmlauf",30,None),
      ("custom",20,("010C","0114","0105")))
IDLE_S=5.5


def _plan():
    return [{"profile":p,"seconds":s,"custom":list(c) if c else None,
             "directory":f"{i:02d}-{p}"} for i,(p,s,c) in enumerate(PLAN,1)]


def _evaluate(path, step, kind):
    report,_=logger.analyze(path)
    result=report["result"] or {}
    expected=logger.profile_periods(step["profile"],step["custom"])
    matches=(report["kind"]==kind and report["target"]=="7A"
             and report["profile"]==step["profile"] and result.get("road_qualified") is False)
    events=[json.loads(line) for line in (path/"events.jsonl").read_text(encoding="utf-8").splitlines()]
    clean_close=([e.get("confirmed") for e in events if e.get("event")=="close"]==[True]
                 and bool(events) and events[-1].get("event")=="end"
                 and events[-1].get("status")=="duration_limit")
    complete=(matches and clean_close and result.get("status")=="duration_limit"
              and result.get("close_confirmed") is True
              and result.get("measurement_window_s")==step["seconds"]
              and report["statuses"]=={"ok":report["requests"]}
              and not result.get("unavailable") and not result.get("disabled")
              and set(report["intervals"])==set(expected))
    return {**step,"status":"pass" if complete else "incomplete_or_failed",
            "reason":None if complete else "Session, Antworten, PID-Abdeckung oder Abschluss nicht vollständig.",
            "requests":report["requests"],"close_confirmed":result.get("close_confirmed"),
            "session_status":result.get("status"),"intervals":report["intervals"]}


def _execute(path, kind, runner, *, cancelled, notify, clock, sleep):
    path=Path(path)
    plan=_plan()
    path.mkdir(mode=0o700,parents=False,exist_ok=False)
    drive_logger._json_file(path/"profile-check.json",{
        "schema":SCHEMA,"kind":kind,"target":"7A","plan":plan,"idle_s":IDLE_S,
        "stationary_only":True,"road_qualified":False})
    records=[]
    status="complete"
    with (path/"progress.jsonl").open("x",encoding="utf-8") as progress:
        for i,step in enumerate(plan):
            if cancelled():
                status="cancelled"
                break
            if i:
                notify("Sitzung beendet – Protokollpause")
                if not logger._wait(clock()+IDLE_S,clock,sleep,cancelled):
                    status="cancelled"
                    break
            if cancelled():
                status="cancelled"
                break
            notify(f"{i+1}/4 {logger.PROFILE_LABELS[step['profile']]} ({step['seconds']} s)")
            logger._write(progress,{"event":"start","step":step["directory"]})
            try:
                runner(path/step["directory"],step)
                if cancelled() and not (path/step["directory"]/"result.json").is_file():
                    item={**step,"status":"cancelled","reason":"Vor Sitzungsstart abgebrochen."}
                else:
                    item=_evaluate(path/step["directory"],step,kind)
            except (OSError,ValueError,KeyError,ImportError) as exc:
                item={**step,"status":"error","reason":type(exc).__name__}
            records.append(item)
            logger._write(progress,{"event":"result","step":step["directory"],"status":item["status"]})
            if item["status"]!="pass":
                status="cancelled" if cancelled() else "stopped"
                break
    result={"schema":SCHEMA,"kind":kind,"status":status,"steps":records,
            "passed":sum(r["status"]=="pass" for r in records),"road_qualified":False}
    drive_logger._json_file(path/"result.json",result)
    return result


def capture(port,path,*,confirmed=False,cancelled=lambda:False,notify=lambda _:None):
    if confirmed is not True or not isinstance(port,str) or not port.strip():
        raise ValueError("Explizite Standbestätigung und Port erforderlich")
    def run(p,step):
        return logger.capture(port,"7A",p,seconds=step["seconds"],confirmed=True,
            cancelled=cancelled,profile=step["profile"],custom=step["custom"])
    return _execute(path,"recorded",run,cancelled=cancelled,notify=notify,
                    clock=time.monotonic,sleep=time.sleep)


def demo(path,*,cancelled=lambda:False,notify=lambda _:None):
    tick=[0.]
    def sleep(n):tick[0]+=n
    def run(p,step):
        return logger.demo(p,"7A",step["seconds"],cancelled=cancelled,
                           profile=step["profile"],custom=step["custom"])
    return _execute(path,"simulation",run,cancelled=cancelled,notify=notify,
                    clock=lambda:tick[0],sleep=sleep)


def analyze(path):
    path=Path(path)
    head=json.loads((path/"profile-check.json").read_text(encoding="utf-8"))
    if (head.get("schema")!=SCHEMA or head.get("plan")!=_plan()
            or head.get("kind") not in ("recorded","simulation")
            or head.get("stationary_only") is not True or head.get("road_qualified") is not False):
        raise ValueError("Unbekannter Profiltest")
    result=json.loads((path/"result.json").read_text(encoding="utf-8"))
    if (result.get("schema")!=SCHEMA or result.get("kind")!=head["kind"]
            or result.get("road_qualified") is not False
            or result.get("status") not in ("complete","stopped","cancelled")
            or not isinstance(result.get("steps"),list) or len(result["steps"])>len(PLAN)):
        raise ValueError("Ungültiger Profiltestabschluss")
    checked=[]
    for step,record in zip(head["plan"],result["steps"]):
        if any(record.get(k)!=v for k,v in step.items()):
            raise ValueError("Abweichende Prüfreihenfolge")
        if record.get("status")=="pass":
            verified=_evaluate(path/step["directory"],step,head["kind"])
            if verified!=record:raise ValueError("Profiltestbeleg stimmt nicht")
        checked.append(record)
    passed=sum(r.get("status")=="pass" for r in checked)
    if result.get("passed")!=passed or (result["status"]=="complete")!=(passed==len(PLAN)):
        raise ValueError("Widersprüchlicher Profiltestabschluss")
    return result

