# Clio: KWP2000-Langzeitlogger (Standkandidat)
Stand: 2026-12-23. Die reale vorherige Warmlaufmessung mit dem bisherigen
begrenzten Logger enthielt 73 erfolgreiche Abfragen, 98 positive und 48
negative Einzelantworten in 45,86 s. Das neue Modul wurde noch nicht
physisch geprüft. Zieladresse 7A oder 6E muss bewusst ausgewählt werden.
Die Adressen sind beobachtete Antwortquellen, keine bestätigten ECU-Namen.

Start: vorhandener Desktop-Fahrtlogger, Button "Clio / KWP2000 Langzeitmessung (Stand)".
Demo ist voreingestellt. Für reale Messungen COM-Port des nachgewiesenen
vLinker FS r2/MIC3322 V2.3.04 auswählen, 115200 baud fest. Je eine Sitzung
und eine Zieladresse; frische physische PID-Entdeckung pro Sitzung.
Die bisherigen generischen KWP-Funktionen und Decoder bleiben erhalten.
Kein automatischer Steuergerätewechsel, kein Scan, keine Schreibdienste.

- Maximal 300 s Messzeit oder 600 Fahrzeugabfragen, zusätzlich begrenzte
  Einrichtung/Beendigung; laufende Abfrage kann bis zu 3 s dauern (Entdeckung
  bis zu 8 s). Mindestpause 300 ms nach jeder Antwort. Kein Nachholburst.
- Sollintervalle 1,5 s für Drehzahl/Geschwindigkeit, 3–6 s für Last,
  Druck, Drossel, Zündwinkel, Lambda und Kurzzeitkorrektur; 8–30 s für
  Temperatur, Status und Langzeitkorrektur. Nicht garantierte Istintervalle.
  Nur lokal dekodierbare und frisch angekündigte PIDs. Keine Vermutung
  über weitere ECU-Daten.
- NRC 12/31 eines eindeutig adressierten, nicht für die Geschwindigkeitsprüfung
  benötigten Kanals: diesen Kanal deaktivieren, nicht wiederholen. Andere
  Kommunikations-/Formatfehler: Sitzung beenden, keine Wiederverbindung.
- Geschwindigkeit muss unterstützt sein und wird zuerst abgefragt.
  Eine von null abweichende Geschwindigkeit beendet den Logger. Das ist
  keine Sicherheitsverriegelung und kein Ersatz für die Standbestätigung.
- Rohantworten, Start-/Antwortzeit, Sollzeit, Verspätung, ausgelassene Slots,
  Status und Abschluss werden getrennt gespeichert. Lokale Dateien im
  bestehenden private/drive-recordings-Verzeichnis; kein Cloud-Upload.
  Fehlende Werte bleiben fehlend. Diagramme nutzen echte relative Zeiten.
- Kein Straßenbetrieb mit diesem Kandidaten. Zunächst Stationärtest im
  Freien, gesichertes Fahrzeug, keine anderen Diagnosesitzungen; später
  separate Hardware-/Fahrqualifikation. Keine reale Messung per
  Entwicklungs- oder CI-Test.

CLI-Demo:
    python -m jodiag.kwp_long_logger demo --target 7A --seconds 60
