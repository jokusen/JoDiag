"""Private persistent synthetic development evidence, with revision-scoped outcomes."""
import argparse,hashlib,json,sqlite3
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from . import exploration_lab as e,local_regression,test_report

VERSION=1
PROJECTS=("JoDiag","JoMeasure","JoRDKS")
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def signature(c):return digest({k:v for k,v in c.items() if k!="seed"})
@contextmanager
def db(path):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    if p.is_symlink():raise ValueError("Database symlink forbidden")
    conn=sqlite3.connect(p,timeout=10)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        version=conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0,VERSION):raise ValueError("Unknown schema")
        with conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS cases(signature TEXT PRIMARY KEY,seed INTEGER NOT NULL,config TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS outcomes(signature TEXT NOT NULL REFERENCES cases(signature),revision TEXT NOT NULL,report_sha TEXT NOT NULL,passed INTEGER NOT NULL CHECK(passed IN (0,1)),evidence TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(signature,revision,report_sha));
            CREATE TABLE IF NOT EXISTS case_projects(signature TEXT REFERENCES cases(signature),project TEXT NOT NULL,PRIMARY KEY(signature,project));
            CREATE TABLE IF NOT EXISTS reports(report_sha TEXT PRIMARY KEY,revision TEXT NOT NULL,created TEXT NOT NULL,case_count INTEGER NOT NULL);
            """)
            conn.execute("PRAGMA user_version=1")
            yield conn
    finally:conn.close()

def validate_row(r):
    if not isinstance(r,dict) or r.get("kind")!="simulation" or r.get("hardware_access") is not False or type(r.get("passed")) is not bool:raise ValueError("Synthetic results only")
    c=r["configuration"];seed=c["seed"]
    if c!=e.case(seed) or r["scenario"]!=f"explore_seed_{seed:08d}" or r["configuration_sha256"]!=e.stable_id(c):raise ValueError("Configuration mismatch")
    checks=r["checks"]
    if not isinstance(checks,dict) or any(type(v) is not bool for v in checks.values()) or (r["passed"] and (not checks or not all(checks.values()))) or (not r["passed"] and not r.get("error") and (not checks or all(checks.values()))):raise ValueError("Inconsistent checks")
    return c

def ingest(path,rows,revision,*,projects=PROJECTS):
    if not isinstance(revision,str) or len(revision)!=64 or any(x not in "0123456789abcdef" for x in revision):raise ValueError("Explicit revision fingerprint required")
    if not 1<=len(rows)<=1000 or not projects or not set(projects)<=set(PROJECTS):raise ValueError("Invalid scope")
    configs=[validate_row(r) for r in rows];ids=[signature(c) for c in configs]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate configurations")
    report_sha=digest({"revision":revision,"rows":rows})
    with db(path) as con:
        con.execute("INSERT OR IGNORE INTO reports VALUES(?,?,?,?)",(report_sha,revision,now(),len(rows)))
        for ident,c,r in zip(ids,configs,rows):
            con.execute("INSERT OR IGNORE INTO cases VALUES(?,?,?,?)",(ident,c["seed"],canonical(c),now()))
            for project in projects:con.execute("INSERT OR IGNORE INTO case_projects VALUES(?,?)",(ident,project))
            con.execute("INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?,?)",(ident,revision,report_sha,int(r["passed"]),canonical(r),now()))
    return report_sha

def status(path):
    with db(path) as con:
        counts={k:con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for k,table in (("configurations","cases"),("observations","outcomes"),("reports","reports"))}
        failed=[]
        # Preserve conflicts and old failed observations; later success isn't automatic closure.
        for sig,rev,evidence in con.execute("SELECT signature,revision,evidence FROM outcomes WHERE passed=0 ORDER BY signature,revision"):
            r=json.loads(evidence);f=e.assess([r])["failures"][0]
            actions={"protocol_rejection":"Review transport parser and response-source validation","quality_oracle":"Compare observation indices against independent oracle","combined_faults":"Review combined diagnostic conditions","sample_count":"Review missing-value accounting","extrema":"Review measurement bounds"}
            failed.append({**f,"signature":sig,"revision":rev,"suggestions":[actions.get(k,"Review failed assertion") for k in f["failed_checks"]] or ["Reproduce exception and inspect traceback"],"automatically_closed":False})
        projects={p:con.execute("SELECT count(*) FROM case_projects WHERE project=?",(p,)).fetchone()[0] for p in PROJECTS}
        return {**counts,"project_tags":projects,"project_scope":"Shared synthetic interface tests only; no external project code execution","failed_observations":sorted(failed,key=lambda f:(f["priority"],f["signature"],f["revision"])),"integrity":con.execute("PRAGMA quick_check").fetchone()[0]}

def next_cases(path,count=64):
    if type(count) is not int or not 1<=count<=256:raise ValueError("Bounded selection required")
    with db(path) as con:
        known={x[0] for x in con.execute("SELECT signature FROM cases")}
        existing=[json.loads(x[0]) for x in con.execute("SELECT config FROM cases")]
        used={c["seed"] for c in existing}
    used.update(e.SEEDS)
    # Prefer underrepresented mutation/boundary combinations among a bounded candidate pool.
    frequency={}
    for c in existing+[e.case(seed) for seed in e.SEEDS]:
        k=(c["mutation"],c["config"]["communication"],c["config"]["reference"])
        frequency[k]=frequency.get(k,0)+1
    start=max(used,default=127)+1
    candidates=[]
    end=min(2**32,start+count*8)
    while len(candidates)<count*4 and start<end:
        if start not in used:
            c=e.case(start)
            if signature(c) not in known:candidates.append(c)
        start+=1
    selected=[]
    while candidates and len(selected)<count:
        c=min(candidates,key=lambda x:(frequency.get((x["mutation"],x["config"]["communication"],x["config"]["reference"]),0),x["seed"]))
        candidates.remove(c);sig=signature(c)
        if sig in known:continue
        selected.append(c["seed"]);known.add(sig)
        k=(c["mutation"],c["config"]["communication"],c["config"]["reference"]);frequency[k]=frequency.get(k,0)+1
    return selected

def cycle(path,count=64):
    root=Path(__file__).resolve().parents[1];revision=local_regression.fingerprint(root)
    seeds=next_cases(path,count)
    rows=[]
    for seed in seeds:
        c=e.case(seed)
        try:r=e.run(seed)
        except Exception as exc:r={"scenario":f"explore_seed_{seed:08d}","kind":"simulation","hardware_access":False,"passed":False,"configuration":c,"configuration_sha256":e.stable_id(c),"checks":{},"error":type(exc).__name__+": "+str(exc)}
        rows.append(r)
    if not rows or revision!=local_regression.fingerprint(root):raise ValueError("No cases or source changed")
    report=ingest(path,rows,revision)
    return {"schema":"jodiag.development_cycle.v1","revision":revision,"report_sha256":report,"executed":len(rows),"passed":sum(r["passed"] for r in rows),"seeds":seeds,"store":status(path),"hardware_access":False}

def candidate_compare(before,after):
    a=test_report.validate(before);b=test_report.validate(after)
    if a["source_sha256"]==b["source_sha256"]:raise ValueError("Distinct source revisions required")
    r=test_report.compare(a,b)
    return {**r,"candidate_passed":b["passed"]==b["total"] and not r["regressions"] and not r["removed"],"promotion_performed":False,"unit_tests_independently_required":True}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--db",type=Path,required=True);p.add_argument("--count",type=int,default=64);p.add_argument("--status",action="store_true");p.add_argument("--compact",action="store_true");a=p.parse_args()
    r=status(a.db) if a.status else cycle(a.db,a.count)
    output={k:r[k] for k in ("schema","revision","report_sha256","executed","passed","hardware_access")} if a.compact and not a.status else r
    print(json.dumps(output,ensure_ascii=False,indent=2))
    return 0 if a.status or r["passed"]==r["executed"] else 1
if __name__=="__main__":raise SystemExit(main())
