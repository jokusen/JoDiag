"""Private, offline compatibility evidence for the enrolled Clio X65.
Historical payload decoding is an advisory experiment, never a read permission.
"""
from collections import defaultdict, Counter
import hashlib
import json
from pathlib import Path
import zipfile
from . import database,clio_scan,renault_vin,renault_ident_live,renault_kwp_id,icarsoft_scn,ddt_offline,ddt_terms,ddt_fault_response

MAX_REPORT=8*1024*1024

def sha(raw):return hashlib.sha256(raw).hexdigest()

def index_digest(source):
    with zipfile.ZipFile(source) as z:
        entries=[i for i in z.infolist() if i.filename.replace("\\","/").split("/")[-1].lower()=="eculist.xml"]
        if len(entries)!=1 or entries[0].file_size>database.MAX_INDEX:raise ValueError("Invalid index")
        return sha(z.read(entries[0]))

def historical(raw):
    _,rows=icarsoft_scn.records(raw)
    result=defaultdict(list)
    for q,a in zip(rows,rows[1:]):
        if q[3][6]!=0x51 or a[3][6]!=0x52:continue
        _,qt,x=icarsoft_scn.embedded(q,False);_,at,y=icarsoft_scn.embedded(a,True)
        if qt!=at or qt!="kwp_short_frame" or x["address"]!=y["address"]:continue
        req,reply=x["payload"],y["payload"]
        if req not in (b"\x17\xff\x00",) and not (len(req)==2 and req[0]==0x21 and req[1]!=0x81):continue
        result[x["address"]].append((q[1],a[1],req,reply,icarsoft_scn.outcome(req,reply)))
    return result

def identity_fields(payload):
    if len(payload)!=26 or not payload.startswith(b"\x61\x80"):raise ValueError("Invalid historical identity")
    return (str(payload[7]),payload[8:11].hex().upper(),payload[16:18].hex().upper(),payload[18:20].hex().upper())

def field_signature(request):
    # Include interpretation, not just response size; order of fields does not matter.
    fields=sorted(request["fields"],key=lambda f:f["name"])
    return sha(json.dumps({"minimum":request["minimum_bytes"],"fields":fields},sort_keys=True,ensure_ascii=True).encode())

def evaluate(catalog,transactions,*,identity_match):
    by=defaultdict(list)
    definitions={r["prefix"]:r for r in catalog["requests"]}
    for q,a,req,reply,status in transactions:
        if len(req)!=2 or req[0]!=0x21 or req[1] in (0x80,0x81):continue
        prefix=(bytes([0x61,req[1]])).hex().upper()
        row={"request_record":q,"response_record":a,"response_bytes":len(reply),"outcome":status}
        if status=="positive_response":
            if prefix not in definitions:row["layout_status"]="unsupported"
            else:
                try:
                    decoded=ddt_terms.review(ddt_offline.decode(catalog,reply.hex(" ").upper(),kind="recorded"))
                    row.update(layout_status="decoded_candidate",field_count=len(decoded["values"]),
                               unknown_enums=sum(x.get("status")=="unknown" for x in decoded["values"]))
                except ValueError:row["layout_status"]="decode_failed"
        else:row["layout_status"]="not_decoded"
        by[prefix].append(row)
    result=[]
    for prefix,rows in sorted(by.items()):
        counts=Counter(r["layout_status"] for r in rows)
        result.append({"prefix":prefix,"transactions":rows,"counts":dict(counts),
                       "layout_signature":field_signature(definitions[prefix]) if prefix in definitions else None,
                       "evidence_status":"historical_layout_candidate" if identity_match and counts["decoded_candidate"] else "unconfirmed",
                       "automatic_reads_authorized":False})
    return result

