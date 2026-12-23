# JoDiag – technische Referenzen und Wiederverwendung
Stand: 23.12.2026

Ziel: vorhandene Diagnosewerkzeuge, Datenmodelle und Tests weiterverwenden,
statt eine zweite Diagnoseanwendung oder ungesicherte Fahrzeugkommunikation
zu bauen. Externe Programme sind Referenzen, keine Fahrfreigabe. Keine
Software oder ECU-Datenbank automatisch herunterladen oder ausführen.

## Recherche

| Quelle | Nutzen | Entscheidung |
|---|---|---|
| https://github.com/cedricp/ddt4all | XML/JSON-ECU-Definitionen, KWP/ISO8-Logik, Datenfelder, Anzeige | Vorhandenen JoDiag-DDT-Importer erweitern; keine komplette zweite GUI übernehmen. GPL-3.0-or-later; getrennte Rechte für ECU-Dateien. J2534-Pfad unterstützt laut README keine K-Line. |
| https://gitlab.com/py_ren/pyren | Renault CLIP/DDT, Demo, Dumps, CSV und Identitätsprüfung | Bestehende lokale PyRen-Referenz und Definitionen offline nutzen; Datenbanken nicht Bestandteil der freien Anwendung. |
| https://github.com/petrikvs/pyren | Python-3-Weiterentwicklung | Referenz für unabhängige Renault-Auswertung, vor Installation Lizenz/Revision prüfen. |
| https://github.com/Ircama/ELM327-emulator | Unabhängige ELM-/K-Line-Simulation mit Fehlerfällen und virtuellen Schnittstellen | Nächster externer Integrationstest über isoliertes virtuelles Terminal; JoDiag-Simulator behalten. Kein Adapter am Fahrzeug. |
| https://freediag.sourceforge.io/ | ISO9141/14230, SAE J1979 und weitere ältere Protokolle | Referenz für K-Line-Timing und Protokolltest; nicht ungeprüft mit FS-USB verbinden. |
| https://github.com/autodiag2/autodiag | Markenübergreifende OBD-/UDS-Architektur | Spätere Architekturprüfung; keine KWP-Kompatibilität aus Projektbeschreibung ableiten. |
| https://pyserial.readthedocs.io/en/stable/tools.html | USB VID/PID/Seriennummer ohne Portöffnung | Bestehendes pySerial beibehalten; Kandidatenauswahl statt serieller Auto-Scan. |
| https://www.vgatemall.com/products-detail/i-19/ | FS USB, Treiber und Kabelrevisionen | Vorhandene Hardware weiterverwenden. Keine unbestätigte Firmwareaktualisierung. |
| https://ftdichip.com/Support/Knowledgebase/settingacustomdefaultlaten.htm | USB-Latenz und Treibereinstellungen | FTDI rät von 1 ms generell ab; erst Istwert lesen, dann ggf. separat vergleichen. |

## Vorhandener JoDiag-Bestand

DDT-XML-Katalog und Decoder (ddt_offline), Adressprüfung (ddt_address),
Quellenvergleich (ddt_compare), Projektinventur (project_inventory),
Identitätsprüfung (manufacturer_workbench, renault_reads), ELM-Transport
(elm_probe, live_run), KWP-Standlogger, gemeinsame Telemetrie und
Archiv/Synchronisierung existieren bereits. Keine parallele Implementierung.

Die vorhandene lokale DDT2000-Datei auf dem Laptop wurde mit diesen
Modulen erneut offline geprüft, ohne Rohdefinitionen zu exportieren:
genau eine 5NR-XML-Kandidatin für X65 und Adresse 7A; 11 unterstützte
feste Antwortblöcke, davon 10 mit mehr als einem dekodierbaren Feld,
bis zu 37 unterstützte Felder in einer Antwortdefinition.
Nicht alle Felder oder Layoutvarianten werden vom konservativen Decoder
unterstützt. Diese Zählung belegt weder reale Werte noch eine erreichbare
Messrate. Die bisherigen STD_A-Abgleiche ergaben keinen exakten Treffer
der Softwareversion in beiden untersuchten lokalen DDT-Indizes
(siehe HARDWARE_VALIDATION.md). Keine neue ECU-Abfrage, kein Live-OEM-Test,
kein automatischer Wechsel zu einer nicht passenden Definition.
Unklare Nutzungsrechte: Originaldatenbanken bleiben lokal, nur eigene
Importer, synthetische Testdaten und zusammengefasste Erkenntnisse ins Repo.

