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

## 23.12.2026 – Anforderungen statt zusätzlicher Messgeräte

Entscheidung: Kein Oszilloskop oder eigenes K-Line-Messmodul als pauschale
Voraussetzung für die Entwicklung der Fahrdatenerfassung. Ein solches Gerät
kann bei einer unabhängigen Untersuchung elektrischer Fehler oder unerwarteter
Adaptertelegramme helfen, ist aber keine allgemein belegte Voraussetzung
für die normale emissionsbezogene OBD-Live-Datenaufzeichnung. Die frühere
Forderung nach einem eigenen K-Line-Messaufbau wird nicht als zwingender
Beschaffungsschritt weitergeführt.

Quellenprüfung:
- ISO 14230-4:2000, öffentliche Normübersicht:
  https://www.iso.org/standard/28826.html
  Emissionsbezogene KWP2000-OBD-Anforderungen; kein vollständiger Normtext
  geprüft, keine Konformitätsbescheinigung für JoDiag.
- Vgate FS USB: https://www.vgatemall.com/products-detail/i-19/
  Diagnoseadapter, OBD-Kompatibilitätsangaben, Programmierfunktionen.
  Keine konkrete Freigabe der Kombination Clio, FS r2, MIC3322 V2.3.04
  und eigener Software gefunden.
- OBDLink, Get Started with Logs:
  https://support.obdlink.com/support/solutions/articles/43000709894-get-started-with-logs
  Dokumentiert automatische Fahrtaufzeichnungen und PID-Abfragen.
  Beispiel etablierter Praxis, keine Übertragbarkeit der Gerätefreigabe.
- StVO §§ 22 und 23:
  https://www.gesetze-im-internet.de/stvo_2013/__22.html
  https://www.gesetze-im-internet.de/stvo_2013/__23.html
  Sichere Befestigung, keine Beeinträchtigung der Verkehrssicherheit;
  JoDiag-Projektregel zusätzlich: keine Bedienung durch den Fahrer in Bewegung.

Erneute Offline-Prüfung der sechs realen gezielten Sitzungen:
384/384 erfolgreiche Abfragen, ausschließlich 0100 und 15 bekannte
Mode-01-PIDs, immer dieselbe feste Setupfolge und Zieladresse 7A.
Kleinster Abstand Antwort zu nächster Anfrage 0,328 s; größter Abstand
zwischen Anfragestarts 2,485 s; größte aufgezeichnete Antwortdauer
0,766 s (einschließlich Discovery). Sechs bestätigte ATPC-Abschlüsse.
Die Host-Aufzeichnungen belegen die gesendeten Anwendungsbefehle und
empfangenen Antworten, nicht jedes physische Busereignis.
471/471 bisherige Softwaretests und CI bestanden; keine identischen Tests
erneut ausgeführt.

Pragmatische Freigabekriterien für einen späteren getrennten Fahrkandidaten:
1. Konkreten Fahrzeug-/Adapterstand und Eignung für kontinuierliche
   emissionsbezogene Leseabfragen klären (Herstellerunterlagen, technischer
   Support oder fachkundige Beurteilung). Keine Hardwareänderung nötig,
   solange der vorhandene Adapter geeignet ist.
2. Ausschließlich ein bestätigtes Steuergerät und unterstützte Mode-01-PIDs.
   Keine Löschung, Codierung, Stellgliedprüfung, OEM-Dienste, parallele
   Diagnose, automatische Protokollsuche oder Neuverbindung nach Fehler.
3. Konservative Abfragefrequenz, begrenzte Dauer und Anfragenzahl,
   kontrollierter Abbruch bei Kommunikations-/Speicherfehlern. Prüfen
   von Portexklusivität, Schlaf-/Aufwachverhalten, Spannungsüberwachung,
   fehlenden Antworten und Sitzungsende. Simulationen klar kennzeichnen.
4. Lokaler Start/Stopp, sicher befestigte Ausrüstung und Kabel außerhalb
   Pedal-/Airbagbereich, Stromversorgung, keine Fahrerbedienung.
   Zunächst kontrollierte Umgebung außerhalb öffentlichen Verkehrs,
   fachkundige Aufsicht, Beobachtung von Warnanzeigen und Verhalten.
   Neue Warnungen oder Auffälligkeiten: Test sicher beenden und klären.
5. Nur nach dokumentierter Bewertung des kontrollierten Tests und
   der verbleibenden Risiken über öffentlichen Fahrbetrieb entscheiden.
   Keine automatische Freigabe aus erfolgreichen Standabfragen.

Fragen an Vgate (Kontakt laut Produktseite support@vgate.com.cn):
Unterstützt FS USB r2 mit MIC3322 V2.3.04 kontinuierliche generische
Mode-01-Abfragen über ISO 14230-4 FastInit im fahrenden Fahrzeug?
Welche Einschränkungen gelten für die Abfragefrequenz, Sitzungsdauer,
automatische Wakeups und das Verhalten bei USB-Verbindungsverlust?
Ist der Adapter für einen solchen Datenlogger bestimmungsgemäß?
Herstelleranfrage noch nicht versandt; keine Antwort unterstellt.

