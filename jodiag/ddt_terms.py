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
