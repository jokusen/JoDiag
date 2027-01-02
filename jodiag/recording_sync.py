"""Restricted LAN-only SSH recording exchange. No vehicle access or remote shell.
The host/key and fixed paths are local configuration, never archive-controlled.
"""
import argparse
import hashlib
import io
import json
import stat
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
MARKER_SCHEMA="jodiag.sync_marker.v1"
MAX_MARKER=16384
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
    if (not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest)
            or not isinstance(r,dict) or r.get("schema")!=SCHEMA or r.get("sha256")!=digest
            or ("already_present" in r and type(r["already_present"]) is not bool)
            or type(r.get("files")) is not int or r["files"]<1
            or type(r.get("sessions")) is not int or r["sessions"]<1
            or type(r.get("requests")) is not int or r["requests"]<0
            or r.get("road_qualified") is not False):
        raise ValueError("Unconfirmed server receipt")
    return r


def _unique_object(items):
    result={}
    for key,value in items:
        if key in result:raise ValueError("Duplicate JSON key")
        result[key]=value
    return result


def _regular_bytes(path,limit):
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=limit:
        raise ValueError("Invalid local evidence")
    flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)|getattr(os,"O_BINARY",0)
    with os.fdopen(os.open(path,flags),"rb") as stream:
        current=os.fstat(stream.fileno())
        if not os.path.samestat(info,current) or current.st_nlink!=1:
            raise ValueError("Local evidence changed")
        raw=stream.read(limit+1)
    if len(raw)!=info.st_size:raise ValueError("Local evidence changed")
    return raw