Nächster praktischer Schritt ohne Neuanschaffung: vorhandenen iCarsoft für
eine Referenzfahrt nach dessen Anleitung verwenden und Fahrzeugdaten/
Messintervalle vergleichen; parallel Eignung der konkreten FS-Kombination
klären. Diese Referenz ist kein Sicherheitsnachweis für JoDiag.
Der aktuelle Standlogger bleibt unverändert (road_qualified=false).
Kein realer Bewegungstest durchgeführt, keine Fahrfreigabe erteilt.

## Konservativer Fahrtest-Vorbereitungskandidat (nur Stand)

Neues optionales Profil "Fahrtest-Vorbereitung (Stand)" (fahrtest):
ECU 7A, sechs bereits real beobachtete Mode-01-PIDs (Geschwindigkeit,
Drehzahl, Last, Saugrohrdruck, Drosselklappe, Kühlmittel), höchstens
60 s Messfenster, 80 Fahrzeuganfragen einschließlich Discovery.
Mindestens 500 ms Pause zwischen abgeschlossenen Adapterabfragen und
der nächsten Mess-/Spannungsabfrage. Gewünschte Intervalle 3/3/6/6/8/12 s;
adaptive Zeitsteuerung bleibt erhalten. Alle sechs PIDs müssen laut
Discovery unterstützt werden. Jede negative Antwort oder fehlende
Antwort beendet den Kandidaten ohne Retry. Die bisherigen fünf Profile
und deren Messintervalle bleiben unverändert.

Ungefähr alle 10 s wird zusätzlich ATRV ausschließlich zwischen
vollständig abgeschlossenen Anfragen gesendet. Die letzte beobachtete
Adapterspannung und jede Prüfung mit Zeitstempeln stehen im Ergebnis.
11,8–15,0 V sind konservative Projektgrenzen aus dem bisherigen
Start-Gate, keine bestätigten Renault-Bordnetzgrenzwerte.
Fehlender, unplausibler oder außerhalb liegender Messwert beendet
die Sitzung. Das ist keine unterbrechungsfreie Spannungsmessung;
Spannungstransienten zwischen Abfragen bleiben unentdeckt.
Die ELM-Dokumentation beschreibt RV als Spannungsabfrage:
https://www.scandoc.net/en/develop/elm327.html
Ob der konkrete vLinker die wiederholte ATRV-Abfrage innerhalb einer
KWP-Sitzung ohne Nebenwirkungen abarbeitet, muss der gezielte
60-s-Standtest noch zeigen. Kein neues Hardwarekauf-Erfordernis.

Common serial open: POSIX pySerial exclusive=True für kooperierende
Sessions; Windows verwendet bereits exklusiven COM-Port-Zugriff.
https://pyserial.readthedocs.io/en/latest/pyserial_api.html
Andere Adapter am selben Fahrzeug bzw. nicht kooperierende Prozesse
werden dadurch nicht ausgeschlossen. Kein paralleler Diagnosetester.
Ein abgebrochener oder blockierter Transport kann das physische
Sitzungsende weiterhin nicht garantieren; Abschlussstatus prüfen.

Die 60 s begrenzen den Beginn weiterer Messabfragen; Setup,
noch ausstehende Antwort, Dateisicherung und ATPC kommen hinzu.
Kein Fahrmodus für reale Bewegung implementiert: Geschwindigkeitsprüfung
bleibt aktiv. Keine neue OEM-Kommunikation, kein automatisches
Wiederverbinden. Eignung für Fahrt weiter offen.

## Langzeit-Speicherkandidat: ausschliesslich Offline-Simulation

Der reale 60-s-Standtest vom 23.12.2026 (Version 070485d) ist zentral
importiert und ausgewertet: 61/61 erfolgreiche Abfragen, 5/5 ATRV-Pruefungen
plus Startspannung jeweils 14,2 V, bestaetigter Abschluss.
Damit ist keine weitere identische Standmessung erforderlich.
Eine Herstellerantwort oder Bewegungstestfreigabe liegt nicht vor.

Neues Modul jodiag.road_storage_sim nutzt die bestehende CapacitySchedule,
KWP-Frame-Validierung und Replay-Funktion. Es erzeugt ausschliesslich
synthetische Fahrwerte mit virtueller Zeit; kein serieller Port, keine
ECU-Anfrage, keine reale Fahrberechtigung und keine automatische
Wiederverbindung. Die bestehende Fahrtsperre bleibt unveraendert.

Beispiel (nur neuer, noch nicht existierender Ausgabeordner unter private):
    python3 -B -m jodiag.road_storage_sim simulate private/virtual-road-trial --seconds 14400 --scenario host_pause
    python3 -B -m jodiag.road_storage_sim review private/virtual-road-trial

Maximal vier virtuelle Stunden und 20000 Zeilen. Rotation nach 600 Zeilen,
fortlaufende Sequenz, fsync pro Zeile, abschliessendes SHA256-Manifest,
Pruefung der Segmentreihenfolge und Antwortabstaende. Im Szenario
host_pause wird eine virtuelle 15-s-Datenluecke protokolliert, ohne
nachtraegliche Abfragebursts oder erfundene Ersatzwerte. link_loss endet
nach der ersten simulierten fehlgeschlagenen Transaktion.
Unvollstaendige Aufzeichnungen bleiben unvollstaendig; bei einem
abgeschnittenen letzten Datensatz werden ganze Zeilen nur lesend
ausgewertet. Ohne Abschlussmanifest ist keine Integritaetsbestaetigung
moeglich. Kein automatisches Reparieren oder Loeschen der Originale.

