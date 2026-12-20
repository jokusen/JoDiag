"""Bounded read-only scan of six observed Clio X65 ECU addresses.

Local candidate files permit identification only. Exact database matches
are separately checked; no automatic measurement or DTC reads.
"""
import json
from datetime import datetime,timezone
from pathlib import Path
import time
from . import auto_vehicle,renault_vin,renault_ident_live,renault_kwp_id,kwp_live,database,ddt_offline,ddt_fault_response
from .elm_probe import probe,_exchange
from .live_run import open_serial

TARGETS=(
    ("01","ABS",None),
    ("7A","Injection","ecus/5NR_motD4_X06_BVR,_76,_65_ph_1___2_bis.xml"),
    ("6E","BVA","ecus/BVR_X65.xml"),
    ("26","UCH","ecus/UCH___X65_Phase_2_Soft4.1a5.2.xml"),
    ("2C","Airbag","ecus/AIRBAG_TEMIC_X90_bis_20110120T125412.xml"),
    ("04","EPS","ecus/DAE_X65_V2.6_20100520T084540.xml"),
)

def prepare(profile):
    renault_vin.validate_abs(profile)
    if profile["project"].casefold()!="x65" or profile["target"]!="01":
        raise ValueError("Clio ABS reference required")
    rows=[]
    for target,group,member in TARGETS:
        member=member or profile["member"]
        d=renault_ident_live.definition(profile["source"],member,"x65",target)
        rows.append({"target":target,"group":group,"member":member,"sha256":d["sha256"]})
    return rows

def compare_identity(source,index,row,identity):
    """Use raw supplier bytes without guessing padding or encodings."""
    if identity.get("status")!="candidate_identifiers" or identity.get("address")!=row["target"]:
        raise ValueError("Positive identification from expected source required")
    supplier=bytes.fromhex(identity["supplier_hex"])
    if len(supplier)!=3:raise ValueError("Invalid supplier length")
    printable=all(32<=v<=126 for v in supplier) and bool(supplier.strip())
    ids=[identity["diagnostic_version"],supplier.decode("ascii").strip() if printable else "<UNCONFIRMED>",identity["software"],identity["version"]]
    hits=database.compare(index,row["group"],ids,"x65")
    exact=sorted({h["file"] for h in hits if printable and h["exact"] and h["project_match"] and h["file"]})
    out={"identifiers":ids,"supplier_hex":supplier.hex().upper(),"supplier_ascii_confirmed":printable,
         "database_status":"supplier_encoding_unconfirmed" if not printable else "ambiguous" if len(exact)>1 else "revision_unconfirmed",
         "exact_files":exact,"near_candidates":hits[:8],"read_candidates":[],"dtc_layout":None,
         "automatic_reads_authorized":False,"write_authorized":False}
    if len(exact)!=1:return out
    member="ecus/"+exact[0]
    try:
        d=renault_ident_live.definition(source,member,"x65",row["target"])
        t,m=ddt_offline.read_xml(source,member)
        matches=[a for a in ddt_offline.children(ddt_offline.one(t,"AutoIdents"),"AutoIdent")
                 if [a.get(k,"").strip().upper() for k in database.FIELDS]==[i.upper() for i in ids]]
        if len(matches)!=1 or d["sha256"]!=m["sha256"]:raise ValueError("Exact XML identity unconfirmed")
        c=ddt_offline.catalog(source,member)
        if c["sha256"]!=m["sha256"]:raise ValueError("Definition changed")
        out.update(database_status="exact_local_definition",definition_member=member,definition_sha256=m["sha256"],
                   read_candidates=[{"prefix":r["prefix"],"name":r["name"],"field_count":len(r["fields"])} for r in c["requests"]])
        try:
            r=ddt_fault_response.decode(source,member,"57 00",kind="simulation")
            if r["sha256"]==m["sha256"]:out["dtc_layout"]=r["status_layout"]
        except ValueError:pass
    except (ValueError,KeyError,OSError) as exc:out.update(database_status="definition_review_required",definition_error=str(exc))
    return out

