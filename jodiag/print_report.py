"""Self-contained local printable HTML for existing private OBD reports."""
from html import escape
from pathlib import Path

def render(report):
    if report.get("schema")!="jodiag.report.v1":raise ValueError("Unknown report format")
    def e(v):return escape(str(v),quote=True)
    def table(headers,rows):
        return "<table><thead><tr>"+ "".join("<th>"+e(h)+"</th>" for h in headers)+"</tr></thead><tbody>"+ "".join("<tr>"+"".join("<td>"+e(v)+"</td>" for v in r)+"</tr>" for r in rows)+"</tbody></table>"
    codes=[]
    for row in report["dtc_observations"]:
        if row.get("codes") is None:
            codes.append((row.get("ecu") or "unbekannt",row["status"],"Keine auswertbare Antwort",""))
        elif not row["codes"]:
            codes.append((row.get("ecu") or "unbekannt",row["status"],"Keine gespeicherten Codes in dieser Antwort",""))
        else:
            codes.extend((row.get("ecu") or "unbekannt",c["code"],c["meaning"],c.get("check") or "Definition prüfen") for c in row["codes"])
    stats=[(r["channel"],r["unit"],r["samples"],r["missing"],r["min"],r["max"],round(r["mean"],4) if r["mean"] is not None else None) for r in report["measurements"]]
    return ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>JoDiag Diagnosebericht</title>'
            '<style>body{font:14px system-ui,sans-serif;color:#20242a;max-width:900px;margin:32px auto;padding:0 12px}h1{font-size:26px}h2{font-size:18px;margin-top:24px}table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border:1px solid #bbb;padding:7px;text-align:left;overflow-wrap:anywhere}th{background:#e8eef2}tr{break-inside:avoid}thead{display:table-header-group}@page{size:A4;margin:16mm}@media print{body{margin:0;padding:0}}</style></head><body>'
            '<h1>JoDiag | Diagnosebericht</h1><p><strong>Fahrzeug:</strong> '+e(report["vehicle"]["name"])+'<br><strong>Erstellt (UTC):</strong> '+e(report["created_utc"])+'<br><strong>Quelle:</strong> '+e(report["source"])+'</p>'
            '<p>Manuell zugeordnet. Nur gespeicherte Beobachtungen, kein vollständiger Steuergeräte-Scan.</p>'
            '<h2>Fehlercode-Beobachtungen</h2>'+ (table(("Steuergerät","Code / Status","Bedeutung","Prüfansatz"),codes) if codes else "<p>Keine Fehlercodeabfrage im Bericht.</p>")+
            '<h2>Messwertstatistik</h2>'+ (table(("Kanal","Einheit","Werte","Fehlend","Minimum","Maximum","Mittelwert"),stats) if stats else "<p>Keine numerischen Messwerte.</p>")+
            '<p>Ein Fehlercode ist kein Nachweis eines defekten Bauteils. Keine Aussage über die Betriebssicherheit.</p></body></html>')

def save_html(path,report):
    p=Path(path)
    if p.suffix.lower()!=".html":raise ValueError("Use .html")
    html=render(report)
    with p.open("x",encoding="utf-8") as f:f.write(html)
    return p
