"""Small curated, source-scoped diagnostic knowledge catalog, offline only."""
from copy import deepcopy
from .knowledge_systems import CARDS as SYSTEM_CARDS

CARDS=(
 {"id":"lambda","title":"Lambdasonden und Katalysator","pids":["0114","0115","0103","0113"],"scope":"Zirkondioxid-Sprungsonden; Ottomotor",
  "normal":"Vor Kat wechselnd, hinter Kat meist stärker gedämpft. Richtwert vorn 0,1–0,9 V bei warmem System; kein universeller Nachkat-Sollwert.",
  "conditions":["Sondentyp und Einbauposition bestätigt","Betriebswarm, aktive Gemischregelung","Stabile geeignete Last und Drehzahl","Oszilloskop für Schaltzeit und Frequenz"],
  "checks":["Regelstatus und Sensorbestückung lesen","Spannungsverläufe getrennt vergleichen","Bei Auffälligkeit Heizung, Leitungen, Abgasleck und Gemischbildung prüfen"],
  "sources":["https://www.hella.com/techworld/de/technik/sensoren-und-aktuatoren/lambdasonde-pruefen/"]},
 {"id":"fuel_control","title":"Gemischregelung","pids":["0103","0106","0107"],"scope":"Generische OBD-Gemischkorrektur Bank 1",
  "normal":"Positive Korrektur bedeutet Kraftstoffzugabe, negative Rücknahme. Null im offenen Regelkreis belegt keine korrekte Gemischbildung.",
  "conditions":["Regelstatus bekannt","Betriebswarm","Last, Drehzahl und Kraftstoffart dokumentiert","Herstellerspezifische Grenzen bekannt"],
  "checks":["Kurz- und Langzeitkorrektur im Kontext vergleichen","Bei Abweichungen Ansaugsystem, Kraftstoffversorgung und Sensorik prüfen"],
  "sources":["https://www.dashlogic.com/docs/technical/obdii_pids"]},
 {"id":"coolant","title":"Kühlmitteltemperatur","pids":["0105"],"scope":"NTC-Sensor, falls Bauart bestätigt",
  "normal":"Beim Warmlauf steigt die Kühlmitteltemperatur; beim NTC sinkt der Widerstand mit steigender Temperatur.",
  "conditions":["Kaltstart oder definierter Warmlauf","Motor- und Thermostatspezifikation bekannt"],
  "checks":["Nach ausreichend langer Abkühlung mit Umgebung und Ansaugluft vergleichen","Verlauf beobachten","Stecker, Leitungen und Widerstand nach Herstellerkennlinie prüfen"],
  "sources":["https://www.hella.com/techworld/de/technik/sensoren-und-aktuatoren/kuehlmitteltemperatursensor-pruefen/"]},
 {"id":"intake_temp","title":"Ansauglufttemperatur","pids":["010F"],"scope":"NTC-Sensor, falls Bauart bestätigt",
  "normal":"Sensorwiderstand nimmt bei höherer Temperatur ab; Ansaugluft kann durch Motorwärme deutlich wärmer als die Umgebung sein.",
  "conditions":["Wärmeeinfluss und Betriebszustand beachten","Herstellerkennlinie bekannt"],
  "checks":["Kaltvergleich","Steckverbindung und Leitungen prüfen","Widerstand mit passender Temperaturkennlinie vergleichen"],
  "sources":["https://www.hella.com/techworld/de/technik/sensoren-und-aktuatoren/ansauglufttemperatursensor/"]},
)
def catalog():
    return deepcopy(list(CARDS+SYSTEM_CARDS))

def relevant(transactions):
    commands={t["command"] for t in transactions}
    return [c for c in catalog() if commands.intersection(c["pids"])]

def context(transactions,ecu):
    # All observations are session-wide and asynchronous, not simultaneous snapshots.
    fuels=[];maps=[]
    for i,t in enumerate(transactions):
        for r in t["records"]:
            if r.get("ecu")!=ecu or r.get("status")!="ok":continue
            base={"transaction":i,"elapsed_s":t.get("elapsed_s")}
            if t["command"]=="0103" and "fuel_systems" in r:
                fuels.append({**base,"systems":r["fuel_systems"]})
            if t["command"]=="0113" and "sensor_locations" in r:
                maps.append({**base,"locations":r["sensor_locations"]})
    states={f["systems"][0]["state"] for f in fuels if f["systems"]}
    return {"fuel_system_1_states":sorted(states),"fuel_system_observations":fuels,
            "sensor_map_observations":maps,
            "closed_loop_observed":True if states.intersection({"closed_loop","closed_loop_sensor_fault"}) else False if states and states<={"open_loop_not_ready","open_loop_operating_conditions","open_loop_fault"} else None,
            "normal_closed_loop_observed":True if "closed_loop" in states else False if states and states<={"open_loop_not_ready","open_loop_operating_conditions","open_loop_fault","closed_loop_sensor_fault"} else None,
            "scope":"Recorded observations only, not synchronized with other PIDs; no automatic sensor-role or component verdict."}
