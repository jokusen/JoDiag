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

## Adaptive Zeitsteuerung – zweiter Kandidat

Der reale 60-s-Standtest der vorherigen Version: 104/104 erfolgreiche
Abfragen, 0 negative Antworten, Abschluss bestätigt. Median Antwortzeit
0,204 s, mittlerer Startabstand 0,580 s inklusive Pause und Overhead.
Drehzahl und Geschwindigkeit wurden im Mittel jeweils alle 6,38 s erfasst.
Die Sollintervalle überlasteten den seriellen Abfragepfad.

Der neue Scheduler startet mit 0,65 s geschätztem vollständigem Zyklus
und verwendet den gemessenen Zeitbedarf inklusive Dateisicherung und
unveränderter 300-ms-Mindestpause. Bei langsameren Zyklen steigt das
Intervallbudget sofort, bei schnelleren sinkt es langsam. Ziel: höchstens
85 Prozent rechnerische Auslastung dieses seriellen Abfragepfades
(nicht gemessene physische Busauslastung). Die Sollintervalle werden
proportional gestreckt, schnelle Kanäle behalten ihre höhere relative
Priorität. Keine Nachholbursts. Erste Abfrage bleibt Geschwindigkeit.
Die alte Aufzeichnung bleibt unverändert und lesbar.

Ein synthetischer 60-s-Vergleich mit konstantem 0,58-s-Zyklus modelliert
85 statt 103 Messanfragen (jeweils ohne Entdeckung); Geschwindigkeit 17
statt 10 und Drehzahl 16 statt 10 Messungen, alle 15 Kanäle erhalten
mindestens einen Messpunkt. Langsamere Kanäle und Gesamtzahl der Abfragen
werden bewusst reduziert. Dies ist ein Modell, kein zweiter Fahrzeugtest.
Im Ergebnis bleiben ursprüngliche Sollwerte, tatsächliche Intervalle,
wirksame Planintervalle und Abweichungen sichtbar; das neue adaptive
Missed-Slots-Maß ist nicht direkt mit dem alten vergleichbar.

Alle Hardware-/Standbedingungen, Grenzen, Adressen und erlaubten
Anfragen bleiben unverändert. Kein Fahrbetrieb freigegeben.

## Messprofile

Die adaptive Standmessung am Clio wurde am 23.12.2026 nachgewiesen:
86/86 Abfragen erfolgreich, 0 negative Antworten, Abschluss bestätigt,
15 PIDs / 14 numerische Kanäle. Drehzahl 3,85 s, Geschwindigkeit 3,83 s
mittlere Istintervalle gegenüber jeweils 6,38 s vorher. Gemessene
Mindestzeit zwischen Antwort und nächster Abfrage 0,328 s.
Keine ausgelassenen adaptiven Zeitfenster; ursprüngliche Sollwerte bleiben
eine separate Referenz und wurden nicht durchgehend erreicht.

Der nächste Kandidat ergänzt Gesamtdiagnose (15 PIDs), Fahrtdynamik (7),
Lambda (9), Warmlauf (8) und eine freie Auswahl aus derselben bestehenden
Standard-PID-Allowlist. Geschwindigkeit bleibt in jedem Profil enthalten
und ist die erste Messabfrage. Keine Änderung der Standpflicht.
Nicht angekündigte PIDs werden nicht gesendet und separat ausgewiesen.
Das gewählte Profil und die Sollintervalle stehen im lokalen Sitzungsbeleg;
die bisherige Aufzeichnung ist weiterhin lesbar. Alle Messintervalle
sind Wunschwerte; die bestehende adaptive Steuerung budgetiert sie.

