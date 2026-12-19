"""Private, explicitly associated diagnostic reports. No automatic uploads."""
import json
from datetime import datetime, timezone
from pathlib import Path
from .fleet import validate
from .dtc_info import summarize
from .telemetry import obd_series
from . import __version__

def build(vehicle, transactions, source):
    validate({"schema":"jodiag.fleet.v1","vehicles":[vehicle]})
    if not isinstance(transactions,list) or not transactions or len(transactions)>10000:
        raise ValueError("No valid diagnostic transactions")
    if source not in ("can_import","kwp_import","live_recording"):
        raise ValueError("Unknown report source")
    series=obd_series(transactions)
    stats=[]
    for s in series:
        values=[v for _,v in s.points if v is not None]
        stats.append({"channel":s.label,"unit":s.unit,"axis":s.axis,
                      "samples":len(values),"missing":len(s.points)-len(values),
                      "min":min(values) if values else None,"max":max(values) if values else None,"mean":sum(values)/len(values) if values else None})
    return {"schema":"jodiag.report.v1","created_utc":datetime.now(timezone.utc).isoformat(),
            "software_version":__version__,"vehicle":{"id":vehicle["id"],"name":vehicle["name"]},
            "association":"manually confirmed; not ECU-verified","source":source,
            "dtc_observations":summarize(transactions),"measurements":stats,
            "transactions":transactions,
            "scope":"Only imported or recorded transactions; not a full ECU scan."}

def save(path, report):
    p=Path(path)
    if p.suffix.lower()!=".json":
        raise ValueError("Report requires .json")
    payload=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if len(payload.encode("utf-8"))>32*1024*1024:
        raise ValueError("Report too large")
    with p.open("x",encoding="utf-8") as f:
        f.write(payload)
    return p