Vier-Stunden-Probe auf musik1: 15737 synthetische Zeilen, 27 Segmente,
6350279 Bytes einschliesslich Metadaten, eine virtuelle 15-s-Luecke,
alle Segmente per Replay und Manifest geprueft. 483/483 Softwaretests.
Die synthetische Messzeit ist kein realer vierstuendiger Adaptertest.
Keine Integration der segmentierten Dateien in den produktiven
Archivimport; Simulationen bleiben von der echten Synchronisierung
ausgeschlossen. Die neue Speicherlogik ist noch nicht an reale
Fahrzeugkommunikation angeschlossen. Kein Nachweis eines physischen
Stromausfalls oder einer USB-Unterbrechung; keine Aenderung von
USB-Energiespareinstellungen. Diese sind separat zu pruefen.

## Segmentierte Einzel-Standmessung

Der aus der Vier-Stunden-Simulation erprobte Segment-Schreiber ist jetzt
gemeinsam nutzbar (measurement_segments). Im vorhandenen KWP-Fenster
steht die optionale Checkbox "Segmentierte Speicherung (Einzelmessung)"
zur Verfügung. Standard bleibt das bisherige Einzeldateiformat, bis
der neue Speicherpfad am Fahrzeug separat bestätigt ist. CLI-Option
--segmented für demo bzw. den ausdrücklich bestätigten Standmodus.
Der gebündelte Profiltest bleibt unverändert.

Je 100 Messzeilen eine Datei; bei bisher maximal 600 Anfragen höchstens
sechs Dateien, bei Fahrtest-Vorbereitung weiterhin maximal 80 Anfragen.
Je Zeile flush/fsync; Abschlussmanifest im Ergebnis enthält Dateinamen,
Zeilenzahl und SHA256. Kein Überschreiben, keine automatische Reparatur.
Eine fehlende Ergebnisdatei bleibt unvollständig, abgeschnittene Segmente
im Standformat werden abgelehnt und unverändert erhalten. Keine Garantie
gegen jeden physischen Stromausfall; Hashes belegen Konsistenz, keine
Authentizität. Die Offline-Fahrsimulation nutzt denselben Schreiber mit
ihren bisherigen 600-Zeilen-Segmenten.

Replay, Auswertung, Archiv-Mapping, Import und Quellhash für die vorhandene
Synchronisierung berücksichtigen beide Speicherformate. Keine Änderung
an SSH, Berechtigungen oder Timer. Das Archiv-Roundtrip wurde ausschließlich
mit einer expliziten synthetischen Testfixture im temporären Verzeichnis
geprüft, nicht über die reale Transferverbindung. Simulationen werden
weiterhin vom regulären Archivimport ausgeschlossen.

Erfolgreich geprüft: 300 virtuelle Sekunden mit 600 Anfragen/6 Segmenten,
identische dekodierte Messwerte im alten und neuen Format, fehlende oder
veränderte Segmente und Manifest, gemischte Formate, Archiv-Roundtrip und
Bewegungsabbruch. Die drei vorhandenen zentralen Archive mit 13 Sitzungen
und zusammen 726 Anfragen ergeben unveränderte gespeicherte Berichte.
494/494 Linux-Tests bestanden. Kein erneuter Fahrzeugtest. Echte
Standmessung und automatischer Transfer im neuen Format noch offen.
Die bestehenden Zeitgrenzen, Abfragepausen, Zieladressen und
Fahrtsperren bleiben unverändert.

## Erster experimenteller Bewegungstest (abgesperrtes Testgelände)

Priorität ist die fahrbegleitende Standard-OBD2-Aufzeichnung, nicht der
OEM-Decoder. Keine weiteren identischen Standtests erforderlich.
Der neue, separat bestätigte GUI-Modus nutzt ausschließlich das am
23.12.2026 real im Stand geprüfte Vorbereitungsprofil und die damalige
Einzeldateispeicherung. Ziel 7A, FS r2/MIC3322 V2.3.04, 115200 Baud,
maximal 60 s Messfenster/80 Fahrzeuganfragen, mindestens 500 ms Pause,
Adapter-Spannungsabfrage etwa alle 10 s. Keine OEM-Abfragen, keine
Wiederverbindung, keine Schreibfunktionen, keine Änderung der bisherigen
Standmodi oder des passiven CAN-Qualifikationsverfahrens.

Lokale Bedienung: abgesperrtes nicht öffentliches Gelände mit Erlaubnis,
Fahrzeug in sicherem Zustand, Kabel und Laptop befestigt, Beifahrer
bedient, Start bei laufendem Motor und Stillstand. Erst nach bestätigter
erster Geschwindigkeit 0 langsam anfahren, bei Auffälligkeiten sicher
anhalten. Gemessene Geschwindigkeit über 15 km/h beendet die Diagnose;
dies ist keine Fahrzeug-Geschwindigkeitsbegrenzung und keine
kontinuierliche Sicherheitsüberwachung. Datenabrisse, nicht akzeptierte
Spannung oder negative Antworten beenden den Test; ATPC wird versucht.
Nur die Software ist erprobt, Adapter-Eignung im bewegten Fahrzeug
weiterhin nicht vom Hersteller bestätigt. Keine Nutzung auf öffentlichen
Straßen aus dieser Teststufe ableiten.

