"""One offline review of explicitly selected private iCarsoft CSV exports.

Reuse the existing importer, adaptive replay, event review, pattern grouping
and empirical baseline. No transfers, live requests or automatic enrollment.
"""
import argparse
import json
from pathlib import Path
from . import icarsoft_import as i, adaptive_study as a, event_review as er
from . import event_patterns as ep, vehicle_baseline as b, fleet


def review(vehicle, paths, *, epoch, confirmed=False):
    if confirmed is not True:
        raise ValueError("Confirm same vehicle and reference epoch")
    fleet.validate({"schema":"jodiag.fleet.v1","vehicles":[vehicle]})
    if not 1<=len(paths)<=ep.MAX_SOURCES:
        raise ValueError("Select 1–16 CSV sources")
    reports=[]; traces=[]; sources=[]; seen=set(); duplicates=0
    for path in map(Path,paths):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Select original CSV file")
        raw=i.csv_record(path)
        digest=raw["source_sha256"]
        if digest in seen:
            duplicates+=1
            continue
        seen.add(digest)
        speed=[c["id"] for c in raw["frames"][0]["channels"]
               if (c["label"],c["unit"])==a.INPUTS[a.SPEED]]
        summary=i.reference_summary(raw,speed_id=speed[0] if len(speed)==1 else None)
        item={"source_sha256":digest,"summary":summary,"analysis_status":"mapping_unconfirmed"}
        reports.append(item)
        try:
            trace=a.csv_trace(path)
            src=b.source(path,"icarsoft_csv")
            if trace.sha!=digest or src["source_sha256"]!=digest:
                raise ValueError("Source changed during review")
        except ValueError as exc:
            item["mapping_error"]=str(exc)
            continue
        runs=[]
        for scenario in a.study.SCENARIOS:
            q=a.replay(trace,scenario,events=True)
            runs.append({"scenario":scenario,"channels":q["channels"],
                         "requests":q["requests"],"review":er.review(q)})
        item["analysis_status"]="offline_review_complete"
        item["replay"]=runs
        traces.append(trace)
        sources.append(src)
    return {"schema":"jodiag.reference_handoff.v1","vehicle_id":vehicle["id"],
            "epoch":epoch,"selected_sources":len(paths),"unique_files":len(seen),
            "duplicate_files_skipped":duplicates,"reports":reports,
            "pattern_reviews":[ep.study(traces,s) for s in a.study.SCENARIOS] if traces else [],
            "baseline_draft":b.build(vehicle,sources,epoch=epoch,confirmed=True) if sources else None,
            "vehicle_identity_verified":False,"healthy_reference_verified":False,
            "automatic_enrollment":False,"vehicle_requests_sent":0,"road_qualified":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vehicle",required=True)
    parser.add_argument("--epoch",required=True)
    parser.add_argument("--csv",type=Path,action="append",required=True)
    parser.add_argument("--confirm-association",action="store_true")
    args=parser.parse_args()
    if not args.confirm_association:parser.error("Confirm same vehicle and epoch")
    v=next((v for v in fleet.load_fleet() if v["id"]==args.vehicle),None)
    if v is None:parser.error("Unknown private fleet vehicle")
    print(json.dumps(review(v,args.csv,epoch=args.epoch,confirmed=True),
                     ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":main()
