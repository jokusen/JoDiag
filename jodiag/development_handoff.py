"""Source-only handoff contract for a future managed project worker.

The owner retains a trusted plan; the sandbox sees synthetic seeds only.
Neither a plan nor a matching receipt is host authorization or evidence of
containment. Import must follow independent launch/cleanup verification.
"""
import re
from pathlib import Path
from . import development_store as d, local_regression, exploration_lab as e

PROFILE="jodiag-offline-development-v1"
SCHEMA="josystem.offline-handoff.v1"
MAX_CASES=64
CHECKS={"sample_count","extrema","quality_oracle","combined_faults","protocol_rejection"}
def hexstr(s,n):return type(s) is str and re.fullmatch(f"[0-9a-f]{{{n}}}",s) is not None
def revision():return local_regression.fingerprint(Path(__file__).resolve().parents[1])
def state(con):
    return d.digest([list(x) for x in con.execute("SELECT report_sha,revision,case_count FROM reports ORDER BY report_sha")])
def validate_plan(p):
    if (type(p) is not dict or set(p)!={"schema","profile","request","revision","state","seeds"} or p["schema"]!=SCHEMA
            or p["profile"]!=PROFILE or not hexstr(p["request"],32) or not hexstr(p["revision"],64) or not hexstr(p["state"],64)
            or type(p["seeds"]) is not list or not 1<=len(p["seeds"])<=MAX_CASES
            or any(type(s) is not int or not 128<=s<2**32 for s in p["seeds"]) or len(set(p["seeds"]))!=len(p["seeds"])):
        raise ValueError("Invalid handoff scope")
    return p
def prepare(path,request,count=MAX_CASES):
    if not hexstr(request,32) or type(count) is not int or not 1<=count<=MAX_CASES:raise ValueError("Invalid request")
    with d.db(path) as con:
        con.execute("BEGIN IMMEDIATE")
        seeds=d._next_cases(con,count)
        if len(seeds)!=count:raise ValueError("Incomplete selection")
        return validate_plan(dict(schema=SCHEMA,profile=PROFILE,request=request,revision=revision(),state=state(con),seeds=seeds))
def execute(plan):
    p=validate_plan(plan)
    if revision()!=p["revision"]:raise ValueError("Source mismatch")
    rows=[d._run_seed(s) for s in p["seeds"]]
    if revision()!=p["revision"]:raise ValueError("Source changed")
    return {"schema":SCHEMA,"plan_sha256":d.digest(p),"request":p["request"],"revision":p["revision"],"rows":rows,"kind":"simulation","hardware_access":False}
def validate_receipt(plan,r):
    p=validate_plan(plan)
    if (type(r) is not dict or set(r)!={"schema","plan_sha256","request","revision","rows","kind","hardware_access"}
        or r["schema"]!=SCHEMA or r["plan_sha256"]!=d.digest(p) or r["request"]!=p["request"] or r["revision"]!=p["revision"]
        or r["kind"]!="simulation" or r["hardware_access"] is not False or type(r["rows"]) is not list or len(r["rows"])!=len(p["seeds"])):
        raise ValueError("Receipt scope mismatch")
    for seed,row in zip(p["seeds"],r["rows"]):
        c=d.validate_row(row)
        if c["seed"]!=seed or (not row.get("error") and set(row["checks"])!=CHECKS):
            raise ValueError("Receipt case mismatch")
        if row.get("error") and (row["passed"] or row["checks"] or type(row["error"]) is not str or len(row["error"])>4096):
            raise ValueError("Receipt exception mismatch")
        if set(row)-{"scenario","kind","hardware_access","passed","configuration","configuration_sha256","checks","error"}:
            raise ValueError("Unexpected receipt fields")
    return r
def import_fixture(path,plan,receipt):
    """Atomic local fixture import only; not a managed-worker admission API.

    Stale plans are rejected after any other evidence import. The existing
    owner must additionally bind the durable job and independent cleanup
    before invoking an equivalent production adapter.
    """
    p=validate_plan(plan);r=validate_receipt(p,receipt)
    if revision()!=p["revision"]:raise ValueError("Source mismatch")
    with d.db(path) as con:
        con.execute("BEGIN IMMEDIATE")
        if state(con)!=p["state"] or d._next_cases(con,len(p["seeds"]))!=p["seeds"]:
            raise ValueError("Stale selection")
        sha=d._ingest(con,r["rows"],p["revision"],d.PROJECTS)
    return {"report_sha256":sha,"executed":len(r["rows"]),"passed":sum(x["passed"] for x in r["rows"]),"authority_issued":False}