GUI: Clio / KWP2000 – Stand / Bewegungstest, Radiobutton Bewegungstest
(Testgelände), vorausgewähltes Vorbereitungsprofil, 7A und 60 s, Port
prüfen, Startbedingungen und separates Dialogfenster bestätigen.
Normale Starttaste, nicht gebündelter Profiltest. Messdaten werden
explizit als closed_course_trial_v1 gekennzeichnet; road_qualified bleibt
false, auch wenn Bewegung beobachtet wurde. Bestehende Archivierung und
Synchronisierung erkennen den neuen Testumfang; keine Änderung an der
Transferkonfiguration. Der erste reale Test und dessen Transfer sind
noch ausstehend. Die 15 km/h sind eine konservative Testgrenze, kein
Herstellergrenzwert. Es wird keine automatische Freigabe erteilt.

Offline: normaler Bewegungslauf, initiale Bewegung, gemessene
Grenzüberschreitung, Spannungsabfall, Verbindungsfehler, fehlende
Bestätigung/ungültiger Umfang getestet. Simulation 72 Fahrzeuganfragen,
5 Spannungsprüfungen, Bewegung beobachtet, Sitzung beendet.

## Langzeit-Aufzeichnung: einstündige Offline-Probe des KWP-Loggers

Priorität ab 23.12.2026: durchgehende Fahrdatenaufzeichnung statt weiterer
OEM-Erweiterungen. Zwei reale iCarsoft-Referenzaufzeichnungen vom selben
Tag liegen auf dem Laptop privat vor (800 Rahmen mit jeweils 64 Feldern,
insgesamt 1600 Rahmen). Laut Betreiber ungefähr 15 Minuten je Aufzeichnung;
der PDF-Export enthält jedoch keine individuellen Rahmenzeitstempel.
Daraus keine gesicherte PID-Abtastrate oder vollständige Streckenabdeckung
ableiten. Private Originale und extrahierte Daten bleiben unverändert.

Der neue CLI-Befehl rehearse nutzt denselben capture-Pfad, Scheduler,
KWP-Parser, Spannungsprüfungen, Sitzungsabschluss und Segment-Schreiber
wie die bestehenden Aufzeichnungsmodi. Ausschließlich Simulation:
3600 virtuelle Sekunden, höchstens 6000 Anfragen, je 600 Messzeilen ein
Segment. Modellierte Antwortdauer 218 ms und ATRV 110 ms. Eine
synthetische Bewegung nach initialem Stillstand (10 km/h) ist kein
realer Fahrverlauf. Keine Fahrzeugverbindung, keine wiederholte
Initialisierung, keine Wiederverbindung. Separater Umfang
offline_long_rehearsal_v1, kind=simulation, road_qualified=false.
Realmodus oder umetikettierte Aufzeichnungen werden abgewiesen.
Beispiel mit neuem privatem Ausgabeordner:
    python3 -m jodiag.kwp_long_logger rehearse private/hour-rehearsal
    python3 -m jodiag.kwp_long_logger analyze private/hour-rehearsal

Einstundenprobe auf musik1: 3978 erfolgreiche Anfragen einschließlich
einmaliger Discovery, 344 Spannungsprüfungen, 7 Segmente, 1977372 Bytes
einschließlich Metadaten, mindestens 500 ms Pause, bestätigter simulierter
ATPC-Abschluss. Geschwindigkeits- und Drehzahlkanäle im Modell jeweils
ca. 3,29 s mittleres Intervall. 511 Softwaretests bestanden; drei
bestehende zentrale Messarchive mit 726 Anfragen ergeben unveränderte
Berichte. Keine reale Stunde Adapterbetrieb nachgewiesen.
Reale Stand- und Testgeländegrenzen unverändert. Kein öffentlicher
Straßenbetrieb freigegeben. Der Langzeit-Arbeitsumfang ist noch nicht an
einen realen Transport angeschlossen. Simulationen sind vom tatsächlichen
Messdatenabgleich ausgeschlossen. Für spätere mehrstündige reale
Aufzeichnungen sind auch Archiv-/Transfergrenzen getrennt zu prüfen;
der heutige Test ist kein Nachweis des Transfers eines Langzeitarchivs.

## Realer Dauertest im Stand

Der CSV-Export des iCarsoft bestätigt zwei Aufzeichnungen mit je 800
Rahmen, 64 Feldern, 895 Sekunden zwischen erstem und letztem Rahmen,
703 Rahmenabständen von 1 s und 96 von 2 s. Alle 102400 Felder stimmen
mit dem PDF überein. Das ist die Referenz, nicht eine gemessene
ECU-Abfragerate. Weitere iCarsoft-Fahrten sind momentan nicht nötig.

