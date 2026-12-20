"""Offline import of user-owned iCarsoft diagnostic history reports.

Supports the observed APP_PARAM / DIAG_PARAM / VEH_INFO / DTC_REPORT
format. These are historical report summaries, not bus captures.
No access to firmware, licensing or protected application data.
"""
import configparser
import hashlib
from pathlib import Path
import re
from .auto_vehicle import valid_vin

MAX_BYTES=2*1024*1024

def decode(raw,*,multi_brand=False):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_BYTES:
        raise ValueError("Invalid history report size")
    # Observed history reports use a per-file single-byte XOR encoding.
    key=raw[0]^ord("[")
    data=bytes(b^key for b in raw)
    if not data.startswith(b"[APP_PARAM]"):
        raise ValueError("Unknown iCarsoft history format")
    text=data.decode("cp1252")
    if any(ord(c)<32 and c not in "\r\n\t" for c in text):
        raise ValueError("Unexpected control character in report")
    p=configparser.ConfigParser(interpolation=None,strict=True,delimiters=("=",),comment_prefixes=(),inline_comment_prefixes=None)
    p.optionxform=str
    try:p.read_string(text)
    except configparser.Error as exc:raise ValueError("Invalid history sections") from exc
    if p.defaults():raise ValueError("Unexpected default fields")
    required={"APP_PARAM","DIAG_PARAM","VEH_INFO","DTC_REPORT"}
    if not required<=set(p.sections()):raise ValueError("Missing history sections")
    def count(section,key,maximum):
        v=section.get(key,"")
        if not re.fullmatch(r"[0-9]{1,5}",v) or int(v)>maximum:raise ValueError("Invalid report count")
        return int(v)
    def value(section,key):
        if key not in section or len(section[key])>4096 or "\n" in section[key]:raise ValueError("Invalid or missing report field")
        return section[key]
    app=p["APP_PARAM"];diag=p["DIAG_PARAM"];info=p["VEH_INFO"];report=p["DTC_REPORT"]
    vin=value(diag,"VIN") if not multi_brand or "VIN" in diag else None
    fields=[{"title":value(info,f"{i:02d}_Title"),"value":value(info,f"{i:02d}_Value")} for i in range(1,count(info,"Num",100)+1)]
    vin_fields=[x["value"] for x in fields if x["title"].strip().casefold() in ("fahrgestellnummer","vin","vehicle identification number")]
    if multi_brand and vin is None:
        if len(set(vin_fields))>1:raise ValueError("Conflicting VIN fields")
        vin=vin_fields[0] if vin_fields else None
    if vin_fields and any(v!=vin for v in vin_fields):raise ValueError("Conflicting VIN fields")
    systems=[];n=count(report,"SysNum",100);declared=count(report,"DtcCount",10000)
    expected=required|{f"{i:02d}_SYSTEM" for i in range(1,n+1)}
    extra=set(p.sections())-expected
    if not expected<=set(p.sections()) or extra-({"Check_INFO","RULE_INFO"} if multi_brand else set()):raise ValueError("Unexpected or missing system sections")
    for i in range(1,n+1):
        section=p[f"{i:02d}_SYSTEM"];records=[]
        for j in range(1,count(section,"DtcNum",1000)+1):
            records.append({k:value(section,f"{j:02d}_{suffix}") for k,suffix in (("code_raw","Code"),("status_raw","Status"),("description","Content"))})
        systems.append({"name":value(section,"Name"),"status_raw":value(section,"Status"),"records":records})
    actual=sum(len(s["records"]) for s in systems)
    return {"schema":"jodiag.icarsoft_history.v1","kind":"external_historical_report",
            "source_sha256":hashlib.sha256(raw).hexdigest(),
            "format":"iCarsoft history INI / observed single-byte encoding",
            "brand_raw":value(app,"Brand"),"version":value(app,"Version"),
            "vin":vin if isinstance(vin,str) and valid_vin(vin) else None,
            "vin_select_raw":value(diag,"VIN_Select") if not multi_brand or "VIN_Select" in diag else None,
            "uninterpreted_sections":sorted(extra),"import_mode":"multi_brand" if multi_brand else "strict",
            "vin_from_vehicle_fields":multi_brand and "VIN" not in diag and bool(vin_fields),
            "vehicle_fields":fields,"systems":systems,"declared_dtc_count":declared,
            "parsed_dtc_count":actual,"count_matches":declared==actual,
            "vehicle_identity_verified":False,"fault_memory_complete_verified":False,
            "vehicle_requests_sent":0,
            "note":"Historical tester report; raw code/status retained, no automatic code conversion, no verified live VIN source or complete ECU scan."}

