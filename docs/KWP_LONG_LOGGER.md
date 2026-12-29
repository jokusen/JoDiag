# JoDiag: KWP2000-Langzeitlogger und Offline-Auswertung

Diese Anleitung beschreibt den zusammenhängenden veröffentlichten
Entwicklungsstand. Individuelle Messprotokolle, Fahrzeug-/Adapterkennungen,
Dateipfade und persönliche Abnahmedaten gehören in private Unterlagen.
Die Software ist experimentell. Ein Standversuch, ein simuliertes Ergebnis
oder eine AT-Bestätigung ist keine Fahrqualifikation.

## Einstieg ohne Fahrzeug

Das vorhandene Desktop-Fenster öffnet den Fahrtlogger und den Modus
„Clio / KWP2000 – Stand / Bewegungstest“. Die Demo benötigt keinen Adapter.
Python 3.11+; für den echten seriellen Betrieb muss die lokale
`requirements-live.txt` installiert sein.

```sh
python -m jodiag.kwp_long_logger demo --target 7A --seconds 60
python -m jodiag.kwp_long_logger demo --target 7A --profile lambda --seconds 60
python -m jodiag.kwp_long_logger demo --target 7A --profile custom --pid 0114 --pid 0105
```

Die Zieladressen 7A und 6E sind fest begrenzte KWP-Antwortquellen des
experimentellen Moduls; sie sind keine bestätigten ECU-Namen oder
universell gültigen Fahrzeugadressen. Der Demonstrationsmodus nutzt
erfundene Messwerte.

## Grenzen der tatsächlichen Messmodi

Eine tatsächliche Messung braucht einen ausdrücklich ausgewählten,
verifizierten seriellen Adapter, eine geeignete Fahrzeug-/Protokollkombination,
lokale Bedienung und Bestätigung. Kein zweiter Diagnosetester gleichzeitig.
Kein automatischer Steuergerätewechsel, Scan, OEM-Schreibdienst, Stellgliedtest,
Fehlerlöschen oder Wiederverbindungsversuch. Anschluss und Bedienung gemäß
Herstellerunterlagen, gesichertes Fahrzeug und Motorbetrieb nur im Freien.
Bei jeder Auffälligkeit sicher beenden.

- Einzel-Standmessung: höchstens 300 s oder 600 Fahrzeuganfragen. Feste
  Zieladresse, einmalige physische PID-Entdeckung pro Sitzung, mindestens
  300 ms Pause nach einer vollständig abgeschlossenen Antwort, kein
  Nachholburst. Nur bekannte, frisch angekündigte, lokal dekodierbare PIDs.
- Profile: Gesamtdiagnose, Fahrtdynamik (Stand), Lambda, Warmlauf,
  freie Auswahl und Fahrtest-Vorbereitung (Stand). Die freie Auswahl
  bleibt auf die vorhandene Allowlist beschränkt.
- Fahrtest-Vorbereitung (Stand): begrenztes sechsfaches Profil, höchstens
  60 s / 80 Fahrzeuganfragen, mindestens 500 ms Pause, Adapter-Spannung
  etwa alle 10 s zwischen vollständig abgeschlossenen Anfragen.
  Die Projektgrenzen 11,8–15,0 V sind keine Herstellergrenzen.
  Eine fehlende oder negative Antwort beendet den Kandidaten.
- Stand-Dauertest (bis 60 min): separates lokal bestätigtes GUI-Verfahren.
  Voreinstellung 1200 s, maximal 3600 s / 6000 Fahrzeuganfragen,
  Segmentgröße 600 Messzeilen, unveränderte Spannungsüberwachung und
  Mindestpause. Kein automatischer Wiederanlauf.
- Experimenteller Bewegungstest: ausschließlich auf einem erlaubten,
  abgesperrten **nicht öffentlichen** Testgelände und nur nachdem die
  Adapter-/Fahrzeugeignung und die nötigen Sicherheitsbedingungen separat
  nachgewiesen wurden. Höchstens 60 s / 80 Fahrzeuganfragen, lokale
  Bestätigung, identisches konservatives Profil, zunächst Stillstand.
  Die beobachtete 15-km/h-Grenze beendet die Softwaremessung, ist aber
  weder physische Geschwindigkeitsbegrenzung noch kontinuierliches
  Sicherheitssystem. Fahrer bedient oder betrachtet keinen Laptop;
  eine Begleitperson kümmert sich um die sicher befestigte Ausrüstung.
  `road_qualified=false` bleibt auch bei beobachteter Bewegung erhalten.

Die Stand-Geschwindigkeitsprüfung benötigt angekündigte Geschwindigkeit
und beendet die Standmessung bei beobachteter Bewegung. Bei eindeutigen
NRC 12/31 können ausschließlich dafür geeignete nicht sicherheitsrelevante
Messkanäle deaktiviert werden; alle anderen Fehler beenden die Sitzung.
Keine Wiederholung auf Fehler oder automatischer Protokollwechsel.
Angaben zur elektrischen Eignung, laufender Buskommunikation und korrektem
Abschluss müssen für die konkrete Kombination unabhängig bestätigt werden.
Eine Simulation oder Standmessung erlaubt keinen öffentlichen Straßenbetrieb.