Separater lokal bestätigter GUI-Modus Dauertest (Stand, bis 60 min).
Voreinstellung 1200 s (20 min), einstellbar bis 3600 s. Maximal 6000
Fahrzeuganfragen, Segmente zu 600 Zeilen, das bereits standgetestete
Standardprofil 7A, unveränderte Spannungsüberwachung und Mindestpause.
Bei gemessener Bewegung, Kommunikationsfehler oder Spannung außerhalb
des akzeptierten Bereichs wird die Sitzung beendet, ATPC versucht.
Keine automatische Wiederverbindung. Der Nutzer startet und stoppt
lokal. Fahrzeug sichern, Stromversorgung/Aufsicht sicherstellen,
Motor nur im Freien laufen lassen. Kein unbeaufsichtigter Motorbetrieb.
Die Softwaregrenzen der bisherigen Bewegungserprobung bleiben
unverändert. Kein längerer Straßenbetrieb nachgewiesen oder freigegeben.
stationary_endurance_v1 kennzeichnet diesen separaten Umfang; echte
Ergebnisse werden vom bestehenden Archivpfad akzeptiert, Simulationen
bleiben ausgeschlossen. Die erste reale längere Sitzung und der
tatsächliche Transfer stehen noch aus.

515 Softwaretests auf musik1 bestanden, einschließlich einer virtuellen
Stunde im neuen Standumfang, Abbruch bei Bewegung/Spannungsabfall und
Ablehnung ungültiger Kombinationen. Keine zusätzliche reale
Fahrzeugverbindung aus der Entwicklung.

## Unterbrochene Dauertests und robuster Archivtransfer

Der vorhandene Auswertungsdialog kann einen unterbrochenen segmentierten
Stand-Dauertest ohne result.json als lesbaren Präfix öffnen. Alternativ:
    python3 -m jodiag.recording_recovery private/drive-recordings/<Sitzung>

Nur am Dateiende dürfen unvollständige Zeilen in einer temporären Kopie
ausgelassen werden; fehlende mittlere Segmente, ungültige vollständige
Zeilen und geänderte Quellen werden abgewiesen. Quellhashes und
ausgelassene Byteanzahlen werden ausgegeben. Kein bestätigter Abschluss,
kein rekonstruierter Finalmanifest, keine Wiederaufnahme der ECU-Sitzung,
kein automatischer Transfer solcher Präfixe. Keine Aussage über die
physische Haltbarkeit von Daten bei tatsächlichem Stromausfall. Ein
beschädigtes bereits vorhandenes result.json ist nicht Teil dieser
Wiederherstellungsfunktion.

Der vorhandene LAN-Abgleich prüft auch zwischengespeicherte ZIP-Dateien
gegen Quellidentität und Manifest vor dem Versand. Ein lokaler Paketfehler
wird zurückgestellt; andere Pakete innerhalb des vorhandenen Durchlauflimits
bleiben bearbeitbar. Suspekte Pakete und Originale werden nicht gelöscht.
Bei Transportfehlern endet der Durchlauf ohne unbestätigten Empfangsbeleg;
der nächste reguläre Durchlauf benutzt dasselbe Paket. Fehler ergeben einen
Fehlerstatus; keine Änderung von SSH-Schlüsseln, Berechtigungen oder Limits.
Bei acht fehlerhaften Paketversuchen ist das bestehende Durchlauflimit
erreicht; manuelle Prüfung der zurückgestellten Pakete bleibt möglich.

Ein isolierter Receiver-Vertragstest mit einer einstündigen synthetischen
Stand-Aufzeichnung: 3978 Anfragen, 10 Mess-/Metadatendateien, 1975991
Originalbytes, 131758 ZIP-Bytes. Alle Originalbytes nach Import identisch.
Erneuter Durchlauf erkennt bestätigte Kopie. Kein echter SSH-Transfer
vom ausgeschalteten Laptop und keine reale Fahrzeugmessung. Das Ergebnis
ist keine Garantie für beliebige Kompressionsraten oder mehrstündige
Archive. Die bisherige Fahrtestgrenze bleibt unverändert.

## Vier-Stunden-Rehearsal und Offline-Prioritätenstudie

Der bestehende Rehearsal-Befehl kann jetzt bis zu vier virtuelle Stunden
mit dem tatsächlichen capture-Pfad ausführen:
    python3 -m jodiag.kwp_long_logger rehearse private/four-hour-rehearsal --seconds 14400

Bis einschließlich 3600 s gelten für ältere Rehearsal-Archive weiterhin
6000 Anfragen als Obergrenze; darüber sind ausschließlich im synthetischen
Rehearsal bis zu 20000 Anfragen möglich. Realer Stand-Dauertest weiterhin
maximal 3600 s / 6000 Anfragen, realer Bewegungstest weiterhin maximal
60 s / 80 Anfragen. Keine Änderung von Mindestpause, erlaubten PIDs,
Spannungsprüfungen, Fehlerabbruch oder Wiederverbindungsverhalten.
Die mehrstündige Simulation wird nicht als reale Aufnahme archiviert.

Vier-Stunden-Probe: 15930 erfolgreiche synthetische Anfragen einschließlich
einmaliger Discovery, 1375 Spannungsprüfungen, 27 Messsegmente, rund
7,89 MB einschließlich Metadaten, bestätigter simulierter Abschluss.
Alle Segmente erneut eingelesen. Kein echter Adapter-Dauernachweis.

Offline-Vergleich der Abfrageprioritäten:
    python3 -m jodiag.schedule_study --seconds 900

