"""Small curated French/German exact-name glossary; no guessed translations."""
import unicodedata
from .knowledge import catalog

TERMS={
 "angle papillon":("Drosselklappenwinkel","throttle"),
 "angle pedale":("Pedalwinkel","throttle"),
 "regime moteur":("Motordrehzahl","throttle"),
 "regime moteur a1":("Motordrehzahl","throttle"),
 "pression collecteur admission":("Saugrohrdruck","air_path"),
 "capteur temperature eau":("Kühlmitteltemperatursensor","coolant"),
 "capteur temperature air":("Ansauglufttemperatursensor","intake_temp"),
 "capteur pression collecteur admission":("Saugrohrdrucksensor","air_path"),
 "fonction tension batterie":("Batteriespannungsfunktion","electrical"),
 "signal sonde amont":("Signal Regelsonde vor Kat","lambda"),
 "signal sonde aval":("Signal Monitorsonde hinter Kat","lambda"),
 "etat sonde amont a0":("Status Regelsonde","lambda"),
 "etat sonde aval a0":("Status Monitorsonde","lambda"),
 "chauf sonde amont":("Heizung Regelsonde","lambda"),
 "chauf sonde aval":("Heizung Monitorsonde","lambda"),
 "courant io d embrayage":("Kupplungsstellerstrom","transmission"),
 "changement de rapport en cours":("Gangwechsel läuft","transmission"),
 "misfiring tous cylindres":("Verbrennungsaussetzer alle Zylinder","ignition"),
 "temperature d air":("Ansauglufttemperatur","intake_temp"),
 "temperature d eau":("Kühlmitteltemperatur","coolant"),
 "tension batterie":("Batteriespannung","electrical"),
 "tension batterie apres relais":("Batteriespannung nach Relais","electrical"),
 "tension sonde lambda amont":("Spannung Regelsonde vor Kat","lambda"),
 "tension sonde lambda aval":("Spannung Monitorsonde hinter Kat","lambda"),
 "tension maximale sonde lambda amont":("Maximalspannung Regelsonde","lambda"),
 "tension maximale sonde lambda aval":("Maximalspannung Monitorsonde","lambda"),
 "vitesse vehicule":("Fahrzeuggeschwindigkeit",None),
 "consigne regime ralenti":("Leerlauf-Solldrehzahl","throttle"),
 "correction adaptative de richesse a1":("Adaptive Gemischkorrektur","fuel_control"),
 "correction de richesse moyenne":("Mittlere Gemischkorrektur","fuel_control"),
 "correction rapide de richesse a1":("Schnelle Gemischkorrektur","fuel_control"),
 "correction rapide de richesse":("Schnelle Gemischkorrektur","fuel_control"),
 "lambda objectif":("Lambda-Sollwert","fuel_control"),
 "mesure angle papillon":("Gemessener Drosselklappenwinkel","throttle"),
 "temps injection":("Einspritzzeit","fuel_supply"),
 "rco chauffage sonde amont":("Tastverhältnis Regelsondenheizung","lambda"),
 "rco chauffage sonde aval":("Tastverhältnis Monitorsondenheizung","lambda"),
 "regime moteur a2":("Motordrehzahl","throttle"),
 "regime moteur a5":("Motordrehzahl","throttle"),
 "temps de charge bobine":("Spulenladezeit","ignition"),
 "correction de cliquetis":("Klopfkorrektur","ignition"),
 "pression atmospherique":("Atmosphärischer Druck","air_path"),
 "temperature estimee catalyseur":("Geschätzte Katalysatortemperatur","lambda"),
 "tension sonde amont":("Spannung Regelsonde","lambda"),
 "tension sonde aval":("Spannung Monitorsonde","lambda"),
 "frequence d oscillation sonde amont":("Schwingfrequenz Regelsonde","lambda"),
 "controle adaptatif de la richesse":("Adaptive Gemischregelung","fuel_control"),
 "couple mesure":("Gemessenes Drehmoment",None),
 "panne memorisee circuit ouvert":("Gespeicherter Fehler: Leitungsunterbrechung",None),
 "panne memorisee court circuit au plus batterie":("Gespeicherter Fehler: Kurzschluss nach Batterieplus",None),
 "panne presente et memorisee - circuit ouvert":("Aktueller und gespeicherter Fehler: Leitungsunterbrechung",None),
 "panne presente et memorisee - cc masse":("Aktueller und gespeicherter Fehler: Masseschluss",None),
 "panne presente et memorisee - cc +bat":("Aktueller und gespeicherter Fehler: Kurzschluss nach Batterieplus",None),
 "panne presente et memorisee - signal incoherent":("Aktueller und gespeicherter Fehler: unplausibles Signal",None),

}
def normalize(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c)).split())

def annotate(name):
    hit=TERMS.get(normalize(name))
    return {"original":name,"german":hit[0] if hit else None,"topic":hit[1] if hit else None,
            "translation_status":"curated_exact_name" if hit else "untranslated"}

def review(decoded):
    rows=[];topics=set()
    for v in decoded["values"]:
        t=annotate(v["name"]);rows.append({**v,"terminology":t})
        if t["topic"]:topics.add(t["topic"])
    return {**decoded,"values":rows,"knowledge":[c for c in catalog() if c["id"] in topics],
            "note":"Candidate interpretation and glossary only; no verified ECU definition or fault verdict."}