## Messintervalle, Rohdaten und Segmentierung

`CapacitySchedule` budgetiert anhand des beobachteten vollständigen
Abfragezyklus, einschließlich Antwort, Ablage und unveränderter Mindestpause.
Bei langsameren Zyklen wächst der Zeitbedarf sofort, bei schnelleren
langsamer. Sollintervalle sind keine garantierten Istintervalle.
Rohantworten, Start-/Antwortzeit, Sollzeit, Verspätung, ausgelassene Slots,
Status, Spannung und Abschluss bleiben getrennt. Diagramme nutzen echte
relative Zeiten. Fehlende Messwerte werden nicht zu null.

Optionale segmentierte Einzel-Standaufzeichnung: 100 Messzeilen je Segment.
Die realen Stand-Dauertests nutzen 600 Messzeilen je Segment.
Der gebündelte Profiltest bleibt ein eigener lokal bestätigter Ablauf:
zwischen den begrenzten Einzelsitzungen bleiben die konservativen
Protokollpausen erhalten. Die gemeinsame Abschlussübersicht ist kein
zusammenhängender Fahrdatensatz.

## Langzeit-Simulation und Analyse

Die virtuelle Langzeitprobe verwendet denselben Capture-Pfad, Scheduler,
KWP-Parser, Spannungsprüfungen, Sitzungsabschluss und Segment-Schreiber,
aber ausschließlich simulierte Daten und virtuelle Zeit. Keine reale
Adapterkommunikation, kein Fernstart, keine Fahrqualifikation.

```sh
python -m jodiag.kwp_long_logger rehearse private/hour-rehearsal
python -m jodiag.kwp_long_logger analyze private/hour-rehearsal
python -m jodiag.kwp_long_logger rehearse private/four-hour-rehearsal --seconds 14400
python -m jodiag.road_storage_sim simulate private/virtual-road-trial --seconds 14400 --scenario host_pause
python -m jodiag.road_storage_sim review private/virtual-road-trial
```

Nur offline sind bis zu vier virtuelle Stunden und 20.000 Anfragen
möglich. Eine Stunde Simulation ist kein einstündiger Adapterbetrieb.
Unterbrechungen bleiben als Datenlücken sichtbar. Ein neuer Ausgabeordner
wird benötigt; bestehende Aufzeichnungen werden nicht überschrieben.

## Privater Archivtransfer und Wiederherstellung

```sh
python -m jodiag.recording_archive pack <neu.zip> <ausgewählte Messungen> --confirm-private
python -m jodiag.recording_archive import <neu.zip> <vorhandener privater Zielordner>
python -m jodiag.recording_archive review <importierter Ordner> --out <neuer Bericht.json>
python -m jodiag.recording_recovery private/drive-recordings/<Sitzung>
```

Nur explizit ausgewählte geeignete abgeschlossene reale Messungen werden
gepackt. Die Prüfung umfasst SHA256 je Datei, Dateisatz, relative Pfade
und Replay; synthetische Sitzungen werden nicht als reale ausgegeben.
Identische Archive werden wiedererkannt, kein Überschreiben oder Löschen.
Unterschiedliche Sitzungen werden nicht als durchgehende Fahrt zusammengesetzt.

Die Wiederherstellung öffnet einen lesbaren Präfix eines unterbrochenen
segmentierten Stand-Dauertests ohne result.json. Nur am Dateiende dürfen
unvollständige Zeilen in einer temporären Kopie ausgelassen werden.
Fehlende mittlere Segmente, ungültige vollständige Zeilen und geänderte
Quellen werden abgewiesen. Keine rekonstruierte Finalquittung, kein
behaupteter Abschluss und kein automatischer Transfer solcher Präfixe.
Bei unterbrochener Fahrzeugabfrage (Ctrl+C) zeichnet der Logger eine
Fehlerzeile für den begonnenen Versuch auf; ein unterbrochener
Spannungscheck bleibt ausdrücklich unbestätigt. Eine unterbrochene
Abschlussabfrage gilt nicht als bestätigter Sitzungsabschluss.

Der optionale LAN-Abgleich `recording_sync` verwendet ausschließlich eine
bereits separat eingerichtete, beschränkte SSH-Importfunktion, explizite
lokale Konfiguration sowie Archiv- und Empfangsprüfung. Keine beliebige
Remote-Shell oder freie Pfade aus Archiven. Nur geeignete abgeschlossene
Aufnahmen, begrenzte Transfers; ein ungeklärter Empfang ist kein Erfolg.
Lokale Paketfehler belasten weiterhin das begrenzte Durchlauflimit;
eine kleine private Cursor-Datei im vorhandenen Outbox-Verzeichnis
setzt die Reihenfolge im nächsten Durchlauf fort, damit spätere gültige
Aufnahmen nicht dauerhaft blockiert sind. Der Cursor ist kein
Empfangsbeleg. Bei unbestätigtem Transport bleibt dasselbe geprüfte Paket
erneut prüfbar; fehlerhafte Pakete und Originale werden nicht gelöscht.
Keine neue Schlüsselvergabe, Dienstinstallation, Übertragung oder Löschung
durch bloßes Starten einer Offline-Auswertung. Daten bleiben privat.