Drei Varianten, zwei deterministische Antwortzeitmodelle. Je 900 s,
Mindestpause 500 ms, modellierte Antwortzeit 218 ms, bei variable_latency
jeder zwölfte Fahrzeugrequest 450 ms, Adapter-Spannungsabfrage 110 ms.
Das Modell verwendet CapacitySchedule, nicht die tatsächliche
Kommunikation. Beispiel für nominale mittlere Intervalle:
Baseline Geschwindigkeit/Drehzahl 3,31/3,31 s und Kühlmittel 12,94 s;
Dynamikpriorität 2,84/2,85 s und Kühlmittel 25,64 s;
Temperaturpriorität 4,36/4,36 s und Kühlmittel 3,49 s.
Die Dynamikvariante verbessert Geschwindigkeit/Drehzahl auf Kosten
anderer Werte; bei variabler Latenz 3,19 statt rund 3,84 s. Keine
Erhöhung der gesamten Abfragerate behauptet, keine garantierte
ECU-Aktualisierungsrate. Varianten bleiben reine Planungskandidaten.
Die bisherigen Live-Profile bleiben unverändert.

529 Softwaretests auf musik1 bestanden. Laptop ausgeschaltet,
kein Deployment dort und keine neue reale Fahrzeugmessung.

## Adaptive Offline-Prioritäten (Betriebszustand)

Das neue Modul adaptive_study verwendet CapacitySchedule und die drei
bereits verglichenen Offline-Profile. Es wechselt nur die gewünschten
Intervalle; bisherige Messzeitpunkte und geschätzte Abfragedauer bleiben
erhalten. Keine neue Fahrzeugkommunikation und keine Änderung der
produktiven Profile. Ausgewertete Geschwindigkeit, Drehzahl und
Kühlmitteltemperatur werden erst nach modellierter Antwort sichtbar.
Bei deutlicher Änderung von Geschwindigkeit (5 km/h) oder Drehzahl
(300 U/min) innerhalb von 8 s erhält die Dynamik zeitweise Vorrang.
Bei niedriger Temperatur (<65 Grad C) ohne erkannte Dynamik wird das
Temperaturprofil bevorzugt; ansonsten bleibt das Basisprofil aktiv.
12 s Mindestverweilzeit zwischen normalen Profilwechseln, 15 s
Dynamik-Nachlauf. Bei veralteten/fehlenden notwendigen Beobachtungen
oder stehendem Motor Rückfall auf Basisprofil. Schwellen sind
Planungsheuristiken, keine Renault-Sollwerte oder Fehlerkriterien.

    python3 -m jodiag.adaptive_study --seconds 900
    python3 -m jodiag.adaptive_study --csv <private-iCarsoft-CSV>

Synthetischer 900-s-Verlauf, nominale Antwortzeiten: 965 statt 992
modellierte Anfragen, 86 Spannungsabfragen, mittlere Intervalle für
Geschwindigkeit/Drehzahl 3,33/3,33 statt 3,31/3,31 s, Kühlmittel
8,19 statt 12,94 s. Bei variablen Antwortzeiten 835 statt 855 Anfragen,
Kühlmittel 9,51 statt 14,64 s. 22 Profilwechsel in beiden adaptiven
Szenarien. Andere Kanäle werden seltener abgefragt; keine allgemeine
Steigerung der Buskapazität. Mindestpause weiterhin 500 ms.

CSV-Wiederholtest nutzt vorhandenen Importer, exakte beobachtete
Anzeigenamen und Einheiten für Geschwindigkeit, Drehzahl,
Kühlmitteltemperatur und Kollektordruck (mbar nach kPa). Dies sind
konzeptionelle Vergleichskanäle, keine verifizierte OEM-PID-Zuordnung.
Nur zuletzt verfügbarer Rahmen (maximal 2 s alt), keine zukünftigen
Messwerte oder Interpolation, keine erfundenen Last-/Drosselklappenwerte.
Fehlende Quellwerte werden gezählt. Zeitauflösung und Aktualisierungsrate
der einzelnen ECU-Felder bleiben unbekannt. Die beiden realen
CSV-Dateien liegen noch auf dem ausgeschalteten Laptop, nicht auf musik1.
Der CSV-Pfad wurde mit einer synthetischen Testdatei geprüft; der
historische Wiederholtest mit Originalen steht noch aus.

535 Softwaretests auf musik1 bestanden, darunter sechs neue Tests zu
kausaler Wiedergabe, CSV-Einheiten, fehlenden Werten, Profilwechsel,
Rückfall und unverändertem Zeitbudget. Keine reale Messung und keine
Straßenfreigabe. Laptop blieb ausgeschaltet.

## Ereignisgesteuerte Offline-Messprioritäten

Der optionale Ereignismodus erweitert die adaptive Wiedergabe:
    python3 -m jodiag.adaptive_study --events --seconds 900
    python3 -m jodiag.adaptive_study --events --csv <private-iCarsoft-CSV>

