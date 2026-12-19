"""Evidence-based inspection suggestions from imported OBD observations."""
from .dtc_info import summarize
from .telemetry import obd_series
from .quality import inspect

def plan(transactions):
    if not transactions:raise ValueError("Load a real or recorded OBD dataset first")
    observed=summarize(transactions)
    checks=[]
    advertised={}
    failed=[];unsupported=[]
    for i,t in enumerate(transactions):
        if t["command"]=="0100":
            advertised={r["ecu"]:set(r.get("supported",[])) for r in t["records"] if r.get("status")=="ok" and "ecu" in r}
        if not t["records"]:failed.append(i);continue
        for r in t["records"]:
            if r.get("status")=="ok":continue
            if (t["command"].startswith("01") and r.get("status")=="negative_response" and r.get("nrc")=="12"
                and r.get("ecu") in advertised and t["command"][2:] not in advertised[r["ecu"]]):
                unsupported.append({"transaction":i,"ecu":r["ecu"],"command":t["command"]})
            elif i not in failed:failed.append(i)
    if unsupported:
        checks.append({"step":"Nicht unterstützte Abfrage","evidence":unsupported,"action":"Antwortendes Steuergerät bietet diese PID nicht an; kein Kommunikationsabbruch."})
    if failed:
        checks.append({"step":"Kommunikation prüfen","evidence":{"transaction_indices":failed},
                       "action":"Adapterverbindung, Protokoll und Versorgung nach Herstellerangaben prüfen; fehlende Antworten nicht als fehlerfrei werten."})
    if not observed:
        checks.append({"step":"Fehlercode-Abfrage fehlt","evidence":{},"action":"Vorhandene Aufzeichnung enthält keine Mode-03-Abfrage. Keine Aussage über Fehlerfreiheit."})
    for row in observed:
        for code in row.get("codes") or []:
            checks.append({"step":code["code"],"evidence":{"ecu":row["ecu"],"transaction":row["transaction"]},
                           "action":code["check"] or "Passende Herstellerdefinition und Steuergeräteversion prüfen."})
    missing=[]
    for s in obd_series(transactions):
        n=sum(r["kind"]=="missing" for r in inspect(s)["observations"])
        if n:missing.append({"channel":s.label,"missing":n})
    if missing:
        checks.append({"step":"Messwertlücken","evidence":missing,"action":"Aufzeichnung und Kommunikation prüfen; keine fehlenden Werte ergänzen."})
    if not checks:
        checks.append({"step":"Begrenzte OBD-Prüfung abgeschlossen","evidence":{"transactions":len(transactions)},
                       "action":"Keine Auffälligkeit in den ausgewerteten Abfragen. Weitere Steuergeräte und herstellerspezifische Fehler bleiben ungeprüft."})
    return {"scope":"Geladene OBD-Beobachtungen, keine vollständige Diagnose","checks":checks,
            "note":"Vorschläge sind keine Bauteilfreigabe. Keine Lösch-, Codier- oder Stellbefehle."}