def review(scan_path,profile,sources):
    expected=renault_vin.validate_abs(profile)
    p=Path(scan_path)
    if p.stat().st_size>MAX_REPORT:raise ValueError("Scan report too large")
    raw=p.read_bytes();scan=json.loads(raw)
    if scan.get("schema")!="jodiag.clio_scan.v1" or scan.get("kind")!="recorded" or scan.get("status")!="vin_read" or scan.get("vin")!=expected or scan.get("reference_vin_matched") is not True:raise ValueError("Matching recorded scan required")
    entries=scan.get("scan_results",[])
    if [r.get("target") for r in entries]!=[x[0] for x in clio_scan.TARGETS]:raise ValueError("Unexpected scan scope")
    if not 1<=len(sources)<=4:raise ValueError("One to four local archives required")
    ref=Path(profile["reference"]["scn"])
    if ref.stat().st_size>icarsoft_scn.MAX_BYTES:raise ValueError("SCN too large")
    scn=ref.read_bytes()
    if sha(scn)!=profile["reference"]["scn_sha256"]:raise ValueError("Historical reference changed")
    tx=historical(scn)
    indexes=[(str(Path(s).resolve()),index_digest(s),database.load(s)) for s in sources]
    output=[]
    for row,(addr,group,_) in zip(entries,clio_scan.TARGETS):
        out={"address":addr,"group":group,"scan_status":row.get("status"),"candidates":[],"automatic_reads_authorized":False,"write_authorized":False}
        output.append(out)
        if row.get("status")!="identified" or row.get("session_closed") is not True:continue
        if addr=="01":
            ids=profile["identifiers"]
            ident={"status":"candidate_identifiers","address":addr,"diagnostic_version":ids[0],"supplier_hex":ids[1].encode("ascii").hex(),"software":ids[2],"version":ids[3]}
        else:ident=renault_kwp_id.decode(row["raw_identity"],addr)
        if ident["status"]!="candidate_identifiers":raise ValueError("Missing positive scan identity")
        live=(ident["diagnostic_version"],ident["supplier_hex"].upper(),ident["software"],ident["version"])
        old=[identity_fields(a) for _,_,q,a,st in tx.get(addr,[]) if q==b"\x21\x80" and st=="positive_response"]
        match=bool(old) and all(x==live for x in old)
        out.update(raw_identifiers=list(live),historical_identity_count=len(old),historical_identity_matches=match,
                   historical_selectors=dict(Counter(q.hex().upper()+":"+st for _,_,q,a,st in tx.get(addr,[]) if q!=b"\x21\x80")))
        seen={}
        for source,digest,index in indexes:
            base=clio_scan.compare_identity(source,index,row,ident)
            out.setdefault("database_status_by_source",[]).append({"source":Path(source).name,"index_sha256":digest,"status":base["database_status"]})
            candidates=sorted({h["file"] for h in base["near_candidates"] if h["project_match"] and h["file"]})[:8]
            for filename in candidates:
                member="ecus/"+filename
                try:
                    d=renault_ident_live.definition(source,member,"x65",addr)
                    c=ddt_offline.catalog(source,member)
                    if c["sha256"]!=d["sha256"]:raise ValueError("Definition changed")
                    key=(member,c["sha256"])
                    if key in seen:
                        seen[key]["sources"].append({"name":Path(source).name,"index_sha256":digest});continue
                    dtc=[]
                    for q,a,req,reply,status in tx.get(addr,[]):
                        if req!=b"\x17\xff\x00" or status!="positive_response":continue
                        try:
                            parsed=ddt_fault_response.decode(source,member,reply.hex(" ").upper(),kind="recorded")
                            dtc.append({"request_record":q,"response_record":a,"reported_count":parsed["reported_count"],"decoded_count":parsed["decoded_count"],"layout":parsed["status_layout"]})
                        except ValueError:dtc.append({"request_record":q,"response_record":a,"layout":"unsupported"})
                    candidate={"member":member,"definition_sha256":c["sha256"],"sources":[{"name":Path(source).name,"index_sha256":digest}],
                               "index_identity_exact":filename in base["exact_files"] and base["database_status"]=="exact_local_definition",
                               "supported_read_count":len(c["requests"]),"historical_reads":evaluate(c,tx.get(addr,[]),identity_match=match),"historical_dtc":dtc,
                               "automatic_reads_authorized":False,"write_authorized":False}
                    out["candidates"].append(candidate);seen[key]=candidate
                except (ValueError,OSError,KeyError) as exc:out.setdefault("excluded",[]).append({"member":member,"source":Path(source).name,"reason":str(exc)})
        # Agreement means definitions agree on a layout, not that the layout is correct.
        signatures=defaultdict(set)
        for c in out["candidates"]:
            for r in c["historical_reads"]:
                if r["layout_signature"]:signatures[r["prefix"]].add(r["layout_signature"])
        out["layout_comparison"]={k:{"distinct_layouts":len(v),"agreement":len(v)==1} for k,v in sorted(signatures.items())}
    return {"schema":"jodiag.compatibility_review.v1","kind":"offline_recorded_evidence","project":"x65","scan_sha256":sha(raw),"historical_scn_sha256":sha(scn),
            "sources":[{"name":Path(s).name,"index_sha256":h} for s,h,_ in indexes],"distinct_index_count":len({h for _,h,_ in indexes}),
            "results":output,"vehicle_requests_sent":0,"automatic_reads_authorized":False,"write_authorized":False,
            "note":"Historical byte-level and layout evidence only; no measured-value validation, independent database origin or complete compatibility claim."}
