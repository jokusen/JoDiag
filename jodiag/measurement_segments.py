"""Bounded rotating JSONL storage shared by offline and stationary recordings."""
import hashlib
import json
import os
from pathlib import Path
import shutil

from . import drive_logger as d, kwp_live as k


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Segments:
    """Exclusive segment creation; durable rows; final manifest on close."""
    def __init__(self,path,*,segment_rows=600,max_rows=20000):
        if not 1<=segment_rows<=10000 or not 1<=max_rows<=20000:
            raise ValueError("Invalid storage limits")
        self.path=Path(path)
        self.segment_rows=segment_rows
        self.max_rows=max_rows
        self.f=None
        self.count=0
        self.entries=[]
        self.n=0
        self.closed=False

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()

    def seal(self):
        if self.f is None:return
        p=Path(self.f.name)
        self.f.close()
        self.f=None
        self.entries.append({"name":p.name,"rows":self.n,"sha256":digest(p)})
        self.n=0

    def append(self,row):
        if self.closed or self.count>=self.max_rows:raise ValueError("Storage row limit or closed")
        if self.n>=self.segment_rows:self.seal()
        if self.f is None:
            if shutil.disk_usage(self.path).free<d.RESERVE:raise OSError("Disk reserve")
            self.f=(self.path/f"measurements-{len(self.entries)+1:04d}.jsonl").open("x",encoding="ascii",newline="\n")
        self.f.write(json.dumps(row,ensure_ascii=True,allow_nan=False)+"\n")
        self.f.flush()
        os.fsync(self.f.fileno())
        self.count+=1
        self.n+=1

    def close(self):
        if not self.closed:
            self.seal()
            self.closed=True


def read(path,*,segment_rows,max_rows,manifest):
    """Validate a bounded segment set; never infer or repair missing data."""
    p=Path(path)
    if (p/"measurements.jsonl").exists():raise ValueError("Mixed measurement formats")
    files=sorted(p.glob("measurements-*.jsonl"))
    if len(files)>(max_rows+segment_rows-1)//segment_rows:raise ValueError("Too many segments")
    if manifest is not None and (not isinstance(manifest,list) or len(manifest)!=len(files)):
        raise ValueError("Invalid segment manifest")
    rows=[]
    for i,f in enumerate(files):
        if f.name!=f"measurements-{i+1:04d}.jsonl" or f.is_symlink() or f.stat().st_size>2*1024*1024:
            raise ValueError("Invalid segment")
        raw=f.read_bytes()
        if not raw or not raw.endswith(b"\n"):raise ValueError("Incomplete segment; original retained")
        decoded=k.replay(f)
        if not 1<=len(decoded)<=segment_rows or (i<len(files)-1 and len(decoded)!=segment_rows):
            raise ValueError("Invalid segment row count")
        if manifest is not None and manifest[i]!={"name":f.name,"rows":len(decoded),"sha256":hashlib.sha256(raw).hexdigest()}:
            raise ValueError("Segment manifest mismatch")
        if f.read_bytes()!=raw:raise ValueError("Segment changed during read")
        rows.extend(decoded)
    if len(rows)>max_rows:raise ValueError("Too many measurement rows")
    return rows,files
