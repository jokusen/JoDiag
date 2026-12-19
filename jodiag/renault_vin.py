"""Experimental, explicitly enrolled Renault KWP VIN fallback.

Only previously observed ECUs, selected local VIN layouts, rechecked STD_A
identity and one fixed VIN read per session. Does not authorize any other
OEM read or imply exact ECU database compatibility.
"""
import json
import time
from pathlib import Path
from . import auto_vehicle,ddt_offline,renault_ident_live,renault_reads,kwp_live
from .elm_probe import _exchange,probe
from .live_run import open_serial

def default_path():
    return Path(__file__).resolve().parents[1]/"private"/"renault-vin-profile.json"

def abs_path():
    return default_path().with_name("renault-abs-vin-profile.json")

def crc(data):
    # CRC-16/X-25, reflected polynomial, little-endian result.
    n=0xffff
    for b in data:
        n^=b
        for _ in range(8):n=(n>>1)^0x8408 if n&1 else n>>1
    return (n^0xffff).to_bytes(2,"little")

def layout(source,member,project,target):
    d=renault_ident_live.definition(source,member,project,target)
    t,m=ddt_offline.read_xml(source,member)
    if d["sha256"]!=m["sha256"]:raise ValueError("Definition changed")
    defs=ddt_offline.data_index(t)
    matches=[]
    for req in ddt_offline.children(ddt_offline.one(t,"Requests"),"Request"):
        sent=ddt_offline.children(req,"Sent")
        if len(sent)!=1:continue
        x=ddt_offline.children(sent[0],"SentBytes")
        if len(x)!=1 or (x[0].text or "").strip().upper()!="2181":continue
        rec=ddt_offline.one(req,"Received")
        fields=ddt_offline.children(rec,"DataItem")
        reply=ddt_offline.children(rec,"ReplyBytes")
        if (len(sent[0])!=1 or rec.get("MinBytes")!="21" or len(fields)!=2
                or len(reply)>1 or len(rec)!=2+len(reply)
                or (reply and (reply[0].text or "").strip().upper()!="6181")):
            raise ValueError("Unsupported VIN layout")
        by={f.get("Name"):f for f in fields}
        checks=[name for name in ("CRC_VIN","VIN-CRC","VIN_CRC") if name in by]
        if len(checks)!=1 or "VIN" not in by:raise ValueError("Missing VIN/CRC fields")
        for name,pos,count in (("VIN","3","17"),(checks[0],"20","2")):
            item=by[name]
            if name not in defs:raise ValueError("Missing or ambiguous VIN definition")
            b=ddt_offline.one(defs[name],"Bytes")
            if item.get("FirstByte")!=pos or item.get("BitOffset","0")!="0" or b.get("count")!=count:
                raise ValueError("Unexpected VIN field layout")
        matches.append(req)
    if len(matches)!=1:raise ValueError("Unique local VIN read required")
    return m["sha256"]

def prepare(source,member,project,target,identity_log):
    digest=layout(source,member,project,target)
    raw=renault_reads.identity_frame(identity_log)
    ids=renault_reads.identifiers(raw,target)
    return {"source":str(Path(source).resolve()),"member":member,"project":project,"target":target,
            "definition_sha256":digest,"identifiers":list(ids)}

def prepare_abs(source,member,project,identifiers,scn_log,history):
    """Prepare a separate, local Clio ABS candidate from external evidence.

    The earlier ECU identifiers are an operator-supplied observation;
    they must match one local definition and be read again live.
    """
    from . import icarsoft_vin_evidence
    digest=layout(source,member,project,"01")
    t,m=ddt_offline.read_xml(source,member)
    if project.casefold()!="x65" or m["sha256"]!=digest:
        raise ValueError("Only unchanged Clio x65 ABS definition supported")
    from .database import FIELDS
    ids=tuple(identifiers)
    if len(ids)!=4 or not all(isinstance(s,str) and s for s in ids):
        raise ValueError("Four observed identifiers required")
    exact=[a for a in ddt_offline.children(ddt_offline.one(t,"AutoIdents"),"AutoIdent")
           if tuple(a.get(k,"").strip().upper() for k in FIELDS)==ids]
    if len(exact)!=1:raise ValueError("Unique exact ABS definition required")
    ev=icarsoft_vin_evidence.load(scn_log,history)
    if len(ev["candidates"])!=1 or ev["candidates"][0]["ecu"]!="01":
        raise ValueError("Unique recorded ABS VIN evidence required")
    return {"source":str(Path(source).resolve()),"member":member,"project":project,"target":"01",
            "definition_sha256":digest,"identifiers":list(ids),
            "reference":{"scn":str(Path(scn_log).resolve()),"history":str(Path(history).resolve()),
                         "scn_sha256":ev["source_sha256"],"history_sha256":ev["history_sha256"]}}

