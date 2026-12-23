"""Private multi-brand import of exported user diagnostic observations.
No manufacturer database extraction, live requests or compatibility grants.
"""
import base64,csv,hashlib,io,json,math,re,zlib
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter,defaultdict
from . import icarsoft_history
from .telemetry import Series

MAX_BYTES=16*1024*1024
MAX_FILES=2000
MAX_ROWS=100000

def read(path):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("Export too large")
    return p.read_bytes()

def digest(raw):return hashlib.sha256(raw).hexdigest()

def array(raw):
    if not 0<len(raw)<=MAX_BYTES:raise ValueError("Empty or oversized export")
    b=b"".join(raw.split())
    if len(b)%4==1:raise ValueError("Invalid Base64 length")
    try:
        packed=base64.b64decode(b+b"="*((-len(b))%4),validate=True)
        d=zlib.decompressobj();plain=d.decompress(packed,MAX_BYTES+1)
        if len(plain)>MAX_BYTES or not d.eof or d.unused_data or d.unconsumed_tail:raise ValueError("Incomplete or oversized compressed export")
        obj=json.loads(plain.decode("utf-8-sig"),parse_constant=lambda _:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    except (zlib.error,UnicodeError,RecursionError) as e:raise ValueError("Invalid compressed export") from e
    if not isinstance(obj,list) or len(obj)>MAX_ROWS:raise ValueError("Expected bounded export array")
    return obj

def clock(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{2,6}:[0-5][0-9]",value):raise ValueError("Unsupported recorded time format")
    a,b=map(int,value.split(":"))
    return a*60+b

def number(value):
    if not isinstance(value,str) or not re.fullmatch(r"[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?",value.strip()):return None
    n=float(value.replace(",","."))
    return n if math.isfinite(n) else None

def stream(folder):
    root=Path(folder);names_raw=read(root/"datastream_data_name.dat");names=array(names_raw)
    labels={}
    for row in names:
        if not isinstance(row,dict) or type(row.get("id")) is not int or not isinstance(row.get("dataName"),str) or row["id"] in labels:raise ValueError("Ambiguous measurement labels")
        labels[row["id"]]=row["dataName"]
    files=sorted(list(root.glob("datastream_data_*.dat"))+list((root/"data").glob("datastream_data_*.dat")),key=lambda p:int(p.stem.rsplit("_",1)[1]) if p.stem.rsplit("_",1)[1].isdigit() else -1)
    files=[p for p in files if re.fullmatch(r"datastream_data_[0-9]+",p.stem)]
    if not files or len(files)>MAX_FILES:raise ValueError("No supported measurement chunks")
    if len({p.name for p in files})!=len(files):raise ValueError("Duplicate measurement chunk")
    frames=[];hashes={"datastream_data_name.dat":digest(names_raw)};empty=[]
    for p in files:
        raw=read(p);hashes[p.relative_to(root).as_posix()]=digest(raw)
        if not raw:empty.append(p.name);continue
        frames.extend(array(raw))
        if len(frames)>MAX_ROWS:raise ValueError("Too many frames")
    if not frames:raise ValueError("No recorded frames")
    values=[];previous=-1
    for frame in frames:
        if not isinstance(frame,dict) or not isinstance(frame.get("frameList"),list):raise ValueError("Invalid frame")
        t=clock(frame.get("time"))
        if t<previous:raise ValueError("Recorded time out of order")
        previous=t;seen=set();row=[]
        for item in frame["frameList"]:
            if not isinstance(item,dict) or type(item.get("id")) is not int or item["id"] not in labels or item["id"] in seen or not isinstance(item.get("uStr"),str) or not isinstance(item.get("vStr"),str):raise ValueError("Unresolved measurement channel")
            k=item["id"];seen.add(k)
            row.append({"id":k,"label":labels[k],"unit":item["uStr"],"raw_value":item["vStr"],"value":number(item["vStr"])})
        values.append({"time_raw":frame["time"],"time_s":t,"channels":row})
    meta=metadata(root/"datastream_info.dat")
    return {"schema":"jodiag.icarsoft_stream.v1","kind":"external_historical_recording","metadata":meta,
            "hashes":hashes,"empty_chunks":empty,"frames":values,"frame_count":len(values),
            "count_matches":meta.get("recordTotal")==len(values),"vehicle_identity_verified":False,"vehicle_requests_sent":0}

def metadata(path):
    obj=json.loads(read(path).decode("utf-8-sig"))
    if not isinstance(obj,dict):raise ValueError("Invalid export metadata")
    # Do not expose the original device filesystem path.
    return {k:obj[k] for k in ("appVersion","carType","recordTime","recordTotal","title") if k in obj}

def table(path):
    p=Path(path);raw=read(p)
    if p.name not in ("dtc_data.dat","combo_data.dat"):raise ValueError("Select exported DTC or combination recording")
    rows=[]
    for item in array(raw):
        if not isinstance(item,dict):raise ValueError("Invalid display row")
        fields={}
        for k in ("rowone","rowtwo","rowthree","rowfour","rowfive"):
            if k not in item:continue
            block=item[k]
            if not isinstance(block,dict) or not isinstance(block.get("sBlkGrid"),dict):raise ValueError("Invalid row layout")
            value=block["sBlkGrid"].get("textContentString")
            if not isinstance(value,str):raise ValueError("Invalid recorded display text")
            fields[k]=value
        if not fields:raise ValueError("Empty display row")
        rows.append({"display_type":item.get("dispalyType"),"fields":fields})
    meta=metadata(p.with_name(p.name.replace("_data.dat","_info.dat")))
    return {"schema":"jodiag.icarsoft_display.v1","kind":"external_historical_recording","category":p.stem,
            "metadata":meta,"source_sha256":digest(raw),"rows":rows,"record_count":len(rows),
            "count_matches":meta.get("recordTotal")==len(rows),"fault_memory_complete_verified":False,"vehicle_requests_sent":0}

def csv_record(path):
    raw=read(path);rows=list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    if not 3<=len(rows)<=MAX_ROWS+2 or len(rows[0])<2 or rows[0][0]!="Time" or rows[1][0]!="sec" or any(len(r)!=len(rows[0]) for r in rows):raise ValueError("Unsupported iCarsoft CSV layout")
    result=[];prev=-1
    for row in rows[2:]:
        t=clock(row[0])
        if t<prev:raise ValueError("Recorded time out of order")
        prev=t
        result.append({"time_s":t,"time_raw":row[0],"channels":[{"id":i,"label":n,"unit":u,"raw_value":v,"value":number(v)} for i,(n,u,v) in enumerate(zip(rows[0][1:],rows[1][1:],row[1:]),1)]})
    return {"schema":"jodiag.icarsoft_stream.v1","kind":"external_historical_recording","source_sha256":digest(raw),
            "frames":result,"frame_count":len(result),"vehicle_identity_verified":False,"vehicle_requests_sent":0}

def series(report):
    frames=report["frames"];keys={}
    for f in frames:
        for c in f["channels"]:
            keys.setdefault((c["id"],c["label"],c["unit"]),{})
    for i,f in enumerate(frames):
        for c in f["channels"]:keys[(c["id"],c["label"],c["unit"])][i]=c["value"]
    return [Series(label,unit,"Aufgezeichnete Zeit [s]",tuple((f["time_s"],vals.get(i)) for i,f in enumerate(frames)))
            for (_,label,unit),vals in keys.items() if any(v is not None for v in vals.values())]

def reference_summary(report, *, speed_id=None):
    """Describe an external recording without inferring vehicle or PID identities.

    An optional speed-channel ID is an explicit operator selection, not an
    inferred translation. Times are exported frame times (not ECU sample
    times). No interpolation, time integration, or driving authorization.
    """
    if (report.get("schema")!="jodiag.icarsoft_stream.v1"
            or report.get("kind")!="external_historical_recording"):
        raise ValueError("Select external measurement recording")
    frames=report.get("frames")
    if not isinstance(frames,list) or not 1<=len(frames)<=MAX_ROWS:
        raise ValueError("Invalid frame count")
    times=[]
    keys={}
    for i,f in enumerate(frames):
        t=f["time_s"]
        if type(t) not in (int,float) or not math.isfinite(t) or t<0 or times and t<times[-1]:
            raise ValueError("Invalid frame time")
        times.append(t)
        seen=set()
        for c in f["channels"]:
            key=(c["id"],c["label"],c["unit"])
            if key in seen:raise ValueError("Duplicate frame channel")
            seen.add(key)
            v=c["value"]
            if v is not None and (type(v) not in (int,float) or not math.isfinite(v)):
                raise ValueError("Invalid numeric sample")
            channel=keys.setdefault(key,[])
            if v is not None:channel.append((t,v))
    if len(keys)>4096:raise ValueError("Too many channels")
    channels=[]
    for (cid,label,unit),points in keys.items():
        gaps=[b[0]-a[0] for a,b in zip(points,points[1:])]
        values=[v for _,v in points]
        channels.append({"id":cid,"label":label,"unit":unit,
            "numeric_samples":len(points),"missing_or_non_numeric":len(frames)-len(points),
            "min":min(values) if values else None,"max":max(values) if values else None,
            "mean_frame_interval_s":sum(gaps)/len(gaps) if gaps else None,
            "max_frame_gap_s":max(gaps) if gaps else None,
            "repeated_frame_timestamps":sum(g==0 for g in gaps)})
    motion=None
    if speed_id is not None:
        if type(speed_id) is not int:raise ValueError("Select numeric channel ID")
        matched=[(k,v) for k,v in keys.items() if k[0]==speed_id]
        if len(matched)!=1 or matched[0][0][2]!="km/h":
            raise ValueError("Select one unambiguous km/h speed channel")
        key,points=matched[0]
        if not points or any(v<0 for _,v in points):
            raise ValueError("No valid speed observations")
        motion={"selected_speed_id":speed_id,"label":key[1],
                "zero_samples":sum(v==0 for _,v in points),
                "positive_samples":sum(v>0 for _,v in points),
                "unknown_frames":len(frames)-len(points),
                "max_observed_kmh":max(v for _,v in points)}
    return {"schema":"jodiag.external_reference_review.v1",
            "source_kind":report["kind"],"frame_count":len(frames),
            "duration_between_frames_s":times[-1]-times[0],
            "repeated_frame_timestamps":sum(a==b for a,b in zip(times,times[1:])),
            "metadata_count_matches":report.get("count_matches"),
            "channels":channels,"speed_observations":motion,
            "vehicle_identity_verified":False,"road_qualified":False,
            "vehicle_requests_sent":0,
            "note":"Export frame time only; numeric coverage is not ECU refresh rate. Missing values are not zero. No proof of route, continuous motion, or hardware safety."}


def batch(folder):
    root=Path(folder);files=sorted(root.rglob("*.log"))
    if not 1<=len(files)<=MAX_FILES:raise ValueError("Select bounded history folder")
    reports=[];errors=[];seen=set();duplicates=0
    for p in files:
        try:
            r=icarsoft_history.load(p,multi_brand=True)
            if r["source_sha256"] in seen:duplicates+=1;continue
            seen.add(r["source_sha256"]);reports.append(r)
        except (ValueError,OSError) as exc:errors.append({"file":str(p.relative_to(root)),"error":str(exc)})
    index=defaultdict(list);brands=Counter()
    for r in reports:
        brands[r["brand_raw"]]+=1
        model=tuple((f["title"],f["value"]) for f in r["vehicle_fields"] if f["title"].casefold() in ("modell","fahrzeugmodell","model"))
        for system in r["systems"]:
            for record in system["records"]:
                key=(r["brand_raw"],r["version"],model,system["name"],record["code_raw"])
                index[key].append({"source_sha256":r["source_sha256"],"status_raw":record["status_raw"],"description":record["description"],"count_matches":r["count_matches"]})
    knowledge=[{"brand_raw":k[0],"package_version":k[1],"model_fields":k[2],"system":k[3],"code_raw":k[4],
                "observations":v,"description_variants":sorted({o["description"] for o in v}),
                "kind":"historical_observation","meaning_verified":False} for k,v in sorted(index.items())]
    return {"schema":"jodiag.icarsoft_corpus.v1","kind":"private_historical_observations","reports":reports,
            "report_count":len(reports),"count_matched_reports":sum(r["count_matches"] for r in reports),
            "dtc_observation_count":sum(r["parsed_dtc_count"] for r in reports),"brand_counts":dict(brands),
            "duplicates":duplicates,"errors":errors,"knowledge":knowledge,"vehicle_requests_sent":0,
            "automatic_reads_authorized":False,"write_authorized":False}

def save_corpus(report,folder=None):
    if report.get("schema")!="jodiag.icarsoft_corpus.v1":raise ValueError("Expected historical corpus")
    from .fleet import default_path
    folder=Path(folder) if folder is not None else default_path().parent/"icarsoft-corpus"
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+"-corpus.json")
    with path.open("x",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    return path

def lookup(report,brand_raw,code_raw,*,system=None,version=None):
    if report.get("schema")!="jodiag.icarsoft_corpus.v1":raise ValueError("Expected historical corpus")
    if not brand_raw or not code_raw:raise ValueError("Select brand and raw code")
    return [r for r in report["knowledge"] if r["brand_raw"]==brand_raw and r["code_raw"]==code_raw
            and (system is None or r["system"]==system) and (version is None or r["package_version"]==version)]