Synthetischer Vergleich bei 0,58 s Zykluszeit über 60 s (kein Fahrzeugtest):
Gesamtprofil 5/5 Sondenmessungen, Lambdaprofil 24/23. Auch im Lambdaprofil
bleibt die Abtastrate zu gering für belastbare Aussagen über schnelle
Sondenschaltvorgänge; dazu ggf. vorhandenen fokussierten Standtest oder
ein geeignetes Oszilloskop einsetzen. Geschwindigkeit und andere
Kontextwerte werden im Lambda-Profil entsprechend seltener gelesen.

CLI-Beispiele (offline):
    python -m jodiag.kwp_long_logger demo --target 7A --profile lambda --seconds 60
    python -m jodiag.kwp_long_logger demo --target 7A --profile custom --pid 0114 --pid 0105

## Vorbereitung der Fahrqualifikation (offen, keine Freigabe)

Der erfolgreiche Standtest qualifiziert nur die konkrete Adapter-/Firmware-
Kombination, ausgewählte ECU-Adresse und dort erprobte Standardabfragen.
Er beweist nicht, dass die Diagnosekommunikation unter Fahrtbedingungen
ohne Einfluss auf andere Fahrzeugfunktionen bleibt.

1. Vorhandene Fahrzeug- und Adapterdokumentation auf Eignung von KWP-Lese-
   abfragen bei Fahrt, elektrische Anforderungen und Sitzungsgrenzen prüfen.
   Bei fehlenden belastbaren Angaben zunächst keine Straßenfahrt.
2. Auf abgesichertem Prüfplatz bzw. mit geeignetem isoliertem Prüfaufbau
   vollständigen Kommunikationspfad unabhängig beobachten. Nur die
   bereits erprobte Lese-Allowlist, keine OEM-Dienste, Schreibzugriffe,
   Fehlerlöschung, Stellgliedtests, Auto-Scan oder Protokollwechsel.
   Prüfen: Antwortzeiten, zusätzliche Buslast, Sitzungsende, Abschaltung
   bei Fehlern/Unterspannung, Adapter- oder Laptop-Ausfall und Verbindung.
3. Das spätere getrennte Fahrtprofil mit konservativer Abfragelast,
   festen Grenzen, lokalem Start/Stopp, sicherer Befestigung,
   Stromversorgung und vollständigem Diagnoseverlauf qualifizieren.
   Tests bei Bewegung zunächst nur unter kontrollierten Bedingungen
   außerhalb des öffentlichen Straßenverkehrs, mit Aufsicht.
   Keine Bedienung durch den Fahrer, kein Fernstart während der Fahrt.
4. Nur nach dokumentierter Prüfung und getrenntem Freigabeentscheid
   über eine geeignete Straßenfahrt entscheiden. Bis dahin bleibt
   road_qualified=false. Die bestehende Geschwindigkeitsprüfung darf
   nicht als Sicherheitsverriegelung oder Freigabe missverstanden werden.

Kein Nachweis aus Simulationen, ACKs oder früheren Standmessungen allein
ersetzt diese Fahrqualifikation. Keine neue Hardwareprüfung erfolgt.

## Gebündelte Profilprüfung

Gesamtdiagnose und adaptive Zeitsteuerung sind am realen Clio bereits
nachgewiesen; keine Wiederholung ohne Anlass. Der neue lokale Button
"Gebündelter Profiltest (Stand)" prüft nur die vier noch offenen Profile
auf ECU-Adresse 7A: Lambda 60 s, Dynamik 30 s, Warmlauf 30 s und eine
definierte freie Auswahl 20 s (Drehzahl, Sonde 1, Kühlmitteltemperatur,
plus verpflichtende Geschwindigkeit). 140 s Messzeit, zusätzlich drei
Protokollpausen von 5,5 s und die begrenzten Sitzungsübergänge.
Der Abstand übernimmt die frühere konservative FastInit-Übergangsregel;
er ist keine vom Fahrzeughersteller bestätigte Vorgabe.

