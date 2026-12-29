"""Restricted LAN-only SSH recording exchange. No vehicle access or remote shell.
The host/key and fixed paths are local configuration, never archive-controlled.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from . import recording_archive as archive, evidence_bundle as evidence, drive_logger

COMMAND="jodiag-import-v1"
SCHEMA="jodiag.sync_receipt.v1"
MAX_WIRE=8*1024*1024
MAX_PER_TICK=8
ROOT=Path(__file__).resolve().parents[1]/"private"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(p):
    return json.loads(p.read_text(encoding="utf-8"))


def receive(stream, root=ROOT):
    """Only invoked by the forced command; bounded input, no arbitrary path."""
    import fcntl
    root=Path(root)
    imports=root/"recording-imports"
    reports=root/"recording-reviews"
    for p in (root,imports,reports):
        if not p.is_dir() or p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_mode&0o077:
            raise ValueError("Private server directories required")
    with (reports/".receive.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if shutil.disk_usage(root).free<2*1024**3:
            raise ValueError("Server disk reserve")
        raw=stream.read(MAX_WIRE+1)
        if not raw or len(raw)>MAX_WIRE:
            raise ValueError("Archive size")
        digest=sha(raw)
        with tempfile.TemporaryDirectory(prefix=".receive-",dir=root) as tmp:
            p=Path(tmp)/"input.zip"
            p.write_bytes(raw)
            dest,receipt=archive.import_archive(p,imports)
            report=archive.review_directory(dest)
            if report["count"]<1 or receipt["sha256"]!=digest:
                raise ValueError("Empty or inconsistent archive")
        out=reports/(digest+".json")
        if out.exists():
            if out.is_symlink() or read_json(out)!=report:
                raise ValueError("Existing report differs")
        else:
            drive_logger._json_file(out,report)
        return {"schema":SCHEMA,"sha256":digest,"files":receipt["files"],
                "sessions":report["count"],"requests":report["requests"],
                "already_present":receipt["already_present"],"road_qualified":False}


def _verify_receipt(r,digest):
    if (not isinstance(r,dict) or r.get("schema")!=SCHEMA or r.get("sha256")!=digest
            or type(r.get("files")) is not int or r["files"]<1
            or type(r.get("sessions")) is not int or r["sessions"]<1
            or type(r.get("requests")) is not int or r["requests"]<0
            or r.get("road_qualified") is not False):
        raise ValueError("Unconfirmed server receipt")
    return r


def send(path,config):
    raw=Path(path).read_bytes()
    if not raw or len(raw)>MAX_WIRE:raise ValueError("Archive size")
    # OpenSSH uses the already independently verified local known_hosts file.
    args=[config["ssh"],"-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
          "-o","HostKeyAlgorithms=ssh-ed25519","-o","IdentitiesOnly=yes",
          "-o","ConnectTimeout=5","-o","ServerAliveInterval=10","-o","ServerAliveCountMax=1",
          "-i",config["key"],config["destination"],COMMAND]
    run=subprocess.run(args,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
    if run.returncode or len(run.stdout)>8192:raise OSError("SSH transfer not confirmed")
    return _verify_receipt(json.loads(run.stdout),sha(raw))


def source_key(path):
    p=Path(path)
    entries=[]
    for f in archive._members(p):
        if f.is_symlink() or f.parent.is_symlink() or f.stat().st_size>evidence.MAX_FILE:
            raise ValueError("Invalid source")
        rel=p.name if p.is_file() else p.name+"/"+f.relative_to(p).as_posix()
        entries.append((rel,sha(f.read_bytes())))
    return sha(json.dumps(sorted(entries),separators=(",",":")).encode())


def seed(path,root,config):
    """Reuse the already manually imported archive, not a second copy.
    Verify every included source byte before issuing per-recording markers.
    """
    path=Path(path);root=Path(root)
    with zipfile.ZipFile(path) as z:
        _,entries=evidence._verify_open(z)
        mapping=json.loads(z.read("evidence/recording-map.json"))
        if mapping.get("schema")!=archive.SCHEMA:raise ValueError("Unknown archive")
        groups={}
        for item in mapping["entries"]:
            rel=item["relative"]
            if not archive._safe_relative(rel):raise ValueError("Unsafe path")
            groups.setdefault(rel.split("/")[0],[]).append((rel,sha(z.read("evidence/"+item["file"]))))
    keys=[]
    for name,items in groups.items():
        key=sha(json.dumps(sorted(items),separators=(",",":")).encode())
        if key!=source_key(root/"drive-recordings"/name):raise ValueError("Source changed")
        keys.append(key)
    r=send(path,config)
    if r["files"]!=sum(map(len,groups.values())):raise ValueError("Incomplete receipt")
    for key in keys:
        marker=root/"sync-receipts"/(key+".json")
        if not marker.exists():drive_logger._json_file(marker,r)
    return r


def _check_package(bundle,key,session_name):
    """Check cached outbox against the selected source identity before sending."""
    if bundle.is_symlink() or not bundle.is_file() or bundle.stat().st_size>MAX_WIRE:
        raise ValueError("Invalid cached package")
    with zipfile.ZipFile(bundle) as z:
        _,entries=evidence._verify_open(z)
        mapping=json.loads(z.read("evidence/recording-map.json"))
        if mapping.get("schema")!=archive.SCHEMA or not isinstance(mapping.get("entries"),list):
            raise ValueError("Unknown recording map")
        hashes={e["name"]:e["sha256"] for e in entries}
        pairs=[];names=set();paths=set()
        for item in mapping["entries"]:
            name,rel=item["file"],item["relative"]
            if (not archive._safe_relative(rel) or rel.split("/")[0]!=session_name
                    or name not in hashes or name=="recording-map.json"
                    or name in names or rel in paths):
                raise ValueError("Invalid cached map")
            names.add(name);paths.add(rel)
            pairs.append((rel,hashes[name]))
        if names|{"recording-map.json"}!=set(hashes) or not pairs:
            raise ValueError("Incomplete cached package")
        if sha(json.dumps(sorted(pairs),separators=(",",":")).encode())!=key:
            raise ValueError("Cached package differs from source")
        return len(pairs)


def _cursor_order(recordings, cursor):
    paths=sorted(recordings.iterdir())
    # Scheduling metadata only; never use its value as a path or a receipt.
    # An unreadable/obsolete cursor cannot authorize or skip a source.
    try:
        if cursor.is_symlink() or not cursor.is_file():
            raise ValueError("No cursor")
        with cursor.open("rb") as stream:
            raw=stream.read(1025)
        if len(raw)>1024:raise ValueError("Invalid cursor")
        state=json.loads(raw)
        after=state["after"]
        if (state["schema"]!="jodiag.sync_cursor.v1" or type(after) is not str
                or not archive.STAMP.fullmatch(after)):
            raise ValueError("Invalid cursor")
    except (OSError,ValueError,TypeError,KeyError,UnicodeError):
        return paths
    return [p for p in paths if p.name>after]+[p for p in paths if p.name<=after]


def _save_cursor(cursor, after):
    if cursor.is_symlink() or (cursor.exists() and not cursor.is_file()):
        raise ValueError("Invalid cursor destination")
    with tempfile.TemporaryDirectory(prefix=".cursor-",dir=cursor.parent) as tmp:
        candidate=Path(tmp)/"cursor.json"
        drive_logger._json_file(candidate,{"schema":"jodiag.sync_cursor.v1","after":after})
        os.chmod(candidate,0o600)
        os.replace(candidate,cursor)


def tick(root,config):
    root=Path(root)
    outbox=root/"sync-outbox";receipts=root/"sync-receipts"
    sent=0;skipped=0;deferred=0;attempts=0;local_errors=0;transfer_stopped=False
    cursor=outbox/".tick-cursor.json"
    last_attempted=None
    for p in _cursor_order(root/"drive-recordings",cursor):
        # Only modern recorded, finalized sessions; no legacy provenance guesses.
        if not p.is_dir() or p.is_symlink() or not archive.STAMP.fullmatch(p.name):continue
        head=p/("profile-check.json" if (p/"profile-check.json").is_file() else "session.json")
        if not head.is_file() or not (p/"result.json").is_file():continue
        try:
            if read_json(head).get("kind")!="recorded":continue
            key=source_key(p)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            deferred+=1
            continue
        marker=receipts/(key+".json")
        if marker.is_file():
            skipped+=1
            continue
        if attempts>=MAX_PER_TICK:break
        attempts+=1
        bundle=outbox/(key+".zip")
        try:
            if not bundle.exists():
                with tempfile.TemporaryDirectory(prefix=".pack-",dir=outbox) as tmp:
                    candidate=Path(tmp)/"package.zip"
                    archive.pack(candidate,[p],confirmed=True)
                    if source_key(p)!=key:raise ValueError("Source changed during pack")
                    candidate.rename(bundle)
            files=_check_package(bundle,key,p.name)
            if source_key(p)!=key:raise ValueError("Source changed before transfer")
        except (OSError,ValueError,KeyError,TypeError,AttributeError,zipfile.BadZipFile):
            # Preserve the source and suspect outbox. Other recordings remain eligible.
            deferred+=1;local_errors+=1
            last_attempted=p.name
            continue
        try:
            r=send(bundle,config)
            if r["files"]!=files:raise ValueError("Incomplete receipt")
            drive_logger._json_file(marker,r)
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired):
            # A common transport outage may affect every session. Retry next tick,
            # without deleting originals or issuing unconfirmed receipts.
            deferred+=1;transfer_stopped=True
            break
        sent+=1
        last_attempted=p.name
    # Advance only past completed local attempts; an unconfirmed transfer
    # remains eligible on the next tick, without replaying confirmed receipts.
    if last_attempted is not None:_save_cursor(cursor,last_attempted)
    return {"sent":sent,"already_confirmed":skipped,"deferred":deferred,
            "local_package_errors":local_errors,"transfer_stopped":transfer_stopped}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("receive","seed","tick"))
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    try:
        if args.action=="receive":
            if os.environ.get("SSH_ORIGINAL_COMMAND")!=COMMAND:
                raise ValueError("Command not permitted")
            os.umask(0o077)
            r=receive(sys.stdin.buffer)
        else:
            config=read_json(ROOT/"recording-sync.json")
            if config.get("enabled") is not True:raise ValueError("Sync disabled")
            for name in ("sync-outbox","sync-receipts"):
                (ROOT/name).mkdir(mode=0o700,exist_ok=True)
            if args.action=="seed":
                if args.archive is None:raise ValueError("Archive required")
                r=seed(args.archive,ROOT,config)
            else:r=tick(ROOT,config)
        print(json.dumps(r,ensure_ascii=True))
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired,zipfile.BadZipFile):
        print("JODIAG_SYNC_NOT_CONFIRMED",file=sys.stderr)
        return 1
    return 1 if args.action=="tick" and (r["transfer_stopped"] or r["local_package_errors"]) else 0


if __name__=="__main__":raise SystemExit(main())