Ereignisse werden erst nach dem Eintreffen eines modellierten Messwerts
ausgelöst. Die experimentellen Schwellen sind 15 kPa Änderung des
Kollektordrucks zwischen zwei Beobachtungen in höchstens 12 s und
4 Grad C Kühlmitteltemperaturänderung in höchstens 15 s. Es sind
keine OEM-Grenzwerte, Fehlercodes oder bestätigten Defekte. Fehlende
Werte unterbrechen den Vergleich. Vorlauf bis 10 s aus bereits
verfügbaren Beobachtungen; Nachlauf bis 20 s; 15 s Prioritätsanhebung.
Unvollständige Nachläufe werden gekennzeichnet. Die Ereignisfenster
enthalten ausschließlich tatsächlich im Modell abgefragte Werte,
einschließlich fehlender Werte, keine interpolierten oder zukünftigen
Beobachtungen.

Druckereignisse bevorzugen Kollektordruck, Last und Drosselklappe,
Temperaturereignisse den Temperaturkanal. Bei fehlendem/veraltetem
Motorkontext oder stehendem Motor keine Ereignispriorisierung.
Nach dem 20-s-Nachlauf folgt eine weitere 20-s-Sperrzeit für neue
Ereignisse. Wiederholte Auslösungen werden gezählt, nicht nachträglich
als zusätzliche Ereignisse dargestellt. Überfällige Kanäle können
bevorzugt werden; dies ist keine garantierte maximale Abtastlücke.
Gleiche sechs Kanäle, 500 ms Mindestpause, serialisierte
Spannungsabfragen, keine Live-Profiländerung und keine reale
Fahrzeugkommunikation.

Synthetischer 900-s-Ereignisverlauf: nominal fünf erkannte Ereignisse
und sechs unterdrückte Auslösungen; 965 statt 965 Abfragen, 86
Spannungsabfragen. Mittlerer Kollektordruck-Abstand 7,47 statt 8,16 s,
größter Abstand 10,71 statt 11,60 s. Temperatur im Mittel 8,71 statt
8,19 s; Drehzahl 3,38 statt 3,33 s. Bei variabler Latenz 830 statt
835 Abfragen, 86 Spannungsabfragen, fünf Ereignisse, sechs
unterdrückte Auslösungen; größter Temperaturabstand 30,11 statt
31,72 s. Keine allgemeine Verbesserung aller Kanäle oder der
Buskapazität behauptet. Separater Stresstest: 119 Änderungen,
3 Ereignisfenster, 116 unterdrückte Auslösungen.

542 Softwaretests auf musik1 bestanden, einschließlich sieben neuer
Ereignistests. Eine erste Zeitdifferenz-Assertion scheiterte an
Gleitkommaarithmetik (39,99999999999999 statt 40); Vergleichstoleranz
angepasst, unveränderte Ereignislogik danach vollständig grün.
Original-CSV-Dateien noch auf dem ausgeschalteten Laptop;
historische Prüfung und reale Adaptermessung ausstehend.

## Automatische Auswertung der Offline-Ereignisfenster

    python3 -m jodiag.adaptive_study --events --review --seconds 900
    python3 -m jodiag.adaptive_study --events --review --csv <private-iCarsoft-CSV>

Ereignisberichte erhalten jetzt den Zeitpunkt des vorherigen
auslösenden Messwerts. Frühere Offline-Ereignisberichte ohne dieses
Feld müssen für die neue Auswertung erneut erzeugt werden. Der
Auswerter validiert Fenstergrenzen, auslösende Beobachtungen,
Messreihenfolge und Zahlenwerte. Er vergleicht pro Kanal die Phasen
vor und ab Erkennung (Median nur bei mindestens zwei gültigen Werten
je Phase, keinen fehlenden Werten und vollständigem Nachlauf).
Fehlende oder zu wenige Werte bleiben als unzureichender Kontext
gekennzeichnet. Sprünge werden nur zwischen aufeinanderfolgenden
gültigen Beobachtungen mit höchstens 15 s Abstand verglichen.
Überlappende Beobachtungsintervalle mehrerer Kanäle sind Hinweise,
keine bestätigte zeitgleiche physische Änderung oder Ursache.
Schwellen sind heuristisch, nicht OEM-Grenzwerte.

Die Auswertung verweist auf vorhandene Wissenskarten zu Ansaugtrakt,
Drosselklappe/Leerlauf oder Kühlmitteltemperatur und deren
Prüfvoraussetzungen. Keine automatisch bestätigten Fehlerursachen,
keine Stellgliedansteuerung und keine neuen Live-Abfragen.

Beide synthetischen 900-s-Latenzszenarien: jeweils fünf Ereignisse
(vier Druck-, ein Temperaturereignis), davon je eines mit
überlappenden Beobachtungsintervallen anderer Kanäle. In allen fünf
Fenstern je Szenario ist mindestens ein Kanal für einen
Vorher-Nachher-Vergleich unzureichend belegt. Keine Kausaldiagnose.
Einzeltests (6), gesamte Suite (548) und CLI-Auswertung bestanden.
Original-iCarsoft-Dateien noch nicht auf musik1 verfügbar;
historische und reale Prüfung ausstehend. Live-Profile unverändert.

## Wiederkehrende Ereignismuster

    python3 -m jodiag.event_patterns
    python3 -m jodiag.event_patterns --csv <private-Datei-1> --csv <private-Datei-2>

