"""Small curated German glossary; never infer OEM definitions or failed parts."""
import re

# Independently worded descriptions; see README for reference links.
GLOSSARY = {
    "P0100": ("Luftmassenmessung: Störung im Stromkreis", "Stecker, Leitungen und Plausibilität des Signals prüfen."),
    "P0115": ("Kühlmitteltemperatur: Störung im Stromkreis", "Bei kaltem Motor Messwert mit Umgebungstemperatur vergleichen; Stromkreis prüfen."),
    "P0120": ("Drosselklappen-/Pedalpositionssensor A: Stromkreisstörung", "Versorgung, Masse und Signalverlauf anhand des Schaltplans prüfen."),
    "P0133": ("Lambdasonde Bank 1, Sensor 1: Signal reagiert zu langsam", "Abgasundichtigkeiten, Verkabelung und Signalverlauf prüfen."),
    "P0171": ("Gemisch Bank 1 zu mager", "Ansaugsystem, Kraftstoffversorgung und Gemischkorrektur prüfen."),
    "P0172": ("Gemisch Bank 1 zu fett", "Gemischkorrektur, Kraftstoffversorgung und Eingangssignale prüfen."),
    "P0300": ("Zufällige oder mehrere Verbrennungsaussetzer erkannt", "Aussetzerzähler, Zündung, Kraftstoffversorgung und Kompression prüfen."),
    "P0301": ("Verbrennungsaussetzer Zylinder 1 erkannt", "Zündanlage, Einspritzung und Kompression des betroffenen Zylinders prüfen."),
    "P0302": ("Verbrennungsaussetzer Zylinder 2 erkannt", "Zündanlage, Einspritzung und Kompression des betroffenen Zylinders prüfen."),
    "P0420": ("Katalysator Bank 1: Wirkungsgrad unter Grenzwert", "Zuerst Gemischfehler, Aussetzer, Abgasleck und Sensorsignale prüfen."),
    "P0562": ("Systemspannung zu niedrig", "Batteriespannung, Versorgung und Masse unter geeigneten Bedingungen messen."),
    "U0100": ("Kommunikation mit Motor-/Antriebssteuergerät verloren", "Versorgung und Netzwerk nach fahrzeugspezifischem Schaltplan prüfen."),
    "P0106": ("Saugrohrdruck / Atmosphärendruck: Bereich oder Funktion unplausibel", "Drucksignal mit Betriebszustand und Referenzdruck vergleichen."),
    "P0108": ("Saugrohrdrucksensor: Eingangssignal zu hoch", "Signal, Versorgung und Masse nach Schaltplan prüfen."),
    "P0116": ("Kühlmitteltemperatur: Bereich oder Funktion unplausibel", "Temperaturverlauf mit tatsächlicher Motortemperatur vergleichen."),
    "P0117": ("Kühlmitteltemperatursensor: Eingangssignal zu niedrig", "Stromkreis auf Kurzschluss und Signalplausibilität prüfen."),
    "P0118": ("Kühlmitteltemperatursensor: Eingangssignal zu hoch", "Stromkreis auf Unterbrechung und Signalplausibilität prüfen."),
    "P0121": ("Drosselklappen-/Pedalpositionssensor A: Bereich oder Funktion unplausibel", "Signalverlauf und Korrelation der Positionssignale prüfen."),
    "P0122": ("Drosselklappen-/Pedalpositionssensor A: Eingangssignal zu niedrig", "Versorgung und Signalstromkreis prüfen."),
    "P0123": ("Drosselklappen-/Pedalpositionssensor A: Eingangssignal zu hoch", "Versorgung und Signalstromkreis prüfen."),
    "P0130": ("Lambdasonde Bank 1, Sensor 1: Stromkreisstörung", "Leitungen und Signal nach Herstellervorgabe prüfen."),
    "P0131": ("Lambdasonde Bank 1, Sensor 1: Signalspannung zu niedrig", "Signal, Gemischzustand und Stromkreis prüfen."),
    "P0132": ("Lambdasonde Bank 1, Sensor 1: Signalspannung zu hoch", "Signal, Gemischzustand und Stromkreis prüfen."),
    "P0563": ("Systemspannung zu hoch", "Bordnetzspannung und Laderegelung nach Herstellervorgabe prüfen."),
    "P0101": ("Luftmassenmessung: Bereich/Funktion unplausibel", "Luftweg und Messsignal unter vergleichbaren Betriebsbedingungen prüfen."),
    "P0102": ("Luftmassensensor: Signal zu niedrig", "Versorgung, Masse und Signal prüfen."),
    "P0103": ("Luftmassensensor: Signal zu hoch", "Signalstromkreis und Plausibilität prüfen."),
    "P0110": ("Ansauglufttemperatursensor: Stromkreisstörung", "Temperaturwert und Stromkreis prüfen."),
    "P0113": ("Ansauglufttemperatursensor: Signal zu hoch", "Sensorstromkreis nach Schaltplan prüfen."),
    "P0200": ("Einspritzventil-Stromkreis: Störung", "Versorgung und Ansteuerung nach Herstellervorgabe prüfen."),
    "P0201": ("Einspritzventil Zylinder 1: Stromkreisstörung", "Leitung und elektrische Ansteuerung prüfen."),
    "P0202": ("Einspritzventil Zylinder 2: Stromkreisstörung", "Leitung und elektrische Ansteuerung prüfen."),
    "P0203": ("Einspritzventil Zylinder 3: Stromkreisstörung", "Leitung und elektrische Ansteuerung prüfen."),
    "P0204": ("Einspritzventil Zylinder 4: Stromkreisstörung", "Leitung und elektrische Ansteuerung prüfen."),
    "P0230": ("Kraftstoffpumpe: Primärstromkreis gestört", "Versorgung und Steuerstromkreis nach Schaltplan prüfen."),
    "P0234": ("Ladedruck zu hoch", "Soll-/Ist-Druck und Ladedruckregelung vergleichen."),
    "P0243": ("Ladedruckregelventil A: Stromkreisstörung", "Elektrische Ansteuerung und Regelmechanik prüfen."),
    "P0299": ("Ladedruck zu niedrig", "Luftstrecke auf Undichtigkeiten und Regelabweichungen prüfen."),
    "P0325": ("Klopfsensor 1: Stromkreisstörung", "Stecker, Leitung und Einbaubedingungen prüfen."),
    "P0335": ("Kurbelwellenpositionssensor A: Stromkreisstörung", "Signal, Leitungen und Geberrad prüfen."),
    "P0340": ("Nockenwellenpositionssensor A: Stromkreisstörung", "Signal, Versorgung und Synchronisation prüfen."),
    "P0400": ("Abgasrückführung: Durchflussstörung", "Soll-/Ist-Verhalten und Gaswege prüfen."),
    "P0401": ("Abgasrückführung: Durchfluss zu gering", "Gaswege und Regelverhalten prüfen."),
    "P0402": ("Abgasrückführung: Durchfluss zu hoch", "Ventilstellung und Rückmeldung prüfen."),
    "P0404": ("Abgasrückführung: Bereich/Funktion unplausibel", "Stellungsrückmeldung mit Sollwert vergleichen."),
    "P0410": ("Sekundärluftsystem: Störung", "Luftversorgung und Ansteuerung prüfen."),
    "P0440": ("Kraftstoffdampf-Rückhaltesystem: Störung", "System nach Herstellervorgabe auf Funktion prüfen."),
    "P0442": ("Kraftstoffdampf-Rückhaltesystem: kleines Leck erkannt", "Dichtheit nach Herstellervorgabe prüfen."),
    "P0443": ("Tankentlüftungsventil: Stromkreisstörung", "Versorgung und Ansteuerung prüfen."),
    "P0455": ("Kraftstoffdampf-Rückhaltesystem: großes Leck erkannt", "Dichtheit und Verschlüsse prüfen."),
    "P0456": ("Kraftstoffdampf-Rückhaltesystem: sehr kleines Leck erkannt", "Dichtheit nach Herstellervorgabe prüfen."),
    "P0700": ("Getriebesteuerung meldet Störung", "Fehlerspeicher des Getriebesteuergeräts separat auslesen."),
    "P0715": ("Getriebeeingangs-/Turbinendrehzahlsensor: Stromkreisstörung", "Drehzahlsignal und Leitungen prüfen."),
    "P0720": ("Getriebeausgangsdrehzahlsensor: Stromkreisstörung", "Signal und Anschluss prüfen."),
    "P0730": ("Getriebeübersetzung unplausibel", "Ein- und Ausgangsdrehzahl sowie Sollgang vergleichen."),
    "P0740": ("Wandlerüberbrückungskupplung: Stromkreisstörung", "Ansteuerung und Fehlerdaten des Getriebes prüfen."),
    "P0750": ("Schaltmagnetventil A: Störung", "Elektrischen Stromkreis und Getriebediagnose prüfen."),
    "P0755": ("Schaltmagnetventil B: Störung", "Elektrischen Stromkreis und Getriebediagnose prüfen."),
}
def explain(code):
    if not isinstance(code,str) or not re.fullmatch(r"[PCBU][0-3][0-9A-F]{3}",code):
        raise ValueError("Invalid DTC")
    item=GLOSSARY.get(code)
    return {"code":code,"known":item is not None,
            "meaning":item[0] if item else "Definition nicht hinterlegt; passende Fahrzeugdatenbank erforderlich.",
            "check":item[1] if item else None,
            "note":"Fehlercode ist kein Nachweis eines defekten Bauteils."}

def summarize(transactions):
    rows=[]
    for i,tx in enumerate(transactions):
        if tx["command"] != "03": continue
        for r in tx["records"]:
            row={"transaction":i,"ecu":r.get("ecu"),"status":r["status"]}
            if r["status"]=="ok" and "codes" in r:
                row["codes"]=[explain(c) for c in r["codes"]]
            else:
                row["codes"]=None
            rows.append(row)
    return rows
