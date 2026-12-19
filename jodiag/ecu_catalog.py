"""Source-separated diagnostic metadata and offline address comparison.

No imported command is executable. A model/year choice is not ECU revision
verification. Files from third parties remain external to JoDiag.
"""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from . import project_inventory

MAX_BYTES=16*1024*1024
MAX_ROWS=20000
SCHEMA="jodiag.ecu_catalog.v1"

def _text(x,limit=256):
    if not isinstance(x,str) or not x.strip() or len(x)>limit or any(ord(c)<32 for c in x):
        raise ValueError("Invalid source or scope text")
    return x.strip()

def source(path,*,kind,scope,origin,revision,license_note):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("Source too large")
    raw=p.read_bytes()
    if len(raw)>MAX_BYTES:raise ValueError("Source too large")
    return raw,{"kind":kind,"scope":_text(scope),"origin":_text(origin,1024),
                "revision":_text(revision),"license_note":_text(license_note,1024),
                "sha256":hashlib.sha256(raw).hexdigest(),"filename":p.name,
                "license_independently_verified":False}

def address(s):
    if not isinstance(s,str) or not re.fullmatch(r"[0-9A-Fa-f]{1,8}",s):raise ValueError("Invalid CAN address")
    n=int(s,16)
    if not 1<=n<=0x1fffffff:raise ValueError("Invalid CAN address")
    # Keep wire width separate: never infer a 29-bit format from an ID <= 7FF.
    return f"{n:X}"

def _result(meta,rows,skipped):
    return {"schema":SCHEMA,"source":meta,"entries":rows,"skipped":dict(skipped),
            "vehicle_identity_verified":False,"vehicle_requests_sent":0,
            "note":"Source metadata only, not verified compatibility, signal decoding or authority to transmit."}

def canze(path,*,scope,origin,revision,license_note):
    raw,meta=source(path,kind="canze_ecu",scope=scope,origin=origin,revision=revision,license_note=license_note)
    rows=[];skipped=Counter()
    for i,line in enumerate(raw.decode("utf-8-sig").splitlines(),1):
        if not line.strip() or line.lstrip().startswith("#"):continue
        row=next(csv.reader(io.StringIO(line)))
        if len(row)!=10:
            skipped["unsupported_layout"]+=1;continue
        name,renault_id,networks,rx,tx,mnemonic,aliases,*_=map(str.strip,row)
        if tx=="0" or rx=="0" or tx.lower() in ("800","801") or rx.lower() in ("800","801"):
            skipped["placeholder_or_virtual"]+=1;continue
        try:
            a,b=address(tx),address(rx)
            if a==b:raise ValueError("Equal addresses")
            _text(name);_text(mnemonic)
        except ValueError:
            skipped["invalid_address_or_name"]+=1;continue
        rows.append({"transport":"can","request":a,"response":b,"name":name,
                     "mnemonic":mnemonic,"manufacturer_id_raw":renault_id,
                     "network_labels_raw":networks,"aliases_raw":aliases,"source_line":i})
        if len(rows)>MAX_ROWS:raise ValueError("Too many entries")
    return _result(meta,rows,skipped)

def obdb(path,*,scope,origin,revision,license_note):
    raw,meta=source(path,kind="obdb_signalset_v3",scope=scope,origin=origin,revision=revision,license_note=license_note)
    data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get("commands"),list) or len(data["commands"])>MAX_ROWS:
        raise ValueError("Expected bounded OBDb v3 commands")
    rows=[];skipped=Counter();unresolved=[]
    for i,c in enumerate(data["commands"],1):
        if not isinstance(c,dict):skipped["invalid_command"]+=1;continue
        cmd=c.get("cmd")
        if not isinstance(cmd,dict) or len(cmd)!=1:skipped["unsupported_command"]+=1;continue
        service,pid=next(iter(cmd.items()))
        widths={"01":2,"21":2,"22":4}
        if service not in widths or not isinstance(pid,str) or not re.fullmatch("[0-9a-fA-F]{"+str(widths[service])+"}",pid):
            skipped["non_read_or_unsupported_selector"]+=1;continue
        # OBDb also has special address encodings, e.g. DADB/DB.
        # Only explicit ordinary 11-bit pairs are imported here.
        try:
            a,b=address(c.get("hdr")),address(c.get("rax"))
            if not (0x700<=int(a,16)<=0x7ff and 0x700<=int(b,16)<=0x7ff) or a==b:raise ValueError
        except ValueError:
            skipped["unresolved_or_special_address"]+=1
            hdr,rax=c.get("hdr"),c.get("rax")
            if isinstance(hdr,str) and re.fullmatch(r"[0-9A-Fa-f]{3,8}",hdr) and (rax is None or isinstance(rax,str) and re.fullmatch(r"[0-9A-Fa-f]{1,8}",rax)):
                unresolved.append({"source_command_index":i,"header_raw":hdr,"reply_raw":rax,
                    "selector_metadata":service+pid.upper(),
                    "address_context_raw":{k:c[k] for k in ("pri","tst","proto","eax") if k in c},
                    "reason":"missing_reply" if rax is None else "special_or_unresolved_header",
                    "resolved":False})
            continue
        sig=c.get("signals")
        if not isinstance(sig,list) or len(sig)>4096:
            skipped["invalid_signal_list"]+=1;continue
        ids=[]
        for s in sig:
            if not isinstance(s,dict) or not isinstance(s.get("id"),str) or not s["id"] or len(s["id"])>256:
                skipped["invalid_signal_metadata"]+=1;continue
            ids.append(s["id"])
        rows.append({"transport":"can","request":a,"response":b,"read_selector_metadata":service+pid.upper(),
                     "signal_ids":ids,"signal_count":len(ids),"source_command_index":i,
                     "scaling_verified":False})
    return {**_result(meta,rows,skipped),"unresolved_address_metadata":unresolved}

