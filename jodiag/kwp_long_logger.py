"""Bounded FastInit stand logger and separate experimental closed-course trial.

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
from . import measurement_segments as storage

SCHEMA = "jodiag.kwp_long.v1"
MAX_SECONDS = 300
MAX_REQUESTS = 600
SEGMENT_ROWS = 100
SEGMENT_FORMAT = 'segmented_jsonl_v1'
MIN_PAUSE = .3
TARGETS = ("7A", "6E")  # observed Clio responders; not inferred ECU names
PREP_PROFILE = "fahrtest"
PREP_SECONDS = 60
PREP_REQUESTS = 80
PREP_PAUSE = .5
PREP_VOLTAGE_INTERVAL = 10.
TRIAL_SCOPE = "closed_course_trial_v1"
TRIAL_MAX_SPEED = 15
# One-hour limits retained for existing archives and real stationary endurance.
REHEARSAL_SCOPE = "offline_long_rehearsal_v1"
REHEARSAL_SECONDS = 3600
REHEARSAL_REQUESTS = 6000
REHEARSAL_SEGMENT_ROWS = 600
ENDURANCE_SCOPE = "stationary_endurance_v1"
ENDURANCE_SECONDS = REHEARSAL_SECONDS
# Only the explicit offline rehearsal may exceed the one-hour scope.
REHEARSAL_MAX_SECONDS = 4*3600
REHEARSAL_MAX_REQUESTS = 20000
VOLTAGE_MIN = 11.8
VOLTAGE_MAX = 15.
# Desired periods in seconds, not guaranteed rates. Serial requests share one bus.
PERIODS = {"010D": 1.5, "010C": 1.5, "0104": 3, "010B": 4,
           "0111": 4, "010E": 5, "0114": 5, "0115": 5, "0106": 6,
           "0105": 8, "0103": 10, "0107": 15, "010F": 15,
           "0101": 30, "0113": 30}
assert set(PERIODS) <= kwp_live.READS

# All profiles use the existing read allowlist and mandatory speed observation.
# Names describe measurement focus, not permission to drive.
PROFILES = {
    "gesamt": dict(PERIODS),
    "dynamik": {"010D":1.5,"010C":1.5,"0104":2,"010B":3,"0111":3,
                "010E":5,"0105":15},
    "lambda": {"010D":3,"0114":1,"0115":1,"0106":2,"0103":5,
               "010C":4,"0107":15,"0105":10,"0113":30},
    "warmlauf": {"010D":3,"0105":2,"010C":3,"0103":5,"0106":5,
                 "010F":8,"010B":6,"0107":20},
    # Only already observed standard PIDs; deliberately slow, still stationary.
    PREP_PROFILE: {"010D":3,"010C":3,"0104":6,"010B":6,"0111":8,"0105":12},
}
PROFILE_LABELS = {"gesamt":"Gesamtdiagnose","dynamik":"Fahrtdynamik (Stand)",
                  "lambda":"Lambda / Gemischregelung","warmlauf":"Warmlauf",
                  "custom":"Benutzerdefiniert",PREP_PROFILE:"Fahrtest-Vorbereitung (Stand)"}

def profile_periods(profile="gesamt", custom=None):
    if not isinstance(profile,str):raise ValueError("Ungültiges Messprofil")
    if profile in PROFILES and custom is None:
        return dict(PROFILES[profile])
    if profile != "custom" or not isinstance(custom,(list,tuple)) or not custom:
        raise ValueError("Ungültiges Messprofil")
    if len(custom)>len(PERIODS) or any(type(c) is not str or c not in PERIODS for c in custom):
        raise ValueError("Nur freigegebene Standard-PIDs auswählen")
    if not any(k!="010D" for k in custom):
        raise ValueError("Mindestens eine zusätzliche Messgröße wählen")
    if len(set(custom))!=len(custom):
        raise ValueError("PID doppelt ausgewählt")
    return {k:v for k,v in PERIODS.items() if k=="010D" or k in custom}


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


def _duration_limit(rehearsal,endurance,prep):
    return REHEARSAL_MAX_SECONDS if rehearsal else ENDURANCE_SECONDS if endurance else PREP_SECONDS if prep else MAX_SECONDS


def _request_limit(rehearsal,endurance,prep,seconds):
    if rehearsal:
        if type(seconds) is not int or not 1<=seconds<=REHEARSAL_MAX_SECONDS:
            raise ValueError("Invalid offline rehearsal duration")
        return REHEARSAL_MAX_REQUESTS if seconds>REHEARSAL_SECONDS else REHEARSAL_REQUESTS
    return REHEARSAL_REQUESTS if endurance else PREP_REQUESTS if prep else MAX_REQUESTS


def capture(port, target, path, *, seconds=60, confirmed=False,
            cancelled=lambda:False, notify=lambda n:None, factory=open_serial,
            kind="recorded", clock=time.monotonic, sleep=time.sleep,
            profile="gesamt", custom=None, segmented=False, motion_trial=False,
            trial_confirmed=False, ready=lambda:None, rehearsal=False, endurance=False):
    if type(motion_trial) is not bool or type(trial_confirmed) is not bool:
        raise ValueError("Invalid trial option")
    if type(endurance) is not bool or (endurance and
            (motion_trial or rehearsal or profile!=PREP_PROFILE or not segmented)):
        raise ValueError("Endurance requires stationary preparation profile and segmented storage")
    extended=rehearsal or endurance
    if type(rehearsal) is not bool:
        raise ValueError("Invalid rehearsal option")
    if rehearsal and (kind!="simulation" or factory is open_serial or port!="SIM"
                      or not motion_trial or not segmented):
        raise ValueError("Long rehearsal requires synthetic segmented transport")
    if motion_trial and (trial_confirmed is not True or profile!=PREP_PROFILE or (segmented and not rehearsal)):
        raise ValueError("Separate closed-course trial confirmation and proven single-file preparation profile required")
    if trial_confirmed and not motion_trial:raise ValueError("Trial confirmation without trial")
    if type(segmented) is not bool:raise ValueError("Invalid storage option")
    if (confirmed is not True or not isinstance(port,str) or not port.strip()
            or target not in TARGETS or type(seconds) is not int
            or not 1<=seconds<=(_duration_limit(rehearsal,endurance,False))):
        raise ValueError("Standbestätigung, beobachtete ECU-Adresse, Port und gültige Dauer erforderlich")
    if (kind not in ("recorded","simulation") or
            (factory is open_serial) != (kind=="recorded")):
        raise ValueError("Transport provenance mismatch")
    requested=profile_periods(profile,custom)
    prep=profile==PREP_PROFILE
    if prep and (target!="7A" or seconds>(_duration_limit(rehearsal,endurance,True))):
        raise ValueError("Vorbereitungsprofil: ECU 7A und für den Modus zulässige Dauer erforderlich")
    pause=PREP_PAUSE if prep else MIN_PAUSE
    limit=_request_limit(rehearsal,endurance,prep,seconds)
    segment_rows=REHEARSAL_SEGMENT_ROWS if extended else SEGMENT_ROWS
    test_scope=ENDURANCE_SCOPE if endurance else REHEARSAL_SCOPE if rehearsal else TRIAL_SCOPE
    if cancelled():
        return {"status":"cancelled_before_start"}
    p=Path(path)
    if not p.parent.is_dir() or shutil.disk_usage(p.parent).free < 2*drive_logger.RESERVE:
        raise OSError("Aufzeichnungsordner oder Speicherreserve fehlt")
    p.mkdir(mode=0o700,exist_ok=False)
    drive_logger._json_file(p/"session.json",{
        "schema":SCHEMA,"kind":kind,"target":target,"port":port,"baud":115200,
         "duration_limit_s":seconds,"periods_s":requested,"profile":profile,"minimum_pause_s":pause,
        **({"request_limit":limit,"voltage_interval_s":PREP_VOLTAGE_INTERVAL} if prep else {}),
        "stationary_only":not motion_trial,"road_qualified":False,"scheduler":SCHEDULER,
        **({"test_scope":test_scope,"observed_speed_limit_kmh":TRIAL_MAX_SPEED} if motion_trial else {}),
        **({"test_scope":ENDURANCE_SCOPE} if endurance else {}),
        **({"storage":SEGMENT_FORMAT,"segment_rows":segment_rows} if segmented else {})})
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
    voltage_checks=0
    last_voltage_v=None
    movement_observed=False
    with (storage.Segments(p,segment_rows=segment_rows,max_rows=limit) if segmented else
          (p/"measurements.jsonl").open("x",encoding="utf-8")) as log, \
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
            interrupted=False
            try:
                row["raw"]=elm_probe._exchange(t,cmd,timeout=8 if cmd=="0100" else 3)
                row.update(kwp_live.target_reply(cmd,row["raw"],target))
            except KeyboardInterrupt:
                # Record the attempted request before finalizing cancellation.
                row.update(status="error",error="KeyboardInterrupt",records=[{"status":"error"}])
                interrupted=True
            except (OSError,ValueError,TimeoutError) as exc:
                row.update(status="error",error=type(exc).__name__,records=[{"status":"error"}])
            row["response_elapsed_s"]=clock()-origin
            if segmented:log.append(row)
            else:_write(log,row)
            if interrupted:raise KeyboardInterrupt
            notify(count)
            return row
        state="idle"
        def transition(next_state):
            nonlocal state
            allowed={"idle":{"opening","finished"},"opening":{"adapter_check","finished"},
                     "adapter_check":{"setup","finished"},"setup":{"discovery","closing","finished"},
                     "discovery":{"recording","closing"},"recording":{"closing"},
                     "closing":{"finished"},"finished":set()}
            if next_state not in allowed[state]:
                raise ValueError("Invalid connection state transition")
            event("connection_state",previous=state,state=next_state)
            state=next_state
        try:
            transition("opening")
            with factory(port,115200) as t:
                transition("adapter_check")
                setup_started=False
                try:
                    def run():
                        nonlocal setup_started,supported,schedule,measuring_s,voltage_checks,last_voltage_v,movement_observed
                        if cancelled():return "cancelled"
                        info=elm_probe.probe(t)
                        event("adapter",info=info)
                        last_voltage_v=info["voltage_v"]
                        if (info["device_identity"]!="vLinker FS r2"
                                or info["firmware"]!="MIC3322 V2.3.04"
                                or info["voltage_v"] is None
                                or not VOLTAGE_MIN<=info["voltage_v"]<=VOLTAGE_MAX):
                            return "adapter_or_voltage_unqualified"
                        transition("setup")
                        for cmd in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1"):
                            if cancelled():return "cancelled"
                            setup_started=True
                            reply=elm_probe._exchange(t,cmd)
                            event("setup",command=cmd,reply=reply)
                            if reply!="OK":return "setup_failed"
                        if cancelled():return "cancelled"
                        transition("discovery")
                        first=query(t,"0100")
                        if first["status"]!="ok":return "discovery_failed"
                        known=first["records"]
                        if len(known)!=1 or known[0].get("ecu")!=target:
                            return "unexpected_source"
                        supported={"01"+v for v in known[0].get("supported",[])}
                        active={k:v for k,v in requested.items() if k in supported}
                        event("inventory",supported=sorted(supported),selected=active,
                              unavailable=sorted(set(requested)-set(active)))
                        if "010D" not in active:return "stationary_speed_unavailable"
                        if len(active)<2:return "no_profile_measurements"
                        if prep and set(active)!=set(requested):
                            return "preparation_pid_missing"
                        # Check speed first; not a vehicle-motion safety interlock.
                        transition("recording")
                        start=clock()
                        deadline=start+seconds
                        schedule=CapacitySchedule(active,start)
                        next_allowed=start+pause
                        next_voltage=start+PREP_VOLTAGE_INTERVAL
                        try:
                            while schedule.active and count<limit:
                                if cancelled():return "cancelled"
                                if clock()>=deadline:return "duration_limit"
                                cmd,due=schedule.next(clock())
                                earliest=max(due,next_allowed)
                                # ATRV is adapter-local. Never interleave it with an
                                # outstanding request or turn it into a vehicle PID.
                                check_voltage=prep and max(next_voltage,next_allowed)<=earliest and bool(schedule.last)
                                if check_voltage:
                                    earliest=max(next_voltage,next_allowed)
                                if not _wait(min(earliest,deadline),clock,sleep,cancelled):
                                    return "cancelled"
                                if clock()>=deadline:return "duration_limit"
                                if shutil.disk_usage(p).free<drive_logger.RESERVE:
                                    return "disk_reserve"
                                if check_voltage:
                                    voltage_checks+=1
                                    voltage_started=clock()-origin
                                    last_voltage_v=None
                                    try:
                                        raw=elm_probe.query(t,"ATRV")
                                        last_voltage_v=elm_probe.summarize({
                                            "ATI":info["adapter_identity"],
                                            "STDI":info["device_identity"],
                                            "VTVERS":info["firmware"],"ATRV":raw})["voltage_v"]
                                    except KeyboardInterrupt:
                                        event("voltage_check",started_elapsed_s=voltage_started,voltage_v=None,accepted=False,error="KeyboardInterrupt")
                                        raise
                                    except (OSError,ValueError,TimeoutError) as exc:
                                        event("voltage_check",started_elapsed_s=voltage_started,voltage_v=None,accepted=False,error=type(exc).__name__)
                                        return "adapter_voltage_unavailable"
                                    accepted=last_voltage_v is not None and VOLTAGE_MIN<=last_voltage_v<=VOLTAGE_MAX
                                    event("voltage_check",started_elapsed_s=voltage_started,voltage_v=last_voltage_v,accepted=accepted)
                                    if not accepted:return "adapter_voltage_out_of_range"
                                    next_allowed=clock()+pause
                                    next_voltage=clock()+PREP_VOLTAGE_INTERVAL
                                    continue
                                period=schedule.period(cmd)
                                started=clock()
                                row=query(t,cmd,due,period)
                                next_allowed=clock()+pause
                                schedule.observe(cmd,started,max(pause,next_allowed-started))
                                sampled[cmd]+=1
                                if row["status"]!="ok":
                                    rec=row["records"]
                                    if (not prep and cmd!="010D" and row["status"]=="negative_response"
                                            and len(rec)==1 and rec[0].get("ecu")==target
                                            and rec[0].get("nrc") in ("12","31")):
                                        disabled[cmd]=rec[0]["nrc"]
                                        event("channel_disabled",command=cmd,nrc=disabled[cmd])
                                        schedule.disable(cmd)
                                        continue
                                    event("communication_stop",command=cmd,status=row["status"])
                                    return "communication_stop"
                                if cmd=="010D":
                                    speed=row["records"][0].get("value")
                                    if not motion_trial or sampled[cmd]==1:
                                        if speed!=0:
                                            event("motion_detected")
                                            return "motion_detected"
                                        if motion_trial:
                                            if cancelled():return "cancelled"
                                            event("trial_start_stationary")
                                            ready()
                                    elif type(speed) not in (int,float) or not 0<=speed<=TRIAL_MAX_SPEED:
                                        event("trial_speed_limit")
                                        return "trial_speed_limit"
                                    elif speed>0:
                                        movement_observed=True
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
                        except (OSError,ValueError,TimeoutError,KeyboardInterrupt):
                            close_ok=False
                        transition("closing")
                        event("close",confirmed=close_ok)
        except KeyboardInterrupt:
            status="cancelled"
        except (OSError,ValueError,TimeoutError,ImportError) as exc:
            event("error",category=type(exc).__name__)
            status="capture_error"
        if close_ok is False:
            status="session_close_unconfirmed"
        transition("finished")
        event("end",status=status)
    result={"status":status,"requests":count,"close_confirmed":close_ok,
            "supported":sorted(supported),"disabled":disabled,"missed_slots":dict(missed),
            "road_qualified":False,"scheduler":SCHEDULER,"profile":profile,
            "unavailable":sorted(set(requested)-supported),
            "measurement_window_s":measuring_s,
            **({"test_scope":test_scope,"movement_observed":movement_observed} if motion_trial else {}),
            **({"test_scope":ENDURANCE_SCOPE} if endurance else {}),
            **({"measurement_segments":log.entries} if segmented else {}),
            **({"voltage_checks":voltage_checks,"last_adapter_voltage_v":last_voltage_v,
                "request_limit":limit,"minimum_pause_s":pause} if prep else {}),
            "sample_counts":dict(sampled),
            "original_target_shortfall":{k:max(0,int(measuring_s/v)-sampled[k])
                                         for k,v in requested.items() if k in supported},
            "final_service_s":schedule.service_s if schedule else None,
            "final_effective_periods_s":{k:schedule.period(k) for k in schedule.active}
                                         if schedule else {}}
    drive_logger._json_file(p/"result.json",result)
    return result


def demo(path, target="7A", seconds=30, *, cancelled=lambda:False,
         profile="gesamt", custom=None, segmented=False, motion_trial=False, rehearsal=False, endurance=False):
    """Existing simulator plus virtual scheduler clock; no hardware."""
    from .simulator import SimTransport
    from .kwp_lab import frame
    if target not in TARGETS:raise ValueError("Invalid target")
    pids={"010D":"41 0D 00","010C":"41 0C 0C 80","0105":"41 05 5A",
          "0104":"41 04 10","010B":"41 0B 24"}
    # Complete synthetic fixture for the selectable profiles. Not real data.
    pids.update({"0106":"41 06 80","0107":"41 07 80","010E":"41 0E 90",
                 "010F":"41 0F 40","0111":"41 11 20","0114":"41 14 64 80",
                 "0115":"41 15 50 80","0103":"41 03 02 00",
                 "0101":"41 01 00 00 00 00","0113":"41 13 03"})
    mask=sum(1<<(32-int(c[2:],16)) for c in pids)
    replies={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1","ATPC")}
    replies.update({"ATI":"ELM327 v2.3","STDI":"vLinker FS r2",
                    "VTVERS":"MIC3322 V2.3.04","ATRV":"14.2V",
                    "0100":frame("41 00 "+mask.to_bytes(4,"big").hex(),int(target,16))})
    replies.update({k:frame(v,int(target,16)) for k,v in pids.items()})
    tick=[0.]
    def sleep(n):tick[0]+=n
    class TrialTransport(SimTransport):
        def write(self,data):
            if motion_trial and data==b"010D\r" and "010D" in self.commands:
                self.replies["010D"]=frame("41 0D 0A",int(target,16))
            if rehearsal or endurance:
                # Model a measured median response delay, not actual ECU timing.
                if data.startswith(b"01"):tick[0]+=.218
                elif data==b"ATRV\r":tick[0]+=.11
            return super().write(data)
    return capture("SIM",target,path,seconds=seconds,confirmed=True,kind="simulation",
                   factory=lambda *_:(TrialTransport if motion_trial or endurance else SimTransport)(replies),clock=lambda:tick[0],sleep=sleep,cancelled=cancelled,
                   profile=profile,custom=custom,segmented=segmented,motion_trial=motion_trial,trial_confirmed=motion_trial,rehearsal=rehearsal,endurance=endurance)


def read_measurements(path):
    """Read legacy or sealed segmented stationary data without modifying it."""
    p=Path(path)
    scope=json.loads((p/"session.json").read_text(encoding="utf-8"))
    if scope.get("storage") is None:
        if list(p.glob("measurements-*.jsonl")):raise ValueError("Unexpected measurement segments")
        return kwp_live.replay(p/"measurements.jsonl"),[p/"measurements.jsonl"]
    rehearsal=scope.get("test_scope")==REHEARSAL_SCOPE
    if rehearsal and scope.get("kind")!="simulation":raise ValueError("Offline rehearsal only")
    endurance=scope.get("test_scope")==ENDURANCE_SCOPE
    extended=rehearsal or endurance
    segment_rows=REHEARSAL_SEGMENT_ROWS if extended else SEGMENT_ROWS
    if scope.get("storage")!=SEGMENT_FORMAT or scope.get("segment_rows")!=segment_rows:
        raise ValueError("Unknown segment format")
    result_path=p/"result.json"
    manifest=None
    if result_path.exists():
        result=json.loads(result_path.read_text(encoding="utf-8"))
        manifest=result.get("measurement_segments")
        if not isinstance(manifest,list):raise ValueError("Missing sealed segment manifest")
    return storage.read(p,segment_rows=segment_rows,max_rows=_request_limit(rehearsal,endurance,scope.get("profile")==PREP_PROFILE,scope.get("duration_limit_s")),manifest=manifest)


def analyze(path):
    p=Path(path)
    scope=json.loads((p/"session.json").read_text(encoding="utf-8"))
    rehearsal=scope.get("test_scope")==REHEARSAL_SCOPE
    endurance=scope.get("test_scope")==ENDURANCE_SCOPE
    extended=rehearsal or endurance
    motion_trial=scope.get("test_scope") in (TRIAL_SCOPE,REHEARSAL_SCOPE)
    test_scope=ENDURANCE_SCOPE if endurance else REHEARSAL_SCOPE if rehearsal else TRIAL_SCOPE
    if (scope.get("schema")!=SCHEMA or scope.get("kind") not in ("recorded","simulation")
            or scope.get("target") not in TARGETS
            or scope.get("stationary_only") is not (not motion_trial)
            or (not motion_trial and not endurance and "test_scope" in scope)
            or (motion_trial and (scope.get("profile")!=PREP_PROFILE or scope.get("observed_speed_limit_kmh")!=TRIAL_MAX_SPEED))
            or (rehearsal and (scope.get("kind")!="simulation" or scope.get("port")!="SIM" or scope.get("storage")!=SEGMENT_FORMAT))
            or (motion_trial and not rehearsal and scope.get("storage") is not None)
            or (endurance and (scope.get("profile")!=PREP_PROFILE or scope.get("storage")!=SEGMENT_FORMAT))):
        raise ValueError("Unbekannte Aufzeichnung")
    profile=scope.get("profile","gesamt")
    if profile=="custom":
        stored=scope.get("periods_s")
        if not isinstance(stored,dict):raise ValueError("Missing profile")
        requested=profile_periods(profile,list(stored))
    else:
        requested=profile_periods(profile)
    if scope.get("periods_s")!=requested:
        raise ValueError("Stored profile differs")
    rows,_=read_measurements(p)
    prep=profile==PREP_PROFILE
    if prep:
        if (scope["target"]!="7A" or type(scope.get("duration_limit_s")) is not int
                or not 1<=scope["duration_limit_s"]<=(_duration_limit(rehearsal,endurance,True))
                or scope.get("request_limit")!=_request_limit(rehearsal,endurance,True,scope.get("duration_limit_s"))
                or scope.get("minimum_pause_s")!=PREP_PAUSE
                or scope.get("voltage_interval_s")!=PREP_VOLTAGE_INTERVAL
                or scope.get("road_qualified") is not False):
            raise ValueError("Invalid preparation scope")
        if any(b["elapsed_s"]-a["response_elapsed_s"]<PREP_PAUSE-1e-8 for a,b in zip(rows,rows[1:])):
            raise ValueError("Preparation pause violated")
    if len(rows)>_request_limit(rehearsal,endurance,prep,scope.get("duration_limit_s")) or any(r.get("target")!=scope["target"] for r in rows):
        raise ValueError("Aufzeichnung außerhalb des Umfangs")
    if rows and (rows[0]["command"]!="0100" or
                 any(r["command"] not in requested for r in rows[1:])):
        raise ValueError("Unerwartete Abfrage")
    if rows and len(rows)>1:
        discovery=rows[0]["records"]
        if (rows[0]["status"]!="ok" or len(discovery)!=1
                or discovery[0].get("ecu")!=scope["target"]):
            raise ValueError("Unconfirmed discovery")
        advertised={"01"+v for v in discovery[0].get("supported",[])}
        if any(r["command"] not in advertised for r in rows[1:]):
            raise ValueError("Unadvertised recorded PID")
        if rows[1]["command"]!="010D":
            raise ValueError("Missing first speed observation")
        for i,r in enumerate(rows[1:-1],1):
            if r["command"]=="010D":
                speed=r["records"][0].get("value")
                valid=(type(speed) in (int,float) and 0<=speed<=TRIAL_MAX_SPEED) if motion_trial and i>1 else speed==0
                if r["status"]!="ok" or not valid:
                    raise ValueError("Recording continues after failed speed check")
    result=json.loads((p/"result.json").read_text(encoding="utf-8")) if (p/"result.json").is_file() else None
    if result is not None and result.get("requests")!=len(rows):
        raise ValueError("Anzahl der Abfragen stimmt nicht")
    if endurance and result is not None and (result.get("test_scope")!=ENDURANCE_SCOPE or result.get("road_qualified") is not False):
        raise ValueError("Invalid endurance result")
    if motion_trial and result is not None:
        speeds=[r["records"][0].get("value") for r in rows[1:] if r["command"]=="010D" and r["status"]=="ok"]
        observed=any(type(v) in (int,float) and 0<v<=TRIAL_MAX_SPEED for v in speeds[1:]) and bool(speeds) and speeds[0]==0
        if result.get("test_scope")!=test_scope or result.get("movement_observed") is not observed or result.get("road_qualified") is not False:
            raise ValueError("Trial result differs")
    if prep:
        checks=[]
        with (p/"events.jsonl").open(encoding="utf-8") as events:
            for i,line in enumerate(events):
                if i>10000:raise ValueError("Too many preparation events")
                e=json.loads(line)
                if e.get("event")=="voltage_check":checks.append(e)
        if result is not None and result.get("voltage_checks")!=len(checks):
            raise ValueError("Voltage check count differs")
        traffic=[(r["elapsed_s"],r["response_elapsed_s"]) for r in rows]
        for i,e in enumerate(checks):
            began,ended=e.get("started_elapsed_s"),e.get("elapsed_s")
            if (any(type(t) not in (int,float) or not math.isfinite(t) for t in (began,ended))
                    or not 0<=began<=ended):
                raise ValueError("Invalid voltage check timing")
            traffic.append((began,ended))
            v=e.get("voltage_v")
            valid=type(v) in (float,int) and math.isfinite(v) and VOLTAGE_MIN<=v<=VOLTAGE_MAX
            if type(e.get("accepted")) is not bool or e["accepted"]!=valid:
                raise ValueError("Invalid voltage check")
            if not valid and (i!=len(checks)-1 or any(r["elapsed_s"]>=e["elapsed_s"] for r in rows)):
                raise ValueError("Recording continues after rejected voltage")
        traffic.sort()
        if any(b[0]-a[1]<PREP_PAUSE-1e-8 for a,b in zip(traffic,traffic[1:])):
            raise ValueError("Preparation adapter command pause violated")
        if any(r["status"]!="ok" for r in rows[:-1]):
            raise ValueError("Preparation continues after communication failure")
    series=telemetry.obd_series(rows)
    # A missing scheduling window breaks a plotted curve rather than inserting zero.
    by_label={}
    actual_times={}
    planned_periods={}
    for r in rows:
        if r["command"] in requested:
            t=r.get("elapsed_s")
            if type(t) not in (int,float) or not math.isfinite(t):raise ValueError("Invalid timestamp")
            actual_times.setdefault(r["command"],[]).append(t)
            if scope.get("scheduler")==SCHEDULER:
                v=r.get("effective_period_s")
                if type(v) not in (int,float) or not math.isfinite(v) or v<requested[r["command"]]:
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
        period=requested.get(cmd)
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
        intervals[cmd]={"samples":len(times),"original_target_s":requested[cmd],
                        "mean_interval_s":sum(gaps)/len(gaps) if gaps else None,
                        "max_interval_s":max(gaps) if gaps else None}
    return {"kind":scope["kind"],"target":scope["target"],"requests":len(rows),
            "scheduler":scope.get("scheduler","fixed_v1"),"profile":profile,"intervals":intervals,
            "statuses":dict(Counter(r["status"] for r in rows)),
            "channels":channels,"result":result,"road_qualified":False,
            **({"test_scope":test_scope} if motion_trial or endurance else {})},series


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    for action in ("demo","record"):
        a=sub.add_parser(action)
        a.add_argument("--target",choices=TARGETS,required=True)
        a.add_argument("--seconds",type=int,default=60)
        a.add_argument("--out",type=Path)
        a.add_argument("--profile",choices=PROFILE_LABELS,default="gesamt")
        a.add_argument("--pid",action="append",choices=PERIODS)
        a.add_argument("--segmented",action="store_true",help="Segmentierte Standaufzeichnung")
        if action=="record":
            a.add_argument("--port",required=True)
            a.add_argument("--confirm-stationary",action="store_true")
    a=sub.add_parser("rehearse",help="Bis zu vier virtuelle Stunden; kein Fahrzeugzugriff")
    a.add_argument("out",type=Path)
    a.add_argument("--seconds",type=int,default=REHEARSAL_SECONDS)
    a=sub.add_parser("analyze");a.add_argument("path",type=Path)
    args=parser.parse_args()
    if args.action=="analyze":p=args.path
    elif args.action=="rehearse":
        p=args.out
        demo(p,"7A",args.seconds,profile=PREP_PROFILE,
             segmented=True,motion_trial=True,rehearsal=True)
    else:
        p=args.out or drive_logger.new_path()
        if args.action=="demo":demo(p,args.target,args.seconds,profile=args.profile,custom=args.pid,segmented=args.segmented)
        else:capture(args.port,args.target,p,seconds=args.seconds,confirmed=args.confirm_stationary,
                     profile=args.profile,custom=args.pid,segmented=args.segmented)
    report,_=analyze(p)
    print(json.dumps({"path":str(p),**report},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
