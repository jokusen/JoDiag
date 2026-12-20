"""Derived workshop view of completed standard OBD inventory captures."""
from collections import defaultdict
from pathlib import Path
from html import escape
import hashlib,json,math
from . import dtc_info,knowledge,fault_reasoning

# Generic context recommendations, not OEM-specific diagnostic commands.
TOPICS={
"P010":("air_path",),"P011":("coolant","intake_temp"),"P012":("throttle",),
"P013":("lambda",),"P017":("fuel_control","air_path","fuel_supply"),
"P020":("fuel_supply","electrical"),"P023":("fuel_supply","air_path"),
"P029":("air_path",),"P030":("ignition","fuel_control","fuel_supply"),
"P042":("lambda","fuel_control","ignition"),"P056":("electrical",),
"U010":("electrical",),"P07":("transmission",)}
CONTEXT=(0x0C,0x05,0x42,0x0D,0x04,0x0F,0x11,0x46)
ADDITIONAL={"fuel_control":(0x08,0x09,0x0C,0x05,0x10,0x0B),"coolant":(0x0F,0x46),
"air_path":(0x33,0x0C,0x04),"lambda":(0x05,0x0C,0x06,0x07),"ignition":(0x0C,0x04,0x05,0x42),
"fuel_supply":(0x0C,0x06,0x07),"electrical":(0x0C,)}

def topics(code):
    return next((v for k,v in TOPICS.items() if code.startswith(k)),())

def recommendation(known,health,numeric):
    cards={c["id"]:c for c in knowledge.catalog()}
    ranked=defaultdict(set);reasons=defaultdict(set);detail={}
    for ecu,pids in sorted(known.items()):
        available={int(p,16) for p in pids}&set(numeric)
        relevant={}
        for service,row in health.get(ecu,{}).items():
            if service not in ("03","07","0A") or row.get("status")!="ok":continue
            for code in row.get("codes",[]):
                for topic in topics(code):
                    for pid in [int(x[2:],16) for x in cards[topic]["pids"] if x.startswith("01")]+list(ADDITIONAL.get(topic,())):
                        if pid in available:relevant.setdefault(pid,set()).add(code)
        for pid,codes in relevant.items():
            ranked[pid].add(ecu);reasons[pid].update(codes)
        detail[ecu]={"relevant":[{"pid":f"{pid:02X}","label":numeric[pid][0],"codes":sorted(codes)} for pid,codes in sorted(relevant.items())],
                     "available_numeric_pids":[f"{p:02X}" for p in sorted(available)]}
    ordered=sorted(ranked,key=lambda p:(-len(reasons[p]),-len(ranked[p]),p))
    available={int(p,16) for v in known.values() for p in v}&set(numeric)
    selected=(ordered+[p for p in CONTEXT if p in available and p not in ordered])[:8]
    return {"selected":[f"{p:02X}" for p in selected],"deferred":[f"{p:02X}" for p in ordered if p not in selected],
            "per_ecu":detail,"selection_basis":"advertised numeric PIDs, recorded generic DTC context, then baseline",
            "automatic_execution":False}

def measurements(result):
    data=defaultdict(list)
    for tx in result["transactions"]:
        cmd=tx["command"]
        if not (cmd.startswith("01") or cmd.startswith("02")):continue
        for r in tx["records"]:
            v=r.get("value")
            if r.get("status")!="ok" or type(v) not in (int,float) or not math.isfinite(v):continue
            data[(r["ecu"],cmd,r["label"],r["unit"])].append(v)
    return [{"ecu":e,"command":c,"scope":"freeze_frame" if c.startswith("02") else "live","label":l,"unit":u,
             "samples":len(v),"min":min(v),"max":max(v),"mean":sum(v)/len(v)} for (e,c,l,u),v in sorted(data.items())]

