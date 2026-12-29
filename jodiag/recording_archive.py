"""Private, offline archive and review of completed JoDiag KWP recordings.
Reuses evidence_bundle, replay and existing lambda/quality checks.
No vehicle I/O, network service, automatic deletion or component diagnosis.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tempfile
import zipfile

from . import evidence_bundle as evidence, kwp_long_logger as logger
from . import kwp_profile_check as batch, kwp_live, telemetry, knowledge
from . import lambda_review, quality, drive_logger

SCHEMA="jodiag.recording_archive.v1"
NAMES=("session.json","measurements.jsonl","events.jsonl","result.json")
BATCH_NAMES=("profile-check.json","progress.jsonl","result.json")
STAMP=re.compile(r"fahrt-\d{8}-\d{6}-\d{6}Z")
LEGACY=re.compile(r"clio-(?:stand|warmlauf)-\d{8}-\d{6}-\d{6}Z\.jsonl")


def _measurement_name(name):
    return name in NAMES or bool(re.fullmatch(r"measurements-\d{4}\.jsonl",name))

def _safe_relative(name):
    if not isinstance(name,str):return False
    parts=name.split("/")
    if len(parts)==1:return bool(LEGACY.fullmatch(name))
    if not STAMP.fullmatch(parts[0]):return False
    if len(parts)==2:return parts[1] in BATCH_NAMES or _measurement_name(parts[1])
    return (len(parts)==3 and parts[1] in {v["directory"] for v in batch._plan()}
            and _measurement_name(parts[2]))


def _members(p):
    if p.is_symlink():raise ValueError("Symlink not allowed")
    if p.is_file() and LEGACY.fullmatch(p.name):
        kwp_live.replay(p)
        return [p]
    if not p.is_dir() or not STAMP.fullmatch(p.name):
        raise ValueError("Select completed recording")
    if (p/"profile-check.json").is_file():
        r=batch.analyze(p)
        if r["kind"]!="recorded" or r["status"]!="complete":
            raise ValueError("Select completed recorded batch")
        return [p/n for n in BATCH_NAMES]+[p/v["directory"]/n for v in batch._plan() for n in NAMES]
    r,_=logger.analyze(p)
    if r["kind"]!="recorded" or r["result"] is None:
        raise ValueError("Select completed recorded session")
    _,measurements=logger.read_measurements(p)
    return [p/n for n in ("session.json","events.jsonl","result.json")]+measurements


def pack(output, paths, *, confirmed=False):
    if confirmed is not True:raise ValueError("Confirm private recording selection")
    paths=[Path(p) for p in paths]
    if not paths or len({p.name for p in paths})!=len(paths):
        raise ValueError("Select unique recordings")
    entries=[]
    with tempfile.TemporaryDirectory(prefix="jodiag-archive-") as tmp:
        stage=Path(tmp)
        for p in paths:
            for f in _members(p):
                if f.is_symlink() or f.parent.is_symlink() or not f.is_file() or f.stat().st_size>evidence.MAX_FILE:
                    raise ValueError("Invalid source file")
                rel=p.name if p.is_file() else p.name+"/"+f.relative_to(p).as_posix()
                if not _safe_relative(rel):raise ValueError("Invalid source path")
                name=f"{len(entries):04d}{f.suffix}"
                data=f.read_bytes()
                if len(data)>evidence.MAX_FILE:raise ValueError("File too large")
                (stage/name).write_bytes(data)
                entries.append({"file":name,"relative":rel})
        drive_logger._json_file(stage/"recording-map.json",{"schema":SCHEMA,"entries":entries})
        result=evidence.create(output,[stage/"recording-map.json",*[stage/e["file"] for e in entries]],confirmed=True)
    return result


def import_archive(archive,root):
    archive=Path(archive)
    root=Path(root)
    if not root.is_dir() or root.is_symlink():raise ValueError("Select private import root")
    if archive.stat().st_size>evidence.MAX_TOTAL+1024*1024:raise ValueError("Archive too large")
    raw=archive.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    dest=root/sha
    with tempfile.TemporaryDirectory(prefix=".import-",dir=root) as tmp:
        stage=Path(tmp)/"recordings";stage.mkdir()
        # Verify the exact same bytes as the archive identity.
        local=Path(tmp)/"input.zip";local.write_bytes(raw)
        with zipfile.ZipFile(local) as z:
            _,entries=evidence._verify_open(z)
            names={e["name"] for e in entries}
            if "recording-map.json" not in names:raise ValueError("Missing recording map")
            mapping=json.loads(z.read("evidence/recording-map.json"))
            if mapping.get("schema")!=SCHEMA or not isinstance(mapping.get("entries"),list):
                raise ValueError("Unknown recording map")
            paths=set();files=set()
            for item in mapping["entries"]:
                if not isinstance(item,dict) or set(item)!={"file","relative"}:raise ValueError("Invalid map entry")
                name,rel=item["file"],item["relative"]
                if not re.fullmatch(r"\d{4}\.(?:json|jsonl)",name) or not _safe_relative(rel) or name in files or rel in paths or name not in names:
                    raise ValueError("Invalid mapped file")
                files.add(name);paths.add(rel)
                f=stage/rel;f.parent.mkdir(parents=True,exist_ok=True)
                with f.open("xb") as out:out.write(z.read("evidence/"+name))
            if files|{"recording-map.json"}!=names:raise ValueError("Unexpected file")
        expected=set()
        for p in stage.iterdir():
            for f in _members(p):expected.add(f.relative_to(stage).as_posix())
        if paths!=expected:raise ValueError("Incomplete recording archive")
        if dest.exists():
            if dest.is_symlink() or not dest.is_dir():raise ValueError("Invalid archive destination")
            actual={f.relative_to(dest).as_posix() for f in dest.rglob("*") if f.is_file()}
            if actual!=paths:raise ValueError("Existing import differs")
            for rel in paths:
                if (dest/rel).is_symlink() or (dest/rel).read_bytes()!=(stage/rel).read_bytes():
                    raise ValueError("Existing import differs")
            return dest,{"sha256":sha,"files":len(paths),"already_present":True}
        stage.rename(dest)
    return dest,{"sha256":sha,"files":len(paths),"already_present":False}


def review_session(path):
    p=Path(path)
    if p.is_file():
        rows=kwp_live.replay(p)
        report={"kind":"recorded","profile":"legacy","requests":len(rows),"result":None}
        series=telemetry.obd_series(rows)
    else:
        report,series=logger.analyze(p)
        rows,_=logger.read_measurements(p)
    ecus=sorted({r["ecu"] for x in rows for r in x["records"] if r.get("ecu")})
    observations=[]
    for s in series:
        values=[v for _,v in s.points if v is not None]
        if not values:continue
        if s.label.endswith("Kurzzeit-Gemischkorrektur Bank 1"):
            # Review threshold chosen for triage, NOT manufacturer limit.
            obs=quality.inspect(s,lower=-20,upper=20)["observations"]
            hits=[v for v in obs if v["kind"]=="outside_configured_range"]
            if hits:observations.append({"channel":s.label,"kind":"trim_review","samples":len(hits),"min":min(values),"max":max(values),"threshold_pct":20})
        if s.label.endswith("O2-Sensorsignal 2") and len(values)>=5 and max(values)-min(values)<=.03:
            observations.append({"channel":s.label,"kind":"small_observed_span","samples":len(values),"span_v":round(max(values)-min(values),6),"review_threshold_v":.03})
    context=[]
    for ecu in ecus:
        item={"ecu":ecu,"operating_context":knowledge.context(rows,ecu)}
        try:item["lambda"]=lambda_review.review(rows,ecu)
        except ValueError:pass
        context.append(item)
    return {"source":p.name,"kind":report["kind"],"profile":report["profile"],
            "requests":len(rows),"response_statuses":dict(Counter(r.get("status") for x in rows for r in x["records"])),
            "close_confirmed":(report.get("result") or {}).get("close_confirmed"),
            "observations":observations,"context":context,"assessment":"review_only",
            "road_qualified":False,
            **({"test_scope":report["test_scope"],"movement_observed":(report.get("result") or {}).get("movement_observed")} if "test_scope" in report else {}),
            "note":"Heuristic review flags, not fault criteria. Sensor roles, operating temperature and load must be verified; sparse samples cannot measure switching speed."}


def review_directory(path):
    path=Path(path)
    reports=[]
    for p in sorted(path.iterdir()):
        if p.is_file() and LEGACY.fullmatch(p.name):reports.append(review_session(p))
        elif p.is_dir() and STAMP.fullmatch(p.name):
            if (p/"profile-check.json").is_file():
                batch.analyze(p)
                for step in batch._plan():
                    r=review_session(p/step["directory"])
                    r["source"]=p.name+"/"+step["directory"]
                    reports.append(r)
            else:reports.append(review_session(p))
    return {"schema":SCHEMA,"sessions":reports,"count":len(reports),
            "requests":sum(r["requests"] for r in reports),"road_qualified":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    a=sub.add_parser("pack");a.add_argument("output",type=Path);a.add_argument("paths",type=Path,nargs="+");a.add_argument("--confirm-private",action="store_true")
    a=sub.add_parser("import");a.add_argument("archive",type=Path);a.add_argument("root",type=Path)
    a=sub.add_parser("review");a.add_argument("root",type=Path);a.add_argument("--out",type=Path)
    args=parser.parse_args()
    if args.action=="pack":r=pack(args.output,args.paths,confirmed=args.confirm_private)
    elif args.action=="import":
        p,r=import_archive(args.archive,args.root);r["path"]=str(p)
    else:
        r=review_directory(args.root)
        if args.out:drive_logger._json_file(args.out,r)
    print(json.dumps(r,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