Eine lokale Standbestätigung und ein Start reichen. Motor im Freien
nur im Leerlauf, keine Fahrt, keine anderen Diagnoseprogramme.
Kein automatischer Motorstart. Die Demo benötigt kein Fahrzeug.
Bei Kommunikationsfehler, nicht vollständig abgedecktem Profil,
negativer Antwort, Bewegungsanzeige, nicht bestätigtem Sitzungsende
oder Abbruch werden keine weiteren Sitzungen gestartet. Kein Retry.
Die bisherigen Rohdaten bleiben unangetastet. Jede Einzelmessung und
ein Gesamtbericht werden getrennt gespeichert. Die vier Profile
prüfen Kommunikation, Abdeckung und Sitzungswechsel, nicht den
technischen Zustand der Lambdasonden oder einen vollständigen Kaltstart.

Quellenprüfung zur Fahrqualifikation: Die Herstellerseite
https://www.vgatemall.com/products-detail/i-19/ beschreibt den
vLinker FS USB und seine Diagnose-/Programmierfunktionen, aber
liefert keinen konkreten Nachweis für unseren Clio und die eigene
KWP-Abfragesoftware im Straßenbetrieb. Keine Freigabe daraus ableitbar.
Fahrqualifikation bleibt separat offen; keine Änderung der Fahrtsperre.

## Zentrale Offline-Auswertung

Der gebündelte reale Standtest war vollständig erfolgreich: Lambda 85,
Dynamik 41, Warmlauf 41, freie Auswahl 27 Abfragen, insgesamt 194/194,
vier bestätigte Sitzungsabschlüsse. Sondenintervalle im Lambda-Profil
2,55/2,56 s, Kühlmittel im Warmlaufprofil 3,02 s, Drehzahl in der
freien Auswahl 1,97 s. Kein weiterer identischer Standtest nötig.

Das Modul recording_archive verwendet das vorhandene private
evidence_bundle-Format (SHA256 je Datei) mit streng geprüftem
relativem Dateipfad-Mapping. Explizit ausgewählte abgeschlossene
Messungen werden gepackt; Simulationen mit Sitzungsmetadaten sind
ausgeschlossen. Alte KWP-Einzeldateien haben keine unabhängige
Herkunftsattestierung. Der Import prüft Inhalt, Dateisatz und
Replay und legt einen neuen Ordner nach Archiv-SHA256 an. Identische
Archive werden ohne Überschreiben erkannt. Keine automatische Löschung,
keine Cloud-Übertragung und keine Änderung der Fahrfreigabe.

    python -m jodiag.recording_archive pack <neu.zip> <ausgewählte Messungen> --confirm-private
    python -m jodiag.recording_archive import <neu.zip> <vorhandener privater Zielordner>
    python -m jodiag.recording_archive review <importierter Ordner> --out <neuer Bericht.json>

Die Auswertung verwendet vorhandene Lambda-/Kontext-/Qualitätsmodule.
Beträge der Kurzzeitkorrektur über 20 % und beobachtete Signalspanne
von Sensor 2 bis 0,03 V bei mindestens fünf Werten sind lediglich
konfiguriert gewählte Prüfhinweise, keine Herstellergrenzen oder
Bauteildiagnosen. Keine automatische Zuordnung der Sondenrollen.

Längere aktive KWP-Aufnahmen bleiben bis zur gesonderten Qualifikation
auf 300 s/600 Abfragen begrenzt. Der passive Logger besitzt bereits
segmentierte CAN-Dateien, ist aber noch nicht elektrisch qualifiziert.
Der Archivimport verarbeitet mehrere abgeschlossene Sitzungen, ohne
deren Zeitachsen als durchgehende Fahrt zusammenzufügen.

## Erste Fahrreferenz – ohne Änderung der JoDiag-Fahrtsperre

