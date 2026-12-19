"""Synthetic regression scenarios for scoped knowledge retrieval."""
from tempfile import TemporaryDirectory
from pathlib import Path
from . import knowledge_store as k

SCOPE={"manufacturer":"Synthetic","variant":"A","ecu":"ECU","revision":"1"}
def fixture(kind="manufacturer_reference"):
    return k.entry("synthetic-card",kind,"Synthetic sensor",k.scope_exact(SCOPE),"Synthetic observation",
                   ["Conditions"],["Review"],[k.source_url("https://example.invalid/synthetic","section 1","Synthetic fixture")],["sensor"])
def run_all():
    d=k.append({"schema":k.SCHEMA,"entries":[]},fixture())
    exact=k.search(d,"sensor",kind="recorded",scope=SCOPE)
    mismatch=k.search(d,"sensor",kind="recorded",scope={**SCOPE,"revision":"2"})
    reviewed=k.revise(d,"synthetic-card",status="reviewed_reference",note="Synthetic review")
    withdrawn=k.revise(reviewed,"synthetic-card",status="withdrawn",note="Synthetic withdrawal")
    sim=k.append({"schema":k.SCHEMA,"entries":[]},fixture("simulation"))
    with TemporaryDirectory() as td:
        p=Path(td)/"test.txt";p.write_text("synthetic")
        src=k.source_file(p,"section 1","Synthetic fixture")
        same=k.check_document(src,p)["sha256_matches"]
        p.write_text("changed")
        changed=not k.check_document(src,p)["sha256_matches"]
        q=k.save(Path(td)/"index.json",reviewed)
        roundtrip=k.load(q)==reviewed
    cases={
        "scope":len(exact["matches"])==1 and not mismatch["matches"],
        "provenance":not k.search(sim,"sensor",kind="recorded",scope=SCOPE)["matches"] and len(k.search(sim,"sensor",kind="simulation",scope=SCOPE)["matches"])==1,
        "review_chain":len(reviewed["entries"])==2 and k.search(reviewed,"sensor",kind="recorded",scope=SCOPE)["matches"][0]["revision"]==2,
        "withdrawn":not k.search(withdrawn,"sensor",kind="recorded",scope=SCOPE)["matches"],
        "source_changed":same and changed,
        "roundtrip":roundtrip,
        "general_opt_in":not k.search(k.seed(),"Batterie",kind="recorded")["matches"] and bool(k.search(k.seed(),"Batterie",kind="recorded",include_general=True)["matches"]),
    }
    return [{"scenario":"knowledge_index_"+n,"kind":"simulation","hardware_access":False,"passed":bool(ok)} for n,ok in cases.items()]