def overview(result,numeric):
    health=result.get("emissions_status",{});advanced=result.get("advanced_status",{})
    known={e["address"]:e["advertised_live_pids"] for e in result["ecus"]}
    plan=recommendation(known,health,numeric)
    values=measurements(result);cards={c["id"]:c for c in knowledge.catalog()}
    ecus=[]
    for e in result["ecus"]:
        addr=e["address"];h=health.get(addr,{})
        faults={};findings={}
        for cmd,name in (("03","confirmed"),("07","pending"),("0A","permanent")):
            r=h.get(cmd,{"status":"not_requested"})
            faults[name]={"status":r["status"],"codes":r.get("codes") if r["status"]=="ok" else None}
            for code in faults[name]["codes"] or []:findings.setdefault(code,[]).append(name)
        checks=[]
        for code,categories in sorted(findings.items()):
            definition=dtc_info.explain(code);rules=fault_reasoning.RULES.get(code)
            refs=[cards[t] for t in topics(code)]
            checks.append({"code":code,"categories":categories,"meaning":definition["meaning"],
                "candidate_causes":list(rules[1])+["Andere oder kombinierte Ursache"] if rules else ["Ursache offen"],
                "checks":list(dict.fromkeys(([definition["check"]] if definition["check"] else ["Passende Herstellerdefinition prüfen"])+[c for ref in refs for c in ref["checks"]])),
                "conditions":list(dict.fromkeys(c for ref in refs for c in ref["conditions"])),"sources":list(dict.fromkeys(c for ref in refs for c in ref["sources"]))})
        r=h.get("0101",{});monitors=r.get("monitors",[]) if r.get("status")=="ok" else []
        counts={k:sum(m["status"]==k for m in monitors) for k in ("complete","incomplete","not_supported")}
        info={}
        for cmd,rows in advanced.get("responses",{}).items():
            if cmd.startswith("09") and rows.get(addr,{}).get("status")=="ok":
                info[cmd]={k:v for k,v in rows[addr].items() if k in ("vin","calibration_ids","cvn","ecu_names","counters_raw")}
        state="fault_observed" if findings else "no_confirmed_codes_observed" if faults["confirmed"]["status"]=="ok" else "fault_status_unknown"
        ecus.append({"address":addr,"status":state,"faults":faults,"findings":checks,"readiness_status":r.get("status","not_requested"),
                     "mil":r.get("mil"),"readiness_counts":counts,"readiness_monitors":monitors,"vehicle_info":info,
                     "advertised_pid_count":len(known[addr]),"measurements":[v for v in values if v["ecu"]==addr]})
    return {"schema":"jodiag.obd_workbench.v1","protocol":result["protocol"],"ecus":ecus,"measurement_plan":plan,
            "coverage_warnings":result["coverage_warnings"],"deferred_advanced":advanced.get("deferred",[]),
            "whole_vehicle_verified":False,"repair_verified":False,"vehicle_requests_sent":0,
            "note":"Standardisierte abgasbezogene Antworten, keine vollständige Steuergeräteidentifikation. Fehlerursachen sind Hypothesen; Live- und Freeze-Frame-Werte sind getrennt."}

def load(path):
    from . import obd_extended
    p=Path(path);before=p.stat()
    if before.st_size>4*1024*1024:raise ValueError("Recording too large")
    raw=p.read_bytes()
    result=obd_extended.replay(p)
    if p.read_bytes()!=raw:raise ValueError("Recording changed during read")
    return {**overview(result,obd_extended.NUMERIC),"source_sha256":hashlib.sha256(raw).hexdigest(),"kind":"recorded"}

