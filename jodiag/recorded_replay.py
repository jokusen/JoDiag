"""Re-review previously recorded read responses without sending any request."""
from collections import Counter
import hashlib
from pathlib import Path
from . import diagnostic_core as core,icarsoft_scn

def review(raw,*,reference_catalog=None):
    source,rows=icarsoft_scn.records(raw)
    report=icarsoft_scn.inspect(raw)
    result=[]
    reference_pairs=set()
    if reference_catalog is not None:
        source_meta=reference_catalog.get("source",{})
        if source_meta.get("reference_id")!="canze_zoe_phase1" or source_meta.get("scope")!="renault_zoe_phase1":
            raise ValueError("Explicit pinned Zoe reference required")
        reference_pairs={(e["request"],e["response"]) for e in reference_catalog["entries"] if e["transport"]=="can"}
    for tx in report["transactions"]:
        q=rows[tx["request_record"]-1]
        _,qt,x=icarsoft_scn.embedded(q,False)
        if not x:continue
        request=x["payload"]
        try:core.selector(request)
        except ValueError:continue # no replay of programming/session/write selectors
        r={"request_record":q[1],"response_record":tx["response_record"],
           "selector":request.hex().upper(),"transport":qt,
           "request_id":x["address"],"response_id":tx.get("response_address"),
           "historical_status":tx["status"],"status":"unreviewed"}
        if tx["response_record"] is None or tx["status"] not in ("positive_response","negative_response"):
            r["status"]=tx["status"]
        else:
            a=rows[tx["response_record"]-1]
            _,at,y=icarsoft_scn.embedded(a,True)
            try:
                if not y or qt!=at:raise core.ResponseError("source_unconfirmed")
                if qt=="kwp_short_frame":
                    _,wire=icarsoft_scn.envelope(a[3])
                    decoded=core.review("kwp",x["address"],x["address"],request,wire.hex(" "))
                elif qt=="can_record_candidate":
                    decoded=core.tester_payload(x["address"],y["address"],request,y["payload"],
                        configured_pair_matches=tx.get("matches_previous_id_configuration"))
                else:raise core.ResponseError("unsupported_transport")
                r["status"]=decoded["status"]
                r["payload_bytes"]=len(y["payload"])
                if decoded["nrc"] is not None:r["nrc"]=decoded["nrc"]
            except core.ResponseError as exc:r["status"]=exc.status
            except ValueError:r["status"]="invalid_response"
        if r["status"]=="source_unconfirmed" and qt=="can_record_candidate":
            r["reference_pair_candidate"]=(r["request_id"],r["response_id"]) in reference_pairs
            r["reference_scope_confirmed"]=False
        result.append(r)
    return {"schema":"jodiag.recorded_replay.v1","kind":"offline_recorded_evidence",
            "source_sha256":hashlib.sha256(raw).hexdigest(),"source":source,
            "record_count":len(rows),"read_transactions":len(result),
            "counts":dict(Counter(r["status"] for r in result)),
            "reference_pair_candidates":sum(r.get("reference_pair_candidate") is True for r in result),
            "transactions":result,"hardware_access":False,"vehicle_requests_sent":0,
            "raw_bus_capture_verified":False,"live_scan_authorized":False,
            "note":"Historical adjacent records; CAN payloads are tester-assembled candidates. No ECU semantics, vehicle identity or live compatibility inferred."}

def load(path,*,reference_catalog=None):
    p=Path(path)
    if p.stat().st_size>icarsoft_scn.MAX_BYTES:raise ValueError("SCN recording too large")
    return review(p.read_bytes(),reference_catalog=reference_catalog)