def validate_abs(row):
    from . import icarsoft_history
    if not isinstance(row,dict) or set(row)!={"source","member","project","target","definition_sha256","identifiers","reference"}:
        raise ValueError("Invalid ABS profile")
    ref=row["reference"]
    if not isinstance(ref,dict) or set(ref)!={"scn","history","scn_sha256","history_sha256"}:
        raise ValueError("Invalid ABS evidence reference")
    checked=prepare_abs(row["source"],row["member"],row["project"],row["identifiers"],ref["scn"],ref["history"])
    if checked!=row:raise ValueError("ABS evidence or definition changed")
    history=icarsoft_history.load(ref["history"])
    if history["source_sha256"]!=ref["history_sha256"]:raise ValueError("Reference report changed")
    return history["vin"]

def load_abs(path=None):
    p=Path(path) if path is not None else abs_path()
    if not p.exists():return []
    if p.stat().st_size>65536:raise ValueError("ABS VIN profile too large")
    obj=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(obj,dict) or obj.get("schema")!="jodiag.renault_abs_vin.v1":
        raise ValueError("Invalid ABS VIN profile")
    row=obj.get("target");validate_abs(row)
    return [row]

def load(path=None):
    if path is None and abs_path().exists():return load_abs()
    p=Path(path) if path is not None else default_path()
    if not p.exists():return []
    if p.stat().st_size>65536:raise ValueError("VIN profile too large")
    obj=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(obj,dict) or obj.get("schema")!="jodiag.renault_vin.v1":raise ValueError("Invalid VIN profile")
    rows=obj.get("targets")
    if not isinstance(rows,list) or not 1<=len(rows)<=2:raise ValueError("One or two enrolled ECUs required")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"source","member","project","target","definition_sha256","identifiers"}:raise ValueError("Invalid enrolled ECU")
        if r["target"] in seen:raise ValueError("Duplicate target")
        seen.add(r["target"])
        if layout(r["source"],r["member"],r["project"],r["target"])!=r["definition_sha256"]:raise ValueError("VIN definition changed")
        ids=r["identifiers"]
        if not isinstance(ids,list) or len(ids)!=4 or not all(isinstance(s,str) and s for s in ids):raise ValueError("Invalid identity")
    return rows

def parse(raw,target):
    payload,nrc=renault_reads.unwrap(raw,target,0x21,b"\x61\x81")
    if nrc is not None:return {"status":"negative_response","nrc":nrc}
    b=bytes.fromhex(payload)
    if len(b)!=21:raise ValueError("Unexpected VIN length")
    field=b[2:19]
    # Structurally valid response does not imply a programmed VIN.
    # Preserve only non-identifying diagnostics for unusable fields.
    blank={"ff_bytes":field.count(255),"zero_bytes":field.count(0),
           "space_bytes":field.count(32),"non_ascii_bytes":sum(x>127 for x in field)}
    if all(x in (0,32,255) for x in field):
        return {"status":"vin_blank_or_erased","field_diagnostics":blank}
    try:v=field.decode("ascii")
    except UnicodeDecodeError:
        return {"status":"vin_invalid_encoding","field_diagnostics":blank}
    if not auto_vehicle.valid_vin(v):
        return {"status":"vin_invalid_characters","field_diagnostics":blank}
    if crc(b[2:19])!=b[19:]:raise ValueError("VIN CRC mismatch")
    return {"status":"vin_read","vin":v,"vin_crc_verified":True}

# Conservative idle interval after explicitly closing the previous K-line
# session. This is a recovery hypothesis, not a measured ECU requirement.
QUIET_SECONDS=5.5

