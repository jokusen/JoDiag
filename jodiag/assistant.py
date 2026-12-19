"""Evidence-based inspection suggestions from imported OBD observations."""
from .dtc_info import summarize
from .telemetry import obd_series
from .quality import inspect

def plan(transactions):
    if not transactions:raise ValueError("Load a real or recorded OBD dataset first")
    observed=summarize(transactions)
    checks=[]
    failed=[i for i,t in enumerate(transactions) if not t["records"] or any(r.get("status")!="ok" for r in t["records"])]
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
