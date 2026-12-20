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

def _ingest(con,rows,revision,projects):
    if not isinstance(revision,str) or len(revision)!=64 or any(x not in "0123456789abcdef" for x in revision):raise ValueError("Explicit revision fingerprint required")
    if not 1<=len(rows)<=1000 or not projects or not set(projects)<=set(PROJECTS):raise ValueError("Invalid scope")
    configs=[validate_row(r) for r in rows];ids=[signature(c) for c in configs]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate configurations")
    report_sha=digest({"revision":revision,"rows":rows})
    con.execute("INSERT OR IGNORE INTO reports VALUES(?,?,?,?)",(report_sha,revision,now(),len(rows)))
    for ident,c,r in zip(ids,configs,rows):
        con.execute("INSERT OR IGNORE INTO cases VALUES(?,?,?,?)",(ident,c["seed"],canonical(c),now()))
        for project in projects:con.execute("INSERT OR IGNORE INTO case_projects VALUES(?,?)",(ident,project))
        con.execute("INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?,?)",(ident,revision,report_sha,int(r["passed"]),canonical(r),now()))
    return report_sha

def ingest(path,rows,revision,*,projects=PROJECTS):
    with db(path) as con:return _ingest(con,rows,revision,projects)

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

def _next_cases(con,count):
    if type(count) is not int or not 1<=count<=256:raise ValueError("Bounded selection required")
    existing=[json.loads(x[0]) for x in con.execute("SELECT config FROM cases")]
    known={signature(c) for c in existing}
    corpus={c["seed"]:c for c in existing}
    for seed in e.SEEDS:corpus.setdefault(seed,e.case(seed))
    used=set(corpus)
    frequency={}
    for c in corpus.values():
        k=(c["mutation"],c["config"]["communication"],c["config"]["reference"])
        frequency[k]=frequency.get(k,0)+1
    start=max(used,default=127)+1
    candidates=[]
    end=min(2**32,start+count*8)
    while len(candidates)<count*4 and start<end:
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

def next_cases(path,count=64):
    with db(path) as con:return _next_cases(con,count)

def _run_seed(seed):
    c=e.case(seed)
    try:return e.run(seed)
    except Exception as exc:return {"scenario":f"explore_seed_{seed:08d}","kind":"simulation","hardware_access":False,"passed":False,"configuration":c,"configuration_sha256":e.stable_id(c),"checks":{},"error":type(exc).__name__+": "+str(exc)}

def cycle(path,count=64,*,replay_limit=8):
    if type(replay_limit) is not int or not 0<=replay_limit<=32:raise ValueError("Bounded replay required")
    root=Path(__file__).resolve().parents[1];revision=local_regression.fingerprint(root)
    with db(path) as con:
        # Reserve the writer before selection; no second process can claim the same seeds.
        con.execute("BEGIN IMMEDIATE")
        seeds=_next_cases(con,count)
        # Recheck historical failures on this revision only if not already observed here.
        pending=[x[0] for x in con.execute("""SELECT DISTINCT c.seed FROM cases c JOIN outcomes o ON c.signature=o.signature
            WHERE o.passed=0 AND NOT EXISTS(SELECT 1 FROM outcomes n WHERE n.signature=c.signature AND n.revision=?)
            ORDER BY c.seed LIMIT ?""",(revision,replay_limit))]
        rows=[_run_seed(s) for s in seeds+pending]
        if len(seeds)!=count or revision!=local_regression.fingerprint(root):raise ValueError("Incomplete selection or source changed")
        report=_ingest(con,rows,revision,PROJECTS)
    return {"schema":"jodiag.development_cycle.v1","revision":revision,"report_sha256":report,"executed":len(rows),"passed":sum(r["passed"] for r in rows),"seeds":seeds,"replayed_seeds":pending,"store":status(path),"hardware_access":False}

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