Der Offline-Vergleich spielt bis zu 16 explizit ausgewählte Quellen
mit denselben Ereignisregeln und demselben Latenzszenario ab.
Er gruppiert Ereignistyp, Änderungsrichtung, beobachtete
Geschwindigkeitsentwicklung, 500-U/min-Drehzahlband und
Kühlmitteltemperatur unter/ab 65 Grad C. Die Temperaturgrenze ist
eine experimentelle Gruppierungsregel, kein Motor-Sollwert.
Kontext stammt nur aus bis zur Erkennung verfügbaren Beobachtungen
innerhalb von 10 s; Geschwindigkeitsänderung benötigt zwei gültige
Beobachtungen mit maximal 8 s Abstand. Fehlender Kontext bleibt
unbekannt. Nachlaufdaten beeinflussen die Gruppierung nicht.
Identischer normalisierter ausgewählter Zeit-/Wertinhalt wird mittels
SHA-256 dedupliziert, auch bei geändertem Dateinamen oder Metadaten.
Teilweise überlappende Aufzeichnungen oder unterschiedliche
Ausschnitte derselben Fahrt sind damit nicht zuverlässig erkennbar.
Unterschiedliche Dateien sind kein Beleg unabhängiger Fahrten.
Historische und synthetische Quellen werden nicht gemischt;
Fahrzeugzuordnung der ausgewählten historischen Dateien bleibt
manuell und ungeprüft.

Zwei unterschiedlich lange synthetische Verläufe (900/1080 s) aus
demselben Generator plus eine identische Kopie: in beiden
Latenzszenarien 11 erkannte Ereignisse, 3 wiederkehrende Gruppen mit
vollständigem Gruppierungskontext, 1 identische Kopie übersprungen.
Unvollständiger Kontext bei 2 nominalen bzw. 1 variablen Ereignissen.
Keine unabhängigen Fahrten, keine Häufigkeit pro Betriebsstunde oder
Betriebszustand und keine Kausaldiagnose nachgewiesen. Die
Ereignisabstände, unterdrückten Auslösungen und unterschiedlich
lange Beobachtungszeiten beeinflussen die Zählung.

553 Softwaretests auf musik1 bestanden, darunter fünf neue Tests.
Original-iCarsoft-CSV-Dateien weiterhin nicht auf musik1 verfügbar.
Keine Live-Profiländerung; reale Erprobung und historische
Wiederholprüfung stehen aus.

## Fahrzeugspezifischer empirischer Istzustand

    python3 -m jodiag.vehicle_baseline --vehicle <fleet-id> --epoch <zustand> --format kwp_session --reference <private-session> --confirm-association --save

Alternativ format icarsoft_csv; beide Erfassungsarten bleiben getrennt.
Mehrere --reference-Argumente erlauben eine vergleichbare Referenzgruppe.
--candidate <separate Quelle> vergleicht eine neue Messung mit dieser
Gruppe; Kandidaten werden niemals automatisch in die Referenz aufgenommen.
Explizite Zuordnung zum vorhandenen privaten Fahrzeug und zu einer
Zustandsepoche ist erforderlich. Unverifizierter Istzustand ist kein
Gesundheitsnachweis. Nach Reparatur neue Epoche auswählen; alte Snapshots
bleiben erhalten. Die Fahrzeug-/Quellenzuordnung wird nicht unabhängig
bestätigt. Es gibt keine automatische Änderung der Live-Diagnoseprofile.

KWP-Quelle: vollständig abgeschlossene erfolgreiche Standmessung,
bestätigter Abschluss, gleiche Zieladresse, Profil, Sollperioden und
Scheduler. iCarsoft: bereits vorhandener CSV-Importer mit expliziten
Kanalzuordnungen. Kontext nur aus verfügbaren Werten (Geschwindigkeit
und Drehzahl max. 10 s alt, Kühlmittel max. 30 s alt), bei CSV aus dem
angezeigten Rahmen. Keine Interpolation oder Gleichzeitigkeit behauptet.
Gruppierung nach Bewegung, 500-U/min-Drehzahlband, 20-K-Temperaturband
und Messkanal. Mindestumfang als experimentelle Regel: drei
unterschiedliche Quellen mit mindestens fünf Werten je Gruppe.
Erst dann Vergleich eines Kandidatenmedians mit dem beobachteten
Min-/Max-Bereich dieser Quellen; kein OEM-Grenzwert, keine
Ausreißererkennung und keine bestätigte Fehlerursache. Quellenmediane
werden gleich gewichtet. Identische normalisierte Verläufe oder
Quellhashes werden nur einmal gezählt, unterschiedliche Quellen
sind kein Nachweis unabhängiger Fahrten. Überlappende Ausschnitte
können weiterhin mehrfach zählen.

Privater erster Entwurf für den Clio aus dem bereits archivierten
echten 60-s-Standtest vom 23.12.2026: 1 Quelle, 6 Kanalgruppen,
55 zugeordnete und 5 wegen fehlendem Kontext ausgeschlossene
Messwerte. Alle Gruppen noch insufficient_reference.
Kein Training auf den noch nicht übertragenen iCarsoft-Originalen.
Snapshots in private/vehicle-baselines, keine privaten Messdaten
im öffentlichen Repository. 4 neue Einzeltests und 557 Tests der
Gesamtsuite bestanden; nach zusätzlicher Pfadprüfung Einzeltests
erneut bestanden.