Die sechs abgeschlossenen Langzeit-/Profilaufzeichnungen wurden auf musik1
erneut aus den importierten Originaldateien geprüft: 384 Anfragen,
384 positive Antworten, sechs bestätigte Protokollabschlüsse.
Die minimale beobachtete Pause nach einer Antwort betrug 0,328 s,
die maximale 2,266 s. Dies sind Host-Zeitstempel, keine Messung des
elektrischen K-Line-Verkehrs. Die beiden älteren generischen Sitzungen
bleiben separat; insgesamt acht Sitzungen und 467 Anfragen.
Die Adapterspannung wird bislang nur beim Verbindungsaufbau abgefragt.
Ein Standtest mit gleicher Konfiguration ist nicht erneut erforderlich.

Die Normübersicht ISO 14230-4 beschreibt emissionsbezogene OBD-Kommunikation
(https://www.iso.org/standard/28826.html). Die Vgate-Produktunterlagen
(https://www.vgatemall.com/products-detail/i-19/) belegen keinen
fahrzeugspezifischen Sicherheitsnachweis für unsere eigene Anwendung.
Es wurde keine elektrische Messung am Fahrzeug vorgenommen.

Praktischer Referenzweg mit dem vorhandenen iCarsoft CR MAX BT:
https://www.icarsoft.com/products/cr-max-bt
https://device.report/manuals/icarsoft-cr-max-bt-user-manual
(Abschnitte Sicherheitsvorkehrungen, View Data und Playback).
Das Handbuch beschreibt Live-Daten-Aufzeichnung und spätere Wiedergabe.
Es warnt vor gleichzeitiger Bedienung und Fahren. Die Exportmöglichkeit
in einem von JoDiag unterstützten Format hängt vom installierten Stand ab.

- Nur wenn Fahrzeug und Tester laut Unterlagen für diese Messung geeignet
  sind und der Clio betriebssicher ist: vorhandenen iCarsoft allein verwenden.
  Anschließen und konfigurieren bei ausgeschalteter Zündung bzw. nach Anleitung;
  kein zweiter Diagnoseadapter gleichzeitig. Tester und VCI sicher befestigen.
- Generische OBD-Live-Daten wählen: Drehzahl, Geschwindigkeit, Last,
  Saugrohrdruck, Drosselklappe, Kühlmitteltemperatur, soweit verfügbar.
  Aufzeichnung im Stand starten, normale kurze Fahrt ohne erzwungene
  Lastmanöver, Aufzeichnung erst im Stand beenden. Fahrer bedient nichts
  während der Fahrt; Begleitperson empfohlen, keine Fernbedienung.
  Bei Warnleuchten oder Fehlverhalten Fahrt sicher beenden.
- Benutzerdaten/Wiedergabe und vollständigen verfügbaren Messdatenexport
  prüfen. CSV oder den vollständigen unterstützten datastream-Ordner
  privat auf musik1 kopieren; Originaldateien behalten. Ein reines
  Video/PDF ist noch kein maschinenlesbarer Messdatenexport.
- Vorhandene iCarsoft-Importfunktion in JoDiag zeigt jetzt zusätzlich
  numerische Abdeckung, fehlende Werte, Min/Max, tatsächliche exportierte
  Zeitabstände und doppelte Zeitstempel. Frame-Zeiten belegen nicht die
  ECU-Aktualisierungsrate. Keine automatische Fahrzeug- oder PID-Zuordnung.
  Optionaler, explizit gewählter km/h-Kanal kann Null-/Positivwerte zählen.
  Kein Nachweis einer kontinuierlichen Fahrt oder des JoDiag-Fahrbetriebs.

Für die eigene KWP-Fahrmessung bleibt die separate unabhängige Prüfung
offen. Ein dafür geeigneter K-Line-Messaufbau muss zunächst tatsächlich
verfügbar sein. Kein CAN-Silent-Nachweis als Ersatz für KWP, kein
ungeprüftes direktes Anschließen eines TTL-Eingangs an die 12-V-K-Line.
Die zusätzlichen Softwaretests simulieren Verbindungsverlust und Timeout;
keine reale Fehlerprovokation am Fahrzeug. Keine Fahrfreigabe daraus.
