"""Private, explicitly selected diagnostic evidence exchange for JoData.
Local verification only, no network, encryption or automatic restore.
"""
import hashlib
import json
from pathlib import Path
import re
import zipfile

MAX_FILE=16*1024*1024
MAX_TOTAL=64*1024*1024
MAX_FILES=32
SCHEMA="jodiag.evidence.v1"

def digest(raw):return hashlib.sha256(raw).hexdigest()

def create(output,paths,*,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm private evidence selection")
    p=Path(output)
    if p.suffix.lower()!=".zip" or not 1<=len(paths)<=MAX_FILES:raise ValueError("Select new ZIP and 1–32 files")
    entries=[];payloads=[];total=0
    for source in paths:
        f=Path(source)
        if f.is_symlink() or not f.is_file() or f.suffix.lower() not in (".json",".jsonl",".csv",".log",".html") or f.stat().st_size>MAX_FILE:
            raise ValueError("Unsupported evidence file")
        raw=f.read_bytes();total+=len(raw)
        if len(raw)>MAX_FILE or total>MAX_TOTAL:raise ValueError("Evidence size limit")
        if f.name in {e["name"] for e in entries}:raise ValueError("Duplicate evidence basename")
        if not safe_name(f.name):raise ValueError("Unsafe evidence name")
        entries.append({"name":f.name,"size":len(raw),"sha256":digest(raw)})
        payloads.append(raw)
    manifest={"schema":SCHEMA,"privacy":"private","files":entries}
    with zipfile.ZipFile(p,"x",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
        for e,raw in zip(entries,payloads):z.writestr("evidence/"+e["name"],raw)
    return verify(p)

def safe_name(n):
    return isinstance(n,str) and 1<=len(n)<=180 and n not in (".","..") and not any(c in n for c in "/\\:") and all(ord(c)>=32 for c in n) and not n.endswith((" ","."))

def verify(path):
    p=Path(path)
    if p.stat().st_size>MAX_TOTAL+1024*1024:raise ValueError("Archive too large")
    with zipfile.ZipFile(p) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        if len(names)!=len(set(names)) or not 2<=len(names)<=MAX_FILES+1 or "manifest.json" not in names:
            raise ValueError("Invalid archive entries")
        if any(i.file_size>MAX_FILE or i.is_dir() or i.flag_bits&1 for i in infos) or sum(i.file_size for i in infos)>MAX_TOTAL+1024*1024:
            raise ValueError("Invalid archive size/type")
        if z.getinfo("manifest.json").file_size>65536:raise ValueError("Manifest too large")
        m=json.loads(z.read("manifest.json"))
        if not isinstance(m,dict) or m.get("schema")!=SCHEMA or m.get("privacy")!="private":raise ValueError("Unknown evidence manifest")
        entries=m.get("files")
        if not isinstance(entries,list) or not 1<=len(entries)<=MAX_FILES:raise ValueError("Invalid manifest count")
        expected={"manifest.json"}
        for e in entries:
            if not isinstance(e,dict) or set(e)!={"name","size","sha256"} or not safe_name(e["name"]) or type(e["size"]) is not int or not 0<=e["size"]<=MAX_FILE or not isinstance(e["sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",e["sha256"]):
                raise ValueError("Invalid evidence entry")
            n="evidence/"+e["name"]
            if n in expected:raise ValueError("Duplicate manifest entry")
            expected.add(n)
            if n not in names or z.getinfo(n).file_size!=e["size"] or digest(z.read(n))!=e["sha256"]:raise ValueError("Evidence mismatch")
        if expected!=set(names):raise ValueError("Unexpected archive contents")
    return {"schema":SCHEMA,"privacy":"private","files_verified":len(entries),"bytes_verified":sum(e["size"] for e in entries),
            "local_integrity_verified":True,"encrypted":False,"external_backup_verified":False,
            "note":"Content consistency only, not authenticity or cloud/restore verification."}
