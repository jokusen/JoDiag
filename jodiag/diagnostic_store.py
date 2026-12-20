"""Private persistent observation store. No live access or automatic permissions."""
import json, hashlib, sqlite3, re
from pathlib import Path
from contextlib import contextmanager
from . import icarsoft_history, icarsoft_import
from .fleet import default_path

SCHEMA_VERSION=1
def path():return default_path().parent/"diagnostic-observations.sqlite3"

def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def fingerprint(obj):return hashlib.sha256(canonical(obj).encode()).hexdigest()

@contextmanager
def connection(p=None,*,readonly=False):
    p=Path(p) if p is not None else path()
    if readonly:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)
    else:
        p.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(p,timeout=10)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        version=db.execute("PRAGMA user_version").fetchone()[0]
        if version==0 and not readonly:
            if db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]:
                raise ValueError("Unrecognized database; not modified")
            db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE reports (
              sha TEXT PRIMARY KEY, brand TEXT NOT NULL, version TEXT NOT NULL,
              vehicle_key TEXT, report_time TEXT, count_matches INTEGER NOT NULL,
              payload TEXT NOT NULL);
            CREATE TABLE observations (
              sha TEXT NOT NULL REFERENCES reports(sha), system_no INTEGER NOT NULL,
              record_no INTEGER NOT NULL, brand TEXT NOT NULL, version TEXT NOT NULL,
              model TEXT NOT NULL, system TEXT NOT NULL, code TEXT NOT NULL,
              status TEXT NOT NULL, description TEXT NOT NULL,
              PRIMARY KEY(sha,system_no,record_no));
            CREATE INDEX lookup_code ON observations(brand,code,system,version);
            CREATE INDEX lookup_vehicle ON reports(vehicle_key);
            CREATE TABLE recordings (
              sha TEXT PRIMARY KEY, schema_name TEXT NOT NULL, category TEXT NOT NULL,
              brand TEXT, record_count INTEGER NOT NULL, count_matches INTEGER,
              payload TEXT NOT NULL);
            PRAGMA user_version=1;
            COMMIT;
            """)
        elif version!=SCHEMA_VERSION:
            raise ValueError("Unsupported database revision")
        yield db
        if not readonly:db.commit()
    except Exception:
        if not readonly:db.rollback()
        raise
    finally:db.close()

def import_reports(folder,p=None):
    corpus=icarsoft_import.batch(folder)
    inserted=0;skipped=0
    with connection(p) as db:
        db.execute("BEGIN IMMEDIATE")
        for r in corpus["reports"]:
            sha=r["source_sha256"]
            if not re.fullmatch(r"[a-f0-9]{64}",sha):raise ValueError("Invalid source fingerprint")
            old=db.execute("SELECT payload FROM reports WHERE sha=?",(sha,)).fetchone()
            if old:
                skipped+=1;continue
            # A reported VIN is only an unverified grouping key. Do not enroll it.
            vehicle=fingerprint([r["brand_raw"],r["vin"]]) if r.get("vin") else None
            db.execute("INSERT INTO reports VALUES (?,?,?,?,?,?,?)",(sha,r["brand_raw"],r["version"],vehicle,r.get("report_local_time"),int(r["count_matches"]),canonical(r)))
            model=canonical([(f["title"],f["value"]) for f in r["vehicle_fields"] if f["title"].casefold() in ("modell","fahrzeugmodell","model")])
            for si,s in enumerate(r["systems"]):
                for ri,x in enumerate(s["records"]):
                    db.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?)",(sha,si,ri,r["brand_raw"],r["version"],model,s["name"],x["code_raw"],x["status_raw"],x["description"]))
            inserted+=1
    return {"inserted_reports":inserted,"already_present":skipped,"input_duplicates":corpus["duplicates"],"errors":corpus["errors"],**summary(p)}

def import_recordings(folder,p=None):
    root=Path(folder)
    files=sorted(f for f in root.rglob("*") if f.is_file() and (f.suffix.lower()==".csv" or f.name in ("dtc_data.dat","combo_data.dat","datastream_info.dat")))
    if not 1<=len(files)<=icarsoft_import.MAX_FILES:raise ValueError("Select bounded recording folder")
    inserted=0;skipped=0;errors=[]
    with connection(p) as db:
        db.execute("BEGIN IMMEDIATE")
        for f in files:
            try:
                if f.suffix.lower()==".csv":r=icarsoft_import.csv_record(f)
                elif f.name=="datastream_info.dat":r=icarsoft_import.stream(f.parent)
                else:r=icarsoft_import.table(f)
                # Include source byte hashes and retained metadata so sessions with
                # identical display content but different time are not merged.
                sha=fingerprint(r)
                meta=r.get("metadata",{})
                cur=db.execute("INSERT OR IGNORE INTO recordings VALUES (?,?,?,?,?,?,?)",(sha,r["schema"],r.get("category",f.name),meta.get("carType"),r.get("frame_count",r.get("record_count")),None if "count_matches" not in r else int(r["count_matches"]),canonical(r)))
                if cur.rowcount:inserted+=1
                else:skipped+=1
            except (ValueError,OSError) as exc:errors.append({"file":str(f.relative_to(root)),"error":str(exc)})
    return {"inserted_recordings":inserted,"already_present":skipped,"errors":errors,**summary(p)}

def summary(p=None):
    with connection(p,readonly=True) as db:
        scalar=lambda q:db.execute(q).fetchone()[0]
        return {"schema":"jodiag.diagnostic_store.v1","reports":scalar("SELECT count(*) FROM reports"),
                "dtc_observations":scalar("SELECT count(*) FROM observations"),
                "scoped_codes":scalar("SELECT count(*) FROM (SELECT DISTINCT brand,version,model,system,code FROM observations)"),
                "unverified_vehicle_groups":scalar("SELECT count(DISTINCT vehicle_key) FROM reports"),
                "reports_without_vehicle_key":scalar("SELECT count(*) FROM reports WHERE vehicle_key IS NULL"),
                "recordings":scalar("SELECT count(*) FROM recordings"),
                "brand_counts":dict(db.execute("SELECT brand,count(*) FROM reports GROUP BY brand")),
                "integrity":scalar("PRAGMA quick_check"),"foreign_key_violations":len(db.execute("PRAGMA foreign_key_check").fetchall()),
                "vehicle_requests_sent":0,"automatic_reads_authorized":False,"write_authorized":False}

def search(brand,code,*,system=None,version=None,p=None,limit=200):
    if not isinstance(brand,str) or not brand.strip() or not isinstance(code,str) or not code.strip() or type(limit) is not int or not 1<=limit<=1000:
        raise ValueError("Explicit manufacturer token and raw code required")
    where=["o.brand=?","o.code=?"];args=[brand,code]
    if system is not None:where.append("o.system=?");args.append(system)
    if version is not None:where.append("o.version=?");args.append(version)
    sql="SELECT o.*,r.count_matches,r.report_time FROM observations o JOIN reports r ON r.sha=o.sha WHERE "+" AND ".join(where)+" ORDER BY o.version,o.system,o.sha,o.system_no,o.record_no LIMIT ?"
    with connection(p,readonly=True) as db:
        rows=[dict(x) for x in db.execute(sql,args+[limit+1])]
    for x in rows:x.update(kind="historical_observation",meaning_verified=False,model=json.loads(x["model"]))
    return {"matches":rows[:limit],"truncated":len(rows)>limit,"vehicle_requests_sent":0,"automatic_reads_authorized":False,"write_authorized":False}

def backup(destination,p=None):
    dst=Path(destination)
    if dst.exists():raise FileExistsError("Backup already exists")
    dst.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive creation; SQLite backup API preserves a consistent snapshot.
    with dst.open("xb"):pass
    try:
        with connection(p,readonly=True) as src:
            target=sqlite3.connect(dst)
            try:
                src.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("Backup integrity failed")
            finally:target.close()
        return summary(dst)
    except Exception:
        dst.unlink(missing_ok=True)
        raise