def run(port,baud,profile,*,confirmed=False,factory=open_serial,cancelled=lambda:False,notify=lambda _:None,delay=time.sleep):
    if confirmed is not True:raise ValueError("Explicit stationary Clio scan approval required")
    plans=prepare(profile);source=profile["source"];index=database.load(source)
    rows=[{**p,"status":"not_read"} for p in plans]
    result={"schema":"jodiag.clio_scan.v1","kind":"recorded" if factory is open_serial else "simulation","scan_status":"identity_unconfirmed","status":"vin_unavailable",
            "ecus":[],"vehicle_requests_sent":0,"scan_results":rows,"planned_count":len(rows),"identified_count":0,"exact_definition_count":0,"full_vehicle_scan_verified":False,
            "configuration_written":False,"faults_cleared":False}
    if cancelled():return {**result,"status":"cancelled","scan_status":"cancelled"}
    standard=auto_vehicle.identify(port,baud,confirmed=True,factory=factory,cancelled=cancelled,notify=notify)
    result.update(standard)
    if standard.get("status")!="vin_unavailable" or standard.get("protocol_number")!="5":
        return {**result,"scan_status":"standard_scope_unconfirmed"}
    check=renault_vin.fallback(port,baud,standard,[profile],confirmed=True,factory=factory,cancelled=cancelled,notify=notify,delay=delay)
    result.update(check)
    if check.get("status")!="vin_read" or check.get("reference_vin_matched") is not True:
        return {**result,"scan_status":"reference_identity_unconfirmed"}
    abs_id=profile["identifiers"]
    rows[0].update(status="identified",session_closed=True,**compare_identity(source,index,rows[0],
                   {"status":"candidate_identifiers","address":"01","diagnostic_version":abs_id[0],
                    "supplier_hex":abs_id[1].encode("ascii").hex(),"software":abs_id[2],"version":abs_id[3]}))
    for row in rows[1:]:
        if cancelled():result["scan_status"]="cancelled";break
        target=row["target"];notify("Clio: "+row["group"]+" ("+target+")")
        if renault_ident_live.definition(source,row["member"],"x65",target)["sha256"]!=row["sha256"]:
            row["status"]="definition_changed";result["scan_status"]="stopped_definition";break
        close_ok=False;stop=False
        try:
            with factory(port,baud) as t:
                try:
                    v=probe(t)["voltage_v"];row["voltage_v"]=v
                    if v is None or not 11.8<=v<=15:row["status"]="voltage_unconfirmed";stop=True
                    else:
                        for c in ("ATPC",)+kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1"):
                            if cancelled():row["status"]="cancelled";stop=True;break
                            if _exchange(t,c)!="OK":raise OSError("Adapter setup rejected")
                        if not stop:
                            if _exchange(t,"ATDPN")!="5":raise ValueError("Protocol mismatch")
                            for _ in range(22):
                                if cancelled():row["status"]="cancelled";stop=True;break
                                delay(.25)
                        if not stop:
                            v=probe(t)["voltage_v"];row["voltage_recheck_v"]=v
                            if v is None or not 11.8<=v<=15:row["status"]="voltage_unconfirmed";stop=True
                        if not stop and cancelled():row["status"]="cancelled";stop=True
                        if not stop:
                            init=_exchange(t,"ATFI",timeout=8)
                            row["initialization"]=init
                            if init not in renault_ident_live.INIT_OK:row["status"]="init_not_confirmed"
                            elif cancelled():row["status"]="cancelled";stop=True
                            else:
                                result["vehicle_requests_sent"]+=1
                                raw=_exchange(t,"2180");row["raw_identity"]=raw
                                if raw in kwp_live.STATUS:row["status"]="no_identification"
                                else:
                                    ident=renault_kwp_id.decode(raw,target)
                                    row["status"]=ident["status"]
                                    if ident["status"]=="candidate_identifiers":
                                        row.update(compare_identity(source,index,row,ident));row["status"]="identified"
                                    elif ident.get("nrc"):row["nrc"]=ident["nrc"]
                except (OSError,ValueError,KeyError) as exc:
                    row["status"]="communication_error";row["error"]=str(exc);stop=True
                finally:
                    try:close_ok=_exchange(t,"ATPC")=="OK"
                    except (OSError,ValueError):pass
        except (OSError,ValueError) as exc:
            row["status"]="communication_error";row["error"]=str(exc);stop=True
        row["session_closed"]=close_ok
        if not close_ok:row["status"]="session_close_failed";stop=True
        if stop:
            result["scan_status"]="stopped_"+row["status"];break
    else:result["scan_status"]="completed_known_targets"
    result["identified_count"]=sum(r["status"]=="identified" and r.get("session_closed") is True for r in rows)
    result["exact_definition_count"]=sum(r["status"]=="identified" and r.get("session_closed") is True and r.get("database_status")=="exact_local_definition" for r in rows)
    result["planned_count"]=len(rows)
    return result

def save(result,folder=None):
    if result.get("schema")!="jodiag.clio_scan.v1":raise ValueError("Expected Clio scan result")
    p=Path(folder) if folder is not None else renault_vin.default_path().parent/"clio-tests"
    p.mkdir(parents=True,exist_ok=True)
    file=p/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+"-guided-scan.json")
    with file.open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    return file