## Erste Umsetzung

adapter_discovery.inventory/select: Betriebssysteminventur, ausschließlich
beobachtete USB-Kennung 0403:6015 als Clio-Kandidat. Optional explizite
Seriennummer; keine Auswahl bei Mehrdeutigkeit. Andere Ports bleiben
manuell auswählbar. Kein USB-Gerät allein aufgrund seiner FTDI-Kennung
als vLinker authentifizieren. Die vorhandene Adapter-/Firmwareprüfung
vor dem KWP-Setup bleibt unverändert. Kein automatischer Portstart.
Das Langzeitfenster schlägt bei genau einem Kandidaten den Port vor;
Demo bleibt Standard, ECU und Standbestätigung bleiben explizit.

Die vorhandene KWP-Erfassung protokolliert geprüfte Verbindungsschritte:
opening, adapter_check, setup, discovery, recording, closing, finished.
Closing wird nach dem ATPC-Versuch protokolliert, damit ein vorheriger
Log-Schreibfehler die Aufräumanfrage nicht verhindert. Resultat und
close_confirmed bleiben maßgeblich; ein abgebrochener USB-Transport
ist kein bestätigter ECU-Sitzungsabschluss. Keine Wiederanlauf- oder
Retry-Schleife; gemeinsame Zustandsmaschine für alle übrigen
Transportarten und OEM-Funktionen noch nicht integriert.
Keine Änderung an Timing, Timeout, Protokoll oder Adressen.

Laptop-Istprüfung: automatischer Standby-Timeout für Netz und Akku
jeweils 0 (Nie). Selektives USB-Energiesparen für beide aktiviert.
Zum Prüfzeitpunkt kein vLinker in der USB-Portliste; FTDI-Latenz daher
nicht abgelesen. Keine Treiber-, Registry- oder Energiesparänderung.
Selektives Energiesparen allein beweist keinen Verbindungsfehler.
Erst bei tatsächlichem Bedarf gezielt und reversibel konfigurieren.

## Reihenfolge

1. Offline-Quellenvergleich: exakte ECU-Revision suchen, ggf. fachkundige
   dokumentierte Klärung. Kein erzwungener Match einer ähnlichen Datei.
2. Unabhängiger ELM-Simulatortest mit vollständigen/fragmentierten
   Antworten, fehlendem Prompt, Verzögerung und Unterbrechung.
3. Segmentierte reale Standaufzeichnung mit derselben Speicherlogik
   erst nach separater Integration und Prüfung.
4. Kontrollierte Bewegungsprüfung erst nach Eignungsbewertung.
   Bestehende Fahrtsperre und road_qualified=false unverändert.
5. Weitere Fahrzeugmarken und CAN/UDS erst mit eigenen Definitionen,
   konkreter Adaptereignung und getrennten Prüfungen.

Nicht installiert: weitere Programme, Treiber oder Datenbanken.

## Ergänzung: unabhängige Transportprüfung und Lizenz

Die aktuelle upstream-README von Ircama/ELM327-emulator nennt
CC BY-NC-SA 4.0 (https://github.com/Ircama/ELM327-emulator#license).
Damit ist eine uneingeschränkte kommerzielle Nutzung nicht zulässig;
kein Bestandteil des öffentlich frei nutzbaren JoDiag-Codes.
Eine getrennte nichtkommerzielle Referenzprüfung bleibt grundsätzlich
möglich, wurde aber nicht installiert oder ausgeführt.
Stattdessen drei eigene Tests mit Linux-Pseudoterminal (os.openpty,
keine physische Schnittstelle): fragmentierte Antwort, fehlender Prompt,
Transportende. Alle bestanden; echte OS-Byteübertragung unabhängig vom
bisherigen SimTransport, jedoch noch kein vollständiger externer
ELM-/KWP-Emulator- oder pySerial-Treibertest. Auf Windows POSIX-Tests
überspringen. Keine zusätzliche Abhängigkeit.
Die exakte ECU-Softwaredefinition bleibt weiterhin unbestätigt;
keine neue OEM-Anfrage oder ungeprüfte Datenbank beschafft.
