"""Regression summaries for the synthetic guided scan workflow."""
from . import virtual_scan

CASES=(("clio_sim","normal","complete_simulation"),("zoe_sim","normal","complete_simulation"),
       ("clio_sim","missing","partial_simulation"),("zoe_sim","wrong_source","partial_simulation"),
       ("clio_sim","revision_mismatch","partial_simulation"),("zoe_sim","negative","partial_simulation"),
       ("zoe_sim","truncated","partial_simulation"),("clio_sim","close_failure","session_close_unconfirmed"),
       ("zoe_sim","cancelled","cancelled"),("zoe_sim","vin_conflict","vin_conflict"),
       ("clio_sim","low_voltage","discovery_blocked"))

def run(model,scenario,expected):
    r=virtual_scan.run(model,scenario)
    ok=r["status"]==expected and r["vehicle_requests_sent"]==0 and not r["hardware_access"]
    if scenario=="normal":
        ok=ok and r["reviewed_ecus"]==r["expected_ecus"] and r["identity"]["status"]=="synthetic_vin_read"
    if scenario=="close_failure":
        ok=ok and r["sessions_opened"]==[0,1] and r["sessions_closed"]==[0] and r["identity"]["vin"] is None
    else:ok=ok and r["sessions_opened"]==r["sessions_closed"]
    if scenario in ("missing","wrong_source","revision_mismatch","cancelled"):
        ok=ok and not any(x["ecu"]==virtual_scan.MODELS[model][1][1][0] and x["operation"] in ("faults","measurement") for x in r["simulated_operations"])
    if scenario in ("cancelled","vin_conflict","low_voltage"):
        ok=ok and r["identity"]["vin"] is None
    if scenario=="low_voltage":ok=ok and not r["simulated_operations"] and "0100" not in r["simulated_adapter_commands"]
    return {"scenario":"guided_scan_"+model+"_"+scenario,"kind":"simulation","hardware_access":False,
            "passed":bool(ok),"actual":r["status"],"expected":expected,"reviewed_ecus":r["reviewed_ecus"],
            "expected_ecus":r["expected_ecus"],"states":[x["state"] for x in r["ecu_results"]]}
def run_all():return [run(*x) for x in CASES]
