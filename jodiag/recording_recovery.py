"""Read-only prefix inspection of interrupted segmented KWP endurance sessions.

Never completes a recording, resumes ECU traffic or uploads recovered data.
Only the final incomplete line of each append-only stream may be omitted
in a private temporary copy. All original bytes remain untouched.
"""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import kwp_long_logger as logger


def review(path):
    p=Path(path)
    if p.is_symlink() or not p.is_dir() or (p/"result.json").exists() or (p/"result.json").is_symlink():
        raise ValueError("Select interrupted session without final result")
    if (p/"measurements.jsonl").exists() or (p/"measurements.jsonl").is_symlink():
        raise ValueError("Mixed measurement formats")

    def snapshot(f,maximum):
        if f.is_symlink() or not f.is_file() or f.stat().st_size>maximum:
            raise ValueError("Invalid source file")
        raw=f.read_bytes()
        if len(raw)>maximum:
            raise ValueError("Source size limit")
        return raw

    head=snapshot(p/"session.json",64*1024)
    scope=json.loads(head)
    if (scope.get("schema")!=logger.SCHEMA or scope.get("test_scope")!=logger.ENDURANCE_SCOPE
            or scope.get("storage")!=logger.SEGMENT_FORMAT
            or scope.get("segment_rows")!=logger.REHEARSAL_SEGMENT_ROWS
            or scope.get("kind") not in ("recorded","simulation")):
        raise ValueError("Select interrupted segmented endurance recording")
    files=sorted(p.glob("measurements-*.jsonl"))
    if len(files)>logger.REHEARSAL_REQUESTS//logger.REHEARSAL_SEGMENT_ROWS:
        raise ValueError("Too many segments")
    sources={"session.json":head}
    omitted={}
    with TemporaryDirectory(prefix="jodiag-prefix-") as directory:
        dest=Path(directory)
        (dest/"session.json").write_bytes(head)
        for i,f in enumerate(files):
            if f.name!=f"measurements-{i+1:04d}.jsonl":
                raise ValueError("Missing or unexpected segment")
            raw=snapshot(f,2*1024*1024)
            sources[f.name]=raw
            whole=raw[:raw.rfind(b"\n")+1]
            if whole!=raw:
                if i!=len(files)-1:raise ValueError("Partial non-final segment")
                omitted[f.name]=len(raw)-len(whole)
            if not whole:
                if i!=len(files)-1:raise ValueError("Empty non-final segment")
                # Crash after creation before a complete row.
                continue
            (dest/f.name).write_bytes(whole)
        event=p/"events.jsonl"
        raw=snapshot(event,4*1024*1024)
        sources[event.name]=raw
        whole=raw[:raw.rfind(b"\n")+1]
        if whole!=raw:omitted[event.name]=len(raw)-len(whole)
        (dest/event.name).write_bytes(whole)
        report,series=logger.analyze(dest)
        rows,_=logger.read_measurements(dest)
        # Bound and check all timestamps across file boundaries.
        previous=None
        import math
        for row in rows:
            start,end=row.get("elapsed_s"),row.get("response_elapsed_s")
            if (any(type(t) not in (int,float) or not math.isfinite(t) for t in (start,end))
                    or not 0<=start<=end or previous is not None and start-previous<logger.PREP_PAUSE-1e-8):
                raise ValueError("Invalid recorded prefix timing")
            previous=end
        # Reject a changing snapshot; this is not a live-tail reader.
        if (p/"result.json").exists() or (p/"result.json").is_symlink() or sorted(p.glob("measurements-*.jsonl"))!=files:
            raise ValueError("Recording changed during inspection")
        for name,data in sources.items():
            if snapshot(p/name,len(data))!=data:
                raise ValueError("Recording changed during inspection")
    report["recovery"]={
        "status":"incomplete_prefix_only",
        "manifest_verified":False,
        "close_confirmed":None,
        "source_sha256":{n:hashlib.sha256(raw).hexdigest() for n,raw in sources.items()},
        "omitted_tail_bytes":omitted,
        "last_response_elapsed_s":previous,
        "originals_modified":False,
        "automatic_transfer_allowed":False,
    }
    return report,series


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    args=parser.parse_args()
    report,_=review(args.path)
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":main()