def load(path,*,multi_brand=False):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("History report too large")
    r=decode(p.read_bytes(),multi_brand=multi_brand)
    # The observed filename carries a date and a second VIN field.
    m=re.match(r"^(\d{14})_([A-HJ-NPR-Z0-9]{17})_",p.name)
    if m:
        from datetime import datetime
        r["report_local_time"]=datetime.strptime(m[1],"%Y%m%d%H%M%S").isoformat()
        if r["vin"]!=m[2] and (not multi_brand or r["vin"] is not None):raise ValueError("Filename VIN conflicts with report")
        r["filename_vin_consistent"]=r["vin"]==m[2]
    return r

def compare(earlier_path,later_path):
    """Compare two same-VIN reports, not the physical state of the vehicle."""
    a,b=load(earlier_path),load(later_path)
    if a["vin"] is None or a["vin"]!=b["vin"] or a["brand_raw"]!=b["brand_raw"]:
        raise ValueError("Same valid reference VIN and brand required")
    if a["version"]!=b["version"]:
        raise ValueError("Different diagnostic package versions; manual comparison required")
    if not all(r.get("filename_vin_consistent") and r["count_matches"] for r in (a,b)):
        raise ValueError("Consistent report timestamps, VIN and counts required")
    if a["report_local_time"]>=b["report_local_time"]:
        raise ValueError("Select earlier report first")
    def index(r):
        out={}
        for system in r["systems"]:
            for record in system["records"]:
                key=(system["name"],record["code_raw"])
                if key in out:raise ValueError("Duplicate system/code; manual comparison required")
                out[key]=record
        return out
    old,new=index(a),index(b)
    rows=[]
    for key in sorted(old.keys()|new.keys()):
        x,y=old.get(key),new.get(key)
        status=("reported_in_both" if x is not None and y is not None
                else "reported_only_later" if y is not None else "reported_only_earlier")
        rows.append({"system":key[0],"code_raw":key[1],"comparison":status,
                     "earlier":x,"later":y,
                     "status_changed":x["status_raw"]!=y["status_raw"] if x is not None and y is not None else None,
                     "description_changed":x["description"]!=y["description"] if x is not None and y is not None else None})
    return {"schema":"jodiag.icarsoft_comparison.v1","kind":"external_historical_comparison",
            "earlier":{"time":a["report_local_time"],"sha256":a["source_sha256"],"count":a["parsed_dtc_count"]},
            "later":{"time":b["report_local_time"],"sha256":b["source_sha256"],"count":b["parsed_dtc_count"]},
            "version":a["version"],"same_reference_vin":True,"records":rows,
            "reported_in_both":sum(r["comparison"]=="reported_in_both" for r in rows),
            "reported_only_earlier":sum(r["comparison"]=="reported_only_earlier" for r in rows),
            "reported_only_later":sum(r["comparison"]=="reported_only_later" for r in rows),
            "fault_memory_complete_verified":False,"repair_verified":False,"vehicle_requests_sent":0,
            "note":"Only compares entries contained in the reports. Missing entries do not prove faults were cleared or repaired; scan scope and operating conditions remain unverified."}