def send(path,config):
    raw=_regular_bytes(Path(path),MAX_WIRE)
    if not raw or len(raw)>MAX_WIRE:raise ValueError("Archive size")
    # OpenSSH uses the already independently verified local known_hosts file.
    args=[config["ssh"],"-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
          "-o","HostKeyAlgorithms=ssh-ed25519","-o","IdentitiesOnly=yes",
          "-o","ConnectTimeout=5","-o","ServerAliveInterval=10","-o","ServerAliveCountMax=1",
          "-i",config["key"],config["destination"],COMMAND]
    run=subprocess.run(args,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
    if run.returncode or len(run.stdout)>8192:raise OSError("SSH transfer not confirmed")
    return _verify_receipt(json.loads(run.stdout,object_pairs_hook=_unique_object),sha(raw))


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
    raw=_regular_bytes(path,MAX_WIRE)
    digest=sha(raw)
    groups,files=_package_groups(raw)
    outbox=root/"sync-outbox"
    outbox.mkdir(mode=0o700,exist_ok=True)
    receipts=root/"sync-receipts"
    _check_directories(receipts,outbox)
    pending=[];existing=None
    for name,key in groups.items():
        if key!=source_key(root/"drive-recordings"/name):raise ValueError("Source changed")
        marker=receipts/(key+".json")
        confirmed=_confirmed(marker,outbox,key,name)
        if confirmed is None:
            pending.append((marker,key))
        elif confirmed["sha256"]!=digest:
            raise ValueError("Existing receipt belongs to another archive")
        else:
            existing=confirmed
    if not pending:return existing
    # Keep one immutable local copy for all source markers in this seed.
    bundle=outbox/("seed-"+digest+".zip")
    try:
        bundle.lstat()
    except FileNotFoundError:
        with bundle.open("xb") as stream:stream.write(raw)
    if _regular_bytes(bundle,MAX_WIRE)!=raw:raise ValueError("Seed cache differs")
    r=existing if existing is not None else send(bundle,config)
    _check_transfer(r,digest,files)
    for name,key in groups.items():
        if source_key(root/"drive-recordings"/name)!=key:raise ValueError("Source changed")
    for marker,key in pending:
        _write_marker(marker,key,"seed",digest,r)
    return r


def _package_groups(raw):
    """Derive source identities and the total file count from verified ZIP bytes."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        _,entries=evidence._verify_open(z)
        mapping=json.loads(z.read("evidence/recording-map.json"),object_pairs_hook=_unique_object)
        if (not isinstance(mapping,dict) or mapping.get("schema")!=archive.SCHEMA
                or not isinstance(mapping.get("entries"),list)):
            raise ValueError("Unknown recording map")
        hashes={e["name"]:e["sha256"] for e in entries}
        groups={};names=set();paths=set()
        for item in mapping["entries"]:
            if not isinstance(item,dict) or set(item)!={"file","relative"}:
                raise ValueError("Invalid cached map entry")
            name,rel=item["file"],item["relative"]
            if (not archive._safe_relative(rel) or not isinstance(name,str)
                    or name not in hashes or name=="recording-map.json"
                    or name in names or rel in paths):
                raise ValueError("Invalid cached map")
            names.add(name);paths.add(rel)
            groups.setdefault(rel.split("/")[0],[]).append((rel,hashes[name]))
        if names|{"recording-map.json"}!=set(hashes) or not groups:
            raise ValueError("Incomplete cached package")
        return {name:sha(json.dumps(sorted(pairs),separators=(",",":")).encode())
                for name,pairs in groups.items()},len(paths)


def _package_proof(bundle,key,session_name):
    raw=_regular_bytes(bundle,MAX_WIRE)
    groups,files=_package_groups(raw)
    if groups!={session_name:key}:raise ValueError("Cached package differs from source")
    return sha(raw),files


def _check_package(bundle,key,session_name):
    return _package_proof(bundle,key,session_name)[1]


def _check_directories(receipts,outbox):
    for directory in (receipts,outbox):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Invalid sync directory")


def _check_transfer(receipt,digest,files):
    # send() validates the wire receipt against the bytes actually transmitted.
    # Independently compare its archive identity with the pre-transfer proof.
    if (type(receipt["files"]) is not int or receipt["files"]!=files
            or receipt.get("sha256",digest)!=digest):
        raise ValueError("Incomplete or inconsistent receipt")


def _write_marker(marker,key,mode,digest,receipt):
    record=dict(receipt,marker_schema=MARKER_SCHEMA,source_key=key,
                archive_sha256=digest,mode=mode)
    data=json.dumps(record,separators=(",",":"),allow_nan=False).encode()
    if len(data)>MAX_MARKER:raise ValueError("Oversized marker")
    # Exclusive creation preserves any conflicting marker, including dangling links.
    with marker.open("xb") as stream:stream.write(data)


def _confirmed(marker,outbox,key,name):
    """Only a genuinely absent marker permits a new transfer."""
    try:
        marker.lstat()
    except FileNotFoundError:
        return None
    record=json.loads(_regular_bytes(marker,MAX_MARKER).decode("utf-8"),
                      object_pairs_hook=_unique_object)
    if not isinstance(record,dict):raise ValueError("Invalid receipt marker")
    fields={"schema","sha256","files","sessions","requests","already_present","road_qualified"}
    binding={"marker_schema","source_key","archive_sha256","mode"}
    if set(record)-fields-binding:raise ValueError("Unknown marker fields")
    receipt={k:v for k,v in record.items() if k in fields}
    digest=receipt.get("sha256")
    _verify_receipt(receipt,digest)
    if binding.intersection(record):
        if (record.get("marker_schema")!=MARKER_SCHEMA or record.get("source_key")!=key
                or record.get("archive_sha256")!=digest or record.get("mode") not in ("single","seed")):
            raise ValueError("Invalid source binding")
        mode=record["mode"]
    else:
        # A legacy bare receipt needs independent proof from its exact single-source ZIP.
        mode="single"
    if mode=="single":
        actual,files=_package_proof(outbox/(key+".zip"),key,name)
    else:
        raw=_regular_bytes(outbox/("seed-"+digest+".zip"),MAX_WIRE)
        actual=sha(raw)
        groups,files=_package_groups(raw)
        if groups.get(name)!=key:raise ValueError("Source absent from seed")
    if actual!=digest or receipt["files"]!=files:
        raise ValueError("Receipt does not match verified archive")
    return receipt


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
    marker_errors=0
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
        try:
            _check_directories(receipts,outbox)
            if _confirmed(marker,outbox,key,p.name) is not None:
                skipped+=1
                continue
        except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError,
                RuntimeError,EOFError,zipfile.BadZipFile):
            # Preserve ambiguous evidence for manual review. Never retry it silently.
            deferred+=1;marker_errors+=1
            continue
        if attempts>=MAX_PER_TICK:break
        attempts+=1
        bundle=outbox/(key+".zip")
        try:
            if bundle.is_symlink():raise ValueError("Linked cached package")
            if not bundle.exists():
                with tempfile.TemporaryDirectory(prefix=".pack-",dir=outbox) as tmp:
                    candidate=Path(tmp)/"package.zip"
                    archive.pack(candidate,[p],confirmed=True)
                    if source_key(p)!=key:raise ValueError("Source changed during pack")
                    candidate.rename(bundle)
            digest,files=_package_proof(bundle,key,p.name)
            if source_key(p)!=key:raise ValueError("Source changed before transfer")
        except (OSError,ValueError,KeyError,TypeError,AttributeError,zipfile.BadZipFile):
            # Preserve the source and suspect outbox. Other recordings remain eligible.
            deferred+=1;local_errors+=1
            last_attempted=p.name
            continue
        try:
            r=send(bundle,config)
            _check_transfer(r,digest,files)
            if source_key(p)!=key:raise ValueError("Source changed during transfer")
            _write_marker(marker,key,"single",digest,r)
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
            "local_package_errors":local_errors,"receipt_marker_errors":marker_errors,
            "transfer_stopped":transfer_stopped}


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
    return 1 if args.action=="tick" and (r["transfer_stopped"] or r["local_package_errors"]
                                         or r["receipt_marker_errors"]) else 0


if __name__=="__main__":raise SystemExit(main())