## Externe Referenzdaten

Der vorhandene iCarsoft-Import prüft numerische Abdeckung, fehlende Werte,
Min/Max, tatsächlich exportierte Zeitabstände und doppelte Zeitstempel.
Frame-Zeiten belegen keine ECU-Aktualisierungsrate; fehlende Zeitstempel
dürfen nicht erfunden werden. Originale behalten, genaue Quell- und
Fahrzeugzuordnung bestätigen, keine automatische ECU-/PID-Zuordnung.
Nur vom Hersteller erlaubte, vom Fahrer nicht bediente Aufzeichnung
verwenden. Keine privaten Referenzen oder proprietären Herstellerdaten
in Git veröffentlichen. Siehe [Prüfablauf](DRIVE_ACCEPTANCE.md).

## Offline-Prioritäten und Ereignisstudien

```sh
python -m jodiag.schedule_study --seconds 900
python -m jodiag.adaptive_study --seconds 900
python -m jodiag.adaptive_study --csv <private-iCarsoft-CSV>
python -m jodiag.adaptive_study --events --review --seconds 900
python -m jodiag.adaptive_study --events --review --csv <private-iCarsoft-CSV>
python -m jodiag.event_patterns
python -m jodiag.event_patterns --csv <private-Datei-1> --csv <private-Datei-2>
python -m jodiag.measured_schedule <private-endurance-session>
```

Vergleich verschiedener virtueller Kanalprioritäten unter nominalem und
variablem Latenzmodell. Adaptives Modell wechselt nur Sollintervalle,
erhält beobachtete Zeitpunkte und Kapazitätsmodell; es kennt Messwerte
erst ab deren modellierter Antwort. Ereignisse werden erst nach
beobachteter Änderung ausgelöst. Schwellen sind experimentelle Regeln
(z.B. Druck- oder Temperaturänderungen), keine OEM-Grenzwerte oder
Fehlercodes. Fehlende Werte unterbrechen Vergleiche. Ereignisfenster
werden nach zeitlichen Zusammenhängen und sichtbarem Kontext ausgewertet;
kein kausaler Nachweis, kein Bauteilurteil. Unterschiedliche Quellen
sind nicht automatisch unabhängige Fahrten. Modelle ändern keine
Live-Profile. Die Offline-Modelle verwenden eine gemeinsame kompensierte
Kapazitätssummierung, damit Unterschiede der eingebauten Float-Summe
zwischen Python-Versionen nicht zu abweichenden virtuellen Fristen
führen. Die Live-Planung bleibt unverändert. Die historischen privaten
Wiedergaben wurden damit nicht erneut abgeglichen.

Der gemessene Planungsvergleich nutzt Zeitstempel einer expliziten
privaten abgeschlossenen Standaufnahme. Antwortzeiten und Abstände
sind zeitliche Näherungen aus Hostbeobachtungen, keine elektrische
Busmessung oder isolierte Kostenmessung. Nicht zur Verkürzung der
Live-Mindestpause verwenden.

## Fahrzeugbezogener empirischer Istzustand

```sh
python -m jodiag.vehicle_baseline --vehicle <fleet-id> --epoch <zustand> --format kwp_session --reference <private-session> --confirm-association --save
```

Alternativ `icarsoft_csv`; die Erwerbsarten bleiben getrennt. Mehrere
`--reference`-Argumente erlauben vergleichbare Referenzgruppen.
`--candidate` vergleicht neue Daten, nimmt sie aber nicht automatisch
in die Referenz auf. Private, explizite Fahrzeug- und Zustandszuordnung
erforderlich. Unverifizierter Istzustand ist kein Gesundheitsnachweis.

Für KWP nur vollständig abgeschlossene erfolgreiche Standmessungen mit
passender Zieladresse, Profil, Sollperioden und Scheduler. Für CSV
explizite Kanalzuordnungen. Kontext nur aus verfügbaren Werten; keine
Interpolation oder Gleichzeitigkeit behaupten. Mindestens drei
verschiedene Quellen mit fünf Messwerten je Gruppe als experimentelle
Vergleichsregel. Quellenmediane gleich gewichtet; Überlappungen bleiben
möglich. Keine OEM-Sollwerte, Defektverdicts oder automatische Änderungen
der Live-Profile. Snapshots und Referenzen ausschließlich privat.

## Dokumentationsquellen

- ISO 14230-4: https://www.iso.org/standard/28826.html
- vLinker FS Herstellerinformationen: https://www.vgatemall.com/products-detail/i-19/
- iCarsoft CR MAX BT: https://www.icarsoft.com/products/cr-max-bt
- [Externe Diagnose-Referenzen](EXTERNAL_DIAGNOSTIC_REFERENCES.md)

Produktinformation ist keine Qualifikation für ein konkretes Fahrzeug.
Diese öffentliche Anleitung enthält keine kundenspezifische
Testhistorie; Testergebnisse sind im jeweils geprüften CI-Lauf nachweisbar.