def fallback(port,baud,standard,targets,*,confirmed=False,factory=open_serial,cancelled=lambda:False,notify=lambda s:None,delay=time.sleep):
    if confirmed is not True:raise ValueError("Explicit experimental Renault VIN approval required")
    if standard.get("status")!="vin_unavailable" or standard.get("protocol_number")!="5":
        return standard
    expected_vin=None
    if any("reference" in r for r in targets):
        if len(targets)!=1:raise ValueError("Separate ABS profile required")
        expected_vin=validate_abs(targets[0])
        # Generic emissions discovery cannot see ABS. Permit only this
        # explicitly enrolled target when the known generic responders
        # are both present. The fresh STD_A check remains mandatory.
        if set(standard["ecus"])!={"7A","6E"}:
            return {**standard,"fallback_status":"clio_reference_scope_unconfirmed"}
        eligible=targets
    else:
        eligible=[r for r in targets if r["target"] in standard["ecus"]]
    if not eligible:return {**standard,"fallback_status":"no_enrolled_observed_ecu"}
    if len(eligible)>2 or len({r["target"] for r in eligible})!=len(eligible):raise ValueError("Invalid fallback targets")
    results=[];requests=standard["vehicle_requests_sent"];trace=[]
    start=time.monotonic()
    def event(target,stage,**extra):
        trace.append({"ecu":target,"stage":stage,"elapsed_s":round(time.monotonic()-start,3),**extra})
    def finish(status,**extra):
        # A partial VIN read must never authorize association after an
        # interrupted or unsuccessfully closed second session.
        return {**standard,"status":"cancelled" if status=="cancelled" else "vin_unavailable",
                "fallback_status":status,"vehicle_requests_sent":requests,"fallback_trace":trace,
                "fallback_results":results,"vin":None,"vins":[],"database_compatibility_verified":False,**extra}
    for r in eligible:
        if cancelled():return finish("cancelled")
        target=r["target"]
        if layout(r["source"],r["member"],r["project"],target)!=r["definition_sha256"]:raise ValueError("VIN definition changed")
        notify("Renault FIN-Prüfung – ECU "+target)
        phase="open";outcome=None;close_ok=False
        try:
            with factory(port,baud) as t:
                def adapter(command,stage=None,timeout=3):
                    nonlocal phase
                    phase=stage or command
                    response=_exchange(t,command,timeout=timeout)
                    event(target,phase,command=command,response=response)
                    return response
                phase="voltage"
                voltage=probe(t)["voltage_v"];event(target,phase,voltage_v=voltage)
                if voltage is None or not 11.8<=voltage<=15:return finish("voltage_unconfirmed")
                try:
                    if cancelled():outcome="cancelled"
                    if outcome is None and adapter("ATPC","pre_close")!="OK":
                        outcome="pre_close_failed"
                    if outcome is None:
                        # ATD restores session defaults; choose fixed protocol 5
                        # and disable periodic wakeup before the quiet interval.
                        for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1"):
                            if cancelled():outcome="cancelled";break
                            if adapter(c)!="OK":outcome="setup_rejected";break
                    if outcome is None and adapter("ATDPN","protocol_check")!="5":
                        outcome="protocol_not_fixed"
                    if outcome is None:
                        notify("K-Leitung: Ruhezeit vor neuer Sitzung …")
                        event(target,"quiet_start",planned_seconds=QUIET_SECONDS)
                        phase="quiet"
                        for _ in range(22):
                            if cancelled():outcome="cancelled";break
                            delay(.25)
                        if cancelled():outcome="cancelled"
                        if outcome is None:event(target,"quiet_complete")
                    if outcome is None:
                        # Recheck voltage after the idle period; adapter-only.
                        phase="voltage_recheck";voltage=probe(t)["voltage_v"]
                        event(target,phase,voltage_v=voltage)
                        if voltage is None or not 11.8<=voltage<=15:outcome="voltage_unconfirmed"
                    if outcome is None and cancelled():outcome="cancelled"
                    if outcome is None and adapter("ATFI","fast_init",timeout=8) not in renault_ident_live.INIT_OK:
                        outcome="init_not_confirmed"
                    if outcome is None and cancelled():outcome="cancelled"
                    if outcome is None:
                        phase="identity";requests+=1;raw=_exchange(t,"2180")
                        if raw in kwp_live.STATUS:
                            event(target,phase,response=raw);outcome="identity_changed_or_unavailable"
                        else:
                            ids=list(renault_reads.identifiers(raw,target))
                            event(target,phase,identifiers=ids,matched=ids==r["identifiers"])
                            if ids!=r["identifiers"]:outcome="identity_changed_or_unavailable"
                    if outcome is None and cancelled():outcome="cancelled"
                    if outcome is None:
                        phase="vin_read";requests+=1;raw=_exchange(t,"2181")
                        decoded={"status":"vin_unavailable","adapter_status":raw} if raw in kwp_live.STATUS else parse(raw,target)
                        # Trace deliberately does not contain VIN or raw VIN payload.
                        event(target,phase,status=decoded["status"],nrc=decoded.get("nrc"),crc_verified=decoded.get("vin_crc_verified"),field_diagnostics=decoded.get("field_diagnostics"))
                        results.append({"ecu":target,"identifiers":r["identifiers"],**decoded})
                except (OSError,ValueError) as exc:
                    event(target,phase,error=str(exc));outcome="communication_error"
                finally:
                    try:
                        close_ok=adapter("ATPC","close")=="OK"
                    except (OSError,ValueError) as exc:
                        event(target,"close",error=str(exc))
                if not close_ok:return finish("session_close_failed",prior_failure=outcome)
                if outcome is not None:return finish(outcome)
        except (OSError,ValueError) as exc:
            event(target,phase,error=str(exc));return finish("communication_error")
    if cancelled():return finish("cancelled")
    vins={r["vin"] for r in results if r["status"]=="vin_read"}
    if expected_vin is not None and vins and vins!={expected_vin}:
        return finish("reference_vin_conflict")
    return {**standard,"status":"vin_read" if len(vins)==1 else "vin_conflict" if vins else "vin_unavailable",
            "vin":next(iter(vins)) if len(vins)==1 else None,"vins":[r for r in results if r["status"]=="vin_read"],
            "fallback_results":results,"fallback_trace":trace,"vin_method":"experimental_renault_2181","vehicle_requests_sent":requests,
            "database_compatibility_verified":False,"reference_vin_matched":expected_vin is not None and vins=={expected_vin},"note":"VIN-only experimental read; no other OEM service authorized."}