def compare(a,b,*,confirmed=False,conditions=""):
    if confirmed is not True or not isinstance(conditions,str) or not conditions.strip() or len(conditions)>2000:raise ValueError("Fahrzeug und vergleichbare Betriebsbedingungen bestätigen")
    if any(x.get("kind")!="recorded" or x.get("schema")!="jodiag.obd_workbench.v1" for x in (a,b)):raise ValueError("Recorded inventories required")
    if a["source_sha256"]==b["source_sha256"] or a["protocol"]!=b["protocol"]:raise ValueError("Distinct recordings with same protocol required")
    def vins(x):return {v["vin"] for e in x["ecus"] for v in e["vehicle_info"].values() if "vin" in v}
    va,vb=vins(a),vins(b)
    if len(va)>1 or len(vb)>1 or va and vb and va!=vb:raise ValueError("Conflicting reported VIN")
    aa={e["address"]:e for e in a["ecus"]};bb={e["address"]:e for e in b["ecus"]}
    ecus=[]
    for addr in sorted(aa.keys()|bb.keys()):
        if addr not in aa or addr not in bb:
            ecus.append({"address":addr,"status":"not_comparable","reason":"ECU missing in one recording"});continue
        x,y=aa[addr],bb[addr];faults={}
        for cat in ("confirmed","pending","permanent"):
            u,v=x["faults"][cat],y["faults"][cat]
            if u["status"]==v["status"]=="ok":
                l,r=set(u["codes"]),set(v["codes"])
                faults[cat]={"status":"compared","only_before":sorted(l-r),"only_after":sorted(r-l),"both":sorted(l&r)}
            else:faults[cat]={"status":"not_comparable","before":u["status"],"after":v["status"]}
        def key(m):return (m["command"],m["label"],m["unit"])
        left={key(m):m for m in x["measurements"] if m["scope"]=="live"};right={key(m):m for m in y["measurements"] if m["scope"]=="live"}
        ms=[]
        for k in sorted(left.keys()|right.keys()):
            u,v=left.get(k),right.get(k)
            ms.append({"command":k[0],"label":k[1],"unit":k[2],"before":u,"after":v,"mean_delta":v["mean"]-u["mean"] if u and v else None})
        ecus.append({"address":addr,"status":"compared","faults":faults,"measurements":ms,"readiness_before":x["readiness_counts"] if x["readiness_status"]=="ok" else None,"readiness_after":y["readiness_counts"] if y["readiness_status"]=="ok" else None})
    return {"schema":"jodiag.obd_workbench_comparison.v1","kind":"recorded","before_sha256":a["source_sha256"],"after_sha256":b["source_sha256"],
            "conditions":conditions.strip(),"reported_vin_matches":bool(va and va==vb),"ecus":ecus,"repair_verified":False,
            "note":"Manuell zugeordnete Reihenfolge und Betriebsbedingungen; keine automatische Reparaturbestätigung."}

def render(report):
    if report.get("schema")!="jodiag.obd_workbench.v1":raise ValueError("Workbench report required")
    esc=lambda v:escape(str(v),quote=True)
    def table(headers,rows):
        return "<table><thead><tr>"+"".join("<th>"+esc(h)+"</th>" for h in headers)+"</tr></thead><tbody>"+"".join("<tr>"+"".join("<td>"+esc(c)+"</td>" for c in row)+"</tr>" for row in rows)+"</tbody></table>"
    parts=['<!doctype html><html lang="de"><meta charset="utf-8"><title>JoDiag OBD2-Bericht</title><style>body{font:14px system-ui;max-width:950px;margin:2em auto}table{border-collapse:collapse;width:100%}td,th{border:1px solid #aaa;padding:6px;text-align:left}th{background:#eee}tr{break-inside:avoid}@page{size:A4;margin:16mm}</style><h1>JoDiag | OBD2-Diagnosebericht</h1>',
           "<p>"+esc(report["note"])+"</p><p>Protokoll: "+esc(report["protocol"])+" | Quelle SHA-256: "+esc(report.get("source_sha256","nicht vorhanden"))+"</p>"]
    for e in report["ecus"]:
        parts.append("<h2>Antwortadresse "+esc(e["address"])+"</h2>")
        parts.append(table(("Fehlerart","Status","Codes"),[(k,v["status"],", ".join(v["codes"]) if v["codes"] is not None else "unbekannt") for k,v in e["faults"].items()]))
        parts.append(table(("Code","Bedeutung","Prüfvorschläge"),[(f["code"],f["meaning"],"; ".join(f["checks"])) for f in e["findings"]]))
        parts.append("<p>Readiness: "+esc(e["readiness_status"])+" | "+esc(e["readiness_counts"])+"</p>")
        parts.append(table(("Messwert","Quelle","Einheit","Anzahl","Mittelwert"),[(m["label"],m["scope"],m["unit"],m["samples"],round(m["mean"],4)) for m in e["measurements"]]))
    parts.append("<h2>Empfohlene Live-PIDs</h2><p>"+esc(", ".join(report["measurement_plan"]["selected"]))+"</p><p>Keine vollständige Fahrzeugdiagnose oder Reparaturfreigabe. FIN und Rohdaten sind in diesem Druckbericht nicht enthalten.</p></html>")
    return "".join(parts)

def save_html(path,report):
    p=Path(path)
    if p.suffix.lower()!=".html":raise ValueError("HTML-Datei erforderlich")
    with p.open("x",encoding="utf-8") as f:f.write(render(report))
    return p