def ddt(paths,project,*,scope,origin,revision,license_note):
    scope=_text(scope);origin=_text(origin,1024);revision=_text(revision);license_note=_text(license_note,1024)
    inventory=project_inventory.build(paths,project)
    rows=[]
    for group in inventory["groups"]:
        # DDT index address is a logical address, not a CAN arbitration ID.
        # Treat as KWP only when explicitly declared by the index.
        if not any("kwp" in p.casefold() or "iso14230" in p.casefold() for p in group["protocols"]):continue
        a=group["address"]
        if a in ("00","F1","FF"):continue
        rows.append({"transport":"kwp","request":a,"response":a,"name":group["group"],
                     "candidate_count":group["candidate_count"],"protocols":group["protocols"]})
    return {"schema":SCHEMA,"source":{"kind":"local_ddt_index","scope":scope,"origin":origin,"revision":revision,
            "license_note":license_note,"index_sources":inventory["sources"],"license_independently_verified":False},
            "entries":rows,"skipped":{},"vehicle_identity_verified":False,"vehicle_requests_sent":0,
            "note":"Local index only. Logical KWP addresses, not installed ECUs or confirmed revisions."}

def observed_scn(report):
    if not isinstance(report,dict) or report.get("schema")!="jodiag.icarsoft_scn.v1" or not report.get("record_sequence_complete") or not report.get("record_boundary_complete"):
        raise ValueError("Expected complete parsed SCN container")
    pairs=report.get("address_pairs")
    if not isinstance(pairs,list) or len(pairs)>MAX_ROWS:raise ValueError("Invalid address pairs")
    out=[]
    for r in pairs:
        t={"kwp_short_frame":"kwp","can_record_candidate":"can"}.get(r["transport_candidate"])
        if t is None:continue
        out.append({"transport":t,"request":r["request"],"response":r["response"],"count":r["count"]})
    return out

def compare(catalogs,observed,*,scope,observation_kind):
    _text(scope)
    if observation_kind not in ("external_scn_report","conversation_transcription","simulation"):
        raise ValueError("Explicit observation provenance required")
    if not isinstance(catalogs,(list,tuple)) or not 1<=len(catalogs)<=8 or len(observed)>MAX_ROWS:
        raise ValueError("Bounded catalog and observation selection required")
    groups={};source_list=[];seen=set()
    for c in catalogs:
        if c.get("schema")!=SCHEMA or c["source"]["scope"]!=scope:raise ValueError("Catalog scope mismatch")
        src=c["source"];identity=(src["kind"],src.get("sha256") or json.dumps(src.get("index_sources"),sort_keys=True))
        if identity in seen:continue
        seen.add(identity);idx=len(source_list);source_list.append(src)
        for e in c["entries"]:
            key=(e["transport"],e["request"],e["response"])
            groups.setdefault(key,[]).append((idx,e))
    rows=[];seen_pairs=set()
    for o in observed:
        t=o["transport"]
        if t=="can":q,a=address(o["request"]),address(o["response"])
        elif t=="kwp" and all(isinstance(o[k],str) and re.fullmatch(r"[0-9A-Fa-f]{2}",o[k]) for k in ("request","response")):
            q,a=o["request"].upper(),o["response"].upper()
        else:raise ValueError("Unknown observation address form")
        key=(t,q,a)
        if key in seen_pairs:raise ValueError("Duplicate observation")
        seen_pairs.add(key)
        count=o["count"]
        if type(count) is not int or count<1:raise ValueError("Invalid observation count")
        exact=groups.get(key,[])
        names=sorted({e["name"] for _,e in exact if e.get("name")})
        status="conflicting_names" if len(names)>1 else "named_candidate" if names else "metadata_candidate" if exact else "unmapped"
        rows.append({"transport":t,"request":q,"response":a,"observed_count":count,"status":status,
                     "names":names,"source_indexes":sorted({i for i,_ in exact}),
                     "matching_metadata_entries":len(exact),"ecu_revision_verified":False,
                     "next_step":"review_source_and_identity" if exact else "find_independent_address_reference"})
    return {"schema":"jodiag.ecu_comparison.v1","scope":scope,"observation_kind":observation_kind,
            "sources":source_list,"rows":rows,"counts":dict(Counter(r["status"] for r in rows)),
            "unobserved_catalog_pairs":len(set(groups)-seen_pairs),
            "vehicle_requests_sent":0,"live_scan_authorized":False,
            "note":"Exact address-pair comparison only; names are candidates. Unobserved does not mean absent. No live scan or executable command list."}

def references():
    return json.loads((Path(__file__).parent/"assets"/"reference_sources.json").read_text(encoding="utf-8"))

def load_reference(path,reference_id):
    refs=[r for r in references() if r["id"]==reference_id]
    if len(refs)!=1:raise ValueError("Select known reference")
    ref=refs[0]
    importer={"canze_ecu":canze,"obdb_signalset_v3":obdb}[ref["kind"]]
    result=importer(path,**{k:ref[k] for k in ("scope","origin","revision","license_note")})
    if result["source"]["sha256"]!=ref["sha256"]:raise ValueError("Source differs from pinned revision")
    result["source"]["reference_id"]=reference_id
    return result
