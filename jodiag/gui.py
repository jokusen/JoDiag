"""JoDiag desktop viewer with explicit experimental connection dialog."""
import json
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
from .catalog import inspect,coverage
from .database import load,compare
from .ddt_preview import german
from .rdks_archive import load as load_rdks, analyze as analyze_rdks, series as rdks_series
from .renault import inventory
from .lpg_mapping import convert, read_mapping
from .obd_replay import import_log
from .identify import report
from .fleet import load_fleet,describe,default_path
from .lpg import load_csv,summarize
from .can_replay import import_log as import_can
from .telemetry import lpg_series,obd_series,Series
from .interfaces import profiles
from .live import replay_recording
from .chart import Chart
from .connect_gui import ConnectDialog
from .multi_chart import MultiChart
from .dtc_info import summarize as summarize_dtc
from .reports import build as build_report, save as save_report
from . import ev, measure_import, canze_log, canze_data
from . import canze_catalog, oem_dtc, quality, test_report, renault_decode, ddt_address, lambda_review, knowledge, measure_compare, workshop, reference_profiles, renault_kwp_id, inspection_plan, ddt_offline, project_inventory, ddt_terms, ddt_fault_response, ecu_inspection, renault_reads, ddt_compare, can_stream, signal_profiles, evidence_bundle, measure_csv, datasets, dataset_rules, j1939, diagnostic_payload, guided, local_knowledge
from .assistant import plan as diagnosis_plan
from .print_report import save_html
from .history import list_reports,read as read_report,compare as compare_reports

class App:
    def __init__(self,root):
        self.root=root
        root.title("JoDiag – Diagnose")
        root.geometry("1000x640")
        self.paths=[]
        self.series=[]
        self.vehicles=[]
        self.obd_data=None
        self.obd_source=None
        f=ttk.Frame(root,padding=12); f.pack(fill="both",expand=True)
        ttk.Label(f,text="JoDiag | Datenbank & Messwerte",font=("TkDefaultFont",16,"bold")).pack(anchor="w")
        ttk.Label(f,text="Lokale Auswertung | Experimentelle Leseverbindung separat | Keine Codierung").pack(anchor="w",pady=6)
        fleetbar=ttk.Frame(f);fleetbar.pack(fill="x",pady=4)
        ttk.Button(fleetbar,text="Fahrzeugliste laden",command=self.fleet).pack(side="left")
        self.vehicle=ttk.Combobox(fleetbar,state="readonly",width=48)
        self.vehicle.pack(side="left",padx=4,fill="x",expand=True)
        self.vehicle.bind("<<ComboboxSelected>>",self.select_vehicle)
        self.tabs=ttk.Notebook(f);self.tabs.pack(fill="x",pady=6)
        pages={}
        for name in ("Diagnose","Messwerte","Fahrzeugsysteme","Datenbanken","Renault","QualityLab"):
            page=ttk.Frame(self.tabs,padding=8);self.tabs.add(page,text=name);pages[name]=page
        self.actions={}
        def buttons(page,items):
            for i,(label,action) in enumerate(items):
                button=ttk.Button(page,text=label,command=action)
                button.grid(row=i//3,column=i%3,sticky="ew",padx=3,pady=3)
                page.columnconfigure(i%3,weight=1)
                self.actions[label]=button
        buttons(pages["Diagnose"],[
            ("Verbinden / prüfen",self.connect),("OBD-Protokoll importieren",self.obd),
            ("CAN-Protokoll importieren",self.can),("candump-Aufzeichnung",self.can_stream_import),("Live-Aufzeichnung öffnen",self.recording),
            ("Fehlercodes erklären",self.dtc),("Diagnoseassistent",self.diagnosis_assistant),("Prüfplan aus Aufzeichnung",self.inspection_plan),("Geführte Diagnose",self.guided_diagnosis),
            ("Diagnosebericht speichern",self.save_diagnostic_report),("Diagnosehistorie",self.history),
            ("Bericht druckbar exportieren",self.print_report),("Schnittstellen",lambda:self.show(profiles())),
            ("Werkstattakte anlegen",self.workshop_create),("Werkstattakte bearbeiten",self.workshop_edit),("Vorher / Nachher",self.workshop_compare)])
        buttons(pages["Messwerte"],[
            ("Messwertverlauf",self.chart),("Messwertvergleich",self.multi_chart),
            ("Messwertprüfung",self.check_measurements),("Sollwertprofil prüfen",self.reference_check),("Lambda-Auswertung",self.lambda_analysis),("JoMeasure-Datei",self.measure_data),("Messgeräte-CSV importieren",self.measure_csv_import),("CAN-Signalprofil anwenden",self.signal_profile_import),("Datensatz vereinheitlichen",self.dataset_convert),("Datensatz öffnen",self.dataset_open),("Datensatz-Regelprüfung",self.dataset_check),("OBD + Messgerät vergleichen",self.compare_measurement)])
        buttons(pages["Fahrzeugsysteme"],[
            ("Zoe / EV Messdaten",self.ev_data),("CanZE-Feldprotokoll",self.canze),
            ("CanZE-Fahrprotokoll",self.canze_drive),("Renault Offline-Dekodierung",self.decode_renault),
            ("RDKS-Archiv importieren",self.rdks),("Autogas-CSV auswerten",self.lpg),
            ("Autogas-CSV zuordnen",self.lpg_mapped),("J1939 / Nutzfahrzeuge offline",self.j1939_import),("UDS / KWP Antwort prüfen",self.payload_review)])
        db=ttk.Frame(pages["Datenbanken"]);db.pack(fill="x")
        buttons(db,[("Datenbank hinzufügen",self.add),("Übersetzungsabdeckung",self.audit),
            ("ECU-Liste vergleichen",self.batch),("Renault-Projektübersicht",self.renault),
            ("CanZE-Signalkatalog",self.signal_catalog),("Hersteller-Fehlercode",self.oem_lookup),
            ("Diagnosewissen",self.diagnostic_knowledge),("Lokales Fachwissen öffnen",self.local_knowledge_open)])
        buttons(pages["Renault"],[("KWP-Adresskandidaten",self.address_candidates),("Renault Identifikation offline",self.renault_id_match),("DDT-Messwertdefinitionen",self.ddt_values),("DDT-Fehlercode nachschlagen",self.ddt_fault),("DDT-Fehlerantwort offline",self.ddt_fault_payload),("ECU-Projektabdeckung",self.project_coverage),("OEM-Leseprüfung vorbereiten",self.oem_read_preflight),("DDT-Quellen vergleichen",self.ddt_sources_compare),("DDT-Layouts vergleichen",self.ddt_layout_compare)])
        self.listbox=tk.Listbox(pages["Datenbanken"],height=3);self.listbox.pack(fill="x",pady=5)
        row=ttk.LabelFrame(f,text="DDT / Renault – gemeinsamer Datenbankfilter",padding=4);row.pack(fill="x")
        self.fields={}
        for i,(name,default) in enumerate([("Projekt","x65"),("Gruppe","Injection"),("Diag",""),("Supplier",""),("Soft",""),("Version","")]):
            ttk.Label(row,text=name).grid(row=0,column=i,sticky="w")
            ent=ttk.Entry(row,width=10);ent.insert(0,default);ent.grid(row=1,column=i,sticky="ew",padx=3);self.fields[name]=ent
            row.columnconfigure(i,weight=1)
        ttk.Button(row,text="Vergleichen",command=self.match).grid(row=1,column=6)
        buttons(pages["QualityLab"],[
            ("Diagnose-Simulation (offline)",self.simulate),("Testbericht speichern",self.save_test_report),
            ("Testberichte vergleichen",self.compare_test_reports),("Privates Belegpaket erstellen",self.evidence_create),("Belegpaket prüfen",self.evidence_verify),("Belegpaket-Restore testen",self.evidence_restore)])
        self.status=tk.StringVar(value="Keine Daten geladen")
        ttk.Label(f,textvariable=self.status).pack(anchor="w")
        panel=ttk.Frame(f);panel.pack(fill="both",expand=True,pady=8)
        self.out=tk.Text(panel,wrap="word",state="disabled")
        scroll=ttk.Scrollbar(panel,command=self.out.yview);self.out.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.out.pack(side="left",fill="both",expand=True)
        if default_path().is_file():
            self.safe(lambda:self.populate_fleet(default_path()))
    def populate_fleet(self,p):
        self.vehicles=load_fleet(p)
        self.vehicle.configure(values=[r["name"] for r in self.vehicles])
        self.vehicle.set("")
        return {"Fahrzeuge":len(self.vehicles),"Hinweis":"Private lokale Liste; keine automatische Verbindung."}
    def fleet(self):
        p=filedialog.askopenfilename(filetypes=[("JSON","*.json")])
        if p:self.safe(lambda:self.populate_fleet(p))
    def select_vehicle(self,event=None):
        i=self.vehicle.current()
        if i<0:return
        r=self.vehicles[i]
        self.fields["Projekt"].delete(0,"end")
        self.fields["Projekt"].insert(0,r.get("project") or "")
        self.show(describe(r))
    def lpg(self):
        p=filedialog.askopenfilename(filetypes=[("Normalisierte CSV","*.csv")])
        if p:
            def run():
                self.obd_data=None;self.obd_source=None;self.series=[]
                rows=load_csv(p);self.series=lpg_series(rows)
                return summarize(rows)
            self.safe(run)
    def chart(self):
        try:Chart(self.root,self.series)
        except Exception as e:messagebox.showerror("JoDiag",str(e))
    def multi_chart(self):
        try:MultiChart(self.root,self.series)
        except Exception as e:messagebox.showerror("JoDiag",str(e))
    def diagnosis_assistant(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        self.safe(lambda:diagnosis_plan(self.obd_data))
    def inspection_plan(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        self.safe(lambda:inspection_plan.build(self.obd_data))
    def diagnostic_knowledge(self):
        cards=knowledge.catalog()
        self.show({"Wissensbasis":cards,"Passende_Karten":[c["id"] for c in knowledge.relevant(self.obd_data or [])],"Hinweis":"Prüfbedingungen und Geltungsbereich beachten. Keine automatischen Bauteilfreigaben."})
    def lambda_analysis(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        ecu=simpledialog.askstring("Lambda-Auswertung","Steuergeräteadresse",parent=self.root)
        if not ecu:return
        roles=messagebox.askyesno("Sondenposition bestätigt?","Ist Signal 1 die Vor-Kat-Regelsonde und Signal 2 die Nach-Kat-Monitorsonde?",parent=self.root)
        self.safe(lambda:lambda_review.review(self.obd_data,ecu.strip().upper(),roles_confirmed=roles))
    def reference_check(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst echte Aufzeichnung laden");return
        p=filedialog.askopenfilename(title="Lokales Hersteller-Sollwertprofil",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            profile=reference_profiles.load(p)
            identity={}
            for key in reference_profiles.SCOPES:
                v=simpledialog.askstring("Tatsächliche ECU-Kennung",key,parent=self.root)
                if v is None:return {"status":"cancelled"}
                identity[key]=v
            ok=messagebox.askyesno("Prüfbedingungen",profile["conditions_note"]+"\nAlle Bedingungen manuell bestätigt?",parent=self.root)
            return reference_profiles.evaluate(self.obd_data,profile,identity,kind="recorded",conditions_confirmed=ok)
        self.safe(run)
    def renault_id_match(self):
        p=filedialog.askopenfilename(title="Lokaler DDT-Index",filetypes=[("DDT","*.xml *.zip")])
        if not p:return
        raw=simpledialog.askstring("Offline-Identifikation","Aufgezeichneter KWP-Rahmen mit Header und Prüfsumme",parent=self.root)
        if not raw:return
        target=simpledialog.askstring("Offline-Identifikation","Explizite Quelladresse",parent=self.root)
        if not target:return
        self.safe(lambda:renault_kwp_id.match_index(raw,target.strip().upper(),load(p),self.fields["Gruppe"].get(),self.fields["Projekt"].get()))
    def select_ddt_definition(self):
        p=filedialog.askopenfilename(title="Lokale DDT-Definition",filetypes=[("DDT XML / ZIP","*.xml *.zip")])
        if not p:return None
        member=None
        if p.lower().endswith(".zip"):
            member=simpledialog.askstring("ZIP-Eintrag","Exakter XML-Eintrag im Archiv",parent=self.root)
            if not member:return None
        return p,member
    def ddt_values(self):
        selected=self.select_ddt_definition()
        if not selected:return
        def run():
            c=ddt_offline.catalog(*selected)
            raw=simpledialog.askstring("Offline-Dekodierung","Aufgezeichnete Antwort ohne Header, hex mit Leerzeichen (leer: nur Katalog)",parent=self.root)
            if not raw:return c
            kind=simpledialog.askstring("Herkunft","recorded oder simulation",parent=self.root)
            if kind is None:return {"status":"cancelled"}
            return ddt_terms.review(ddt_offline.decode(c,raw.strip(),kind=kind.strip()))
        self.safe(run)
    def ddt_fault(self):
        selected=self.select_ddt_definition()
        if not selected:return
        field=simpledialog.askstring("DDT-Liste","Exaktes Feld (z. B. FirstDTC oder Status DTC)",parent=self.root)
        if not field:return
        code=simpledialog.askinteger("Originalwert","Dezimaler Rohwert",minvalue=0,maxvalue=65535,parent=self.root)
        if code is None:return
        self.safe(lambda:self.ddt_fault_review(selected,field,code))
    def ddt_fault_review(self,selected,field,code):
        r=ddt_offline.dtc_lookup(*selected,field,code)
        if r["meaning"]:r["terminology"]=ddt_terms.annotate(r["meaning"])
        return r
    def ddt_fault_payload(self):
        selected=self.select_ddt_definition()
        if not selected:return
        raw=simpledialog.askstring("Offline-Fehlerantwort","Aufgezeichnete Antwort ohne Header",parent=self.root)
        if not raw:return
        kind=simpledialog.askstring("Herkunft","recorded oder simulation",parent=self.root)
        if kind is None:return
        self.safe(lambda:ddt_fault_response.decode(*selected,raw.strip(),kind=kind.strip()))
    def local_knowledge_open(self):
        p=filedialog.askopenfilename(title="Lokales Fachwissen",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            d=local_knowledge.load(p);scope={}
            for key in oem_dtc.FIELDS:
                value=simpledialog.askstring("Tatsächlicher Geltungsbereich",key,parent=self.root)
                if value is None:return {"status":"cancelled"}
                scope[key]=value
            kind=simpledialog.askstring("Prüfkontext","recorded oder simulation",parent=self.root)
            if kind is None:return {"status":"cancelled"}
            return local_knowledge.select(d,scope,kind=kind.strip())
        self.safe(run)
    def guided_diagnosis(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        self.safe(lambda:guided.build(self.obd_data))
    def j1939_import(self):
        def run():
            s=self.select_stream()
            if s is None:return {"status":"cancelled"}
            bus=simpledialog.askstring("J1939","Busname der bestätigten J1939-Aufzeichnung",parent=self.root)
            if not bus:return {"status":"cancelled"}
            self.series,result=j1939.analyze(s,bus.strip())
            self.obd_data=None;self.obd_source=None
            return result
        self.safe(run)
    def payload_review(self):
        def run():
            protocol=simpledialog.askstring("Offline-Protokoll","uds oder kwp",parent=self.root)
            if not protocol:return {"status":"cancelled"}
            q=simpledialog.askstring("Aufgezeichnete Anfrage","Hex mit Leerzeichen, ohne Transportheader",parent=self.root)
            if not q:return {"status":"cancelled"}
            r=simpledialog.askstring("Zugehörige Antwort","Hex mit Leerzeichen, ohne Transportheader",parent=self.root)
            if not r:return {"status":"cancelled"}
            if not messagebox.askyesno("Zuordnung","Anfrage und Antwort gehören nachweislich zusammen?",parent=self.root):return {"status":"cancelled"}
            return diagnostic_payload.decode(protocol.strip().lower(),q.strip(),r.strip())
        self.safe(run)
    def select_stream(self):
        p=filedialog.askopenfilename(title="Klassisches candump-Protokoll",filetypes=[("CAN-Aufzeichnung","*.log *.txt"),("Alle Dateien","*")])
        if not p:return None
        kind=simpledialog.askstring("Datenherkunft","recorded oder simulation",parent=self.root)
        if kind is None:return None
        return can_stream.load(p,kind=kind.strip())
    def can_stream_import(self):
        def run():
            s=self.select_stream()
            if s is None:return {"status":"cancelled"}
            result=can_stream.inventory(s)
            self.show(result)
            bus=simpledialog.askstring("ISO-TP optional","Busname (leer: nur Inventar)",parent=self.root)
            if not bus:return result
            ids=simpledialog.askstring("Antwort-IDs","Explizite CAN-Antwort-IDs, Komma getrennt",parent=self.root)
            if not ids:return result
            return can_stream.responses(s,bus.strip(),[x.strip().upper() for x in ids.split(",") if x.strip()])
        self.safe(run)
    def signal_profile_import(self):
        def run():
            p=filedialog.askopenfilename(title="Lokales CAN-Signalprofil",filetypes=[("JSON","*.json")])
            if not p:return {"status":"cancelled"}
            profile=signal_profiles.load(p)
            s=self.select_stream()
            if s is None:return {"status":"cancelled"}
            ok=messagebox.askyesno("Geltungsbereich",str({k:profile[k] for k in ("manufacturer","variant","revision","source","bus")})+"\nZuordnung manuell bestätigt?",parent=self.root)
            if not ok:return {"status":"cancelled"}
            ids=sorted({x["id"] for x in profile["signals"] if x["prefix"] is not None})
            r=can_stream.responses(s,profile["bus"],ids) if ids else None
            self.series,result=signal_profiles.decode(profile,s,scope_confirmed=True,reassembled=r)
            self.obd_data=None;self.obd_source=None
            if r is not None:result["transport_issues"]=r["issues"]
            return result
        self.safe(run)
    def measure_csv_import(self):
        def run():
            p=filedialog.askopenfilename(title="Messgeräte-CSV",filetypes=[("CSV","*.csv")])
            if not p:return {"status":"cancelled"}
            q=filedialog.askopenfilename(title="Explizite Spalten-/Einheitenzuordnung",filetypes=[("JSON","*.json")])
            if not q:return {"status":"cancelled"}
            if Path(q).stat().st_size>65536:raise ValueError("Mapping zu groß")
            mapping=json.loads(Path(q).read_text(encoding="utf-8-sig"))
            d=measure_csv.convert(p,**mapping)
            self.series=measure_import.series(d);self.obd_data=None;self.obd_source=None
            result=measure_import.analyze(d)
            if messagebox.askyesno("Messdatenaustausch","In lokale JoDiag-Messdatei umwandeln, z. B. für OBD-Vergleich?",parent=self.root):
                dest=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Messdaten JSON","*.json")])
                if dest:
                    raw=json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(",",":"))
                    if len(raw.encode("utf-8"))>16*1024*1024:raise ValueError("Ausgabe zu groß")
                    with Path(dest).open("x",encoding="utf-8") as f:f.write(raw)
                    result["local_export"]=dest
            return result
        self.safe(run)
    def dataset_convert(self):
        def run():
            fmt=simpledialog.askstring("Datenformat","obd_recording, external_measure oder ev_recording",parent=self.root)
            if fmt is None:return {"status":"cancelled"}
            p=filedialog.askopenfilename(title="Originalaufzeichnung",filetypes=[("Aufzeichnung","*.json *.jsonl")])
            if not p:return {"status":"cancelled"}
            kind=simpledialog.askstring("Datenherkunft","recorded oder simulation",parent=self.root)
            if kind is None:return {"status":"cancelled"}
            d=datasets.convert(p,fmt.strip(),kind=kind.strip())
            dest=filedialog.asksaveasfilename(title="Neuer lokaler Datensatz",defaultextension=".json",filetypes=[("JSON","*.json")])
            if not dest:return {"status":"cancelled"}
            datasets.save(dest,d)
            self.series=datasets.series(d);self.obd_data=None;self.obd_source=None
            return {"local_export":dest,**datasets.summary(d)}
        self.safe(run)
    def dataset_open(self):
        p=filedialog.askopenfilename(title="Vereinheitlichter Datensatz",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            d=datasets.load(p);self.series=datasets.series(d);self.obd_data=None;self.obd_source=None
            return datasets.summary(d)
        self.safe(run)
    def dataset_check(self):
        p=filedialog.askopenfilename(title="Vereinheitlichter Datensatz",filetypes=[("JSON","*.json")])
        if not p:return
        q=filedialog.askopenfilename(title="Lokales Regelprofil",filetypes=[("JSON","*.json")])
        if not q:return
        def run():
            d=datasets.load(p);profile=dataset_rules.load(q)
            ok=messagebox.askyesno("Geltungsbereich",str(profile.get("conditions",""))+"\nQuelle und Bedingungen passen zum Datensatz?",parent=self.root)
            return dataset_rules.evaluate(d,profile,conditions_confirmed=ok)
        self.safe(run)
    def evidence_restore(self):
        p=filedialog.askopenfilename(title="Privates Belegpaket",filetypes=[("ZIP","*.zip")])
        if not p:return
        if messagebox.askyesno("Restore-Prüfung","In temporärem privaten Verzeichnis bytegenau prüfen? Keine Originaldateien werden ersetzt.",parent=self.root):
            self.safe(lambda:evidence_bundle.restore_check(p))
    def evidence_create(self):
        paths=filedialog.askopenfilenames(title="Private Belegdateien auswählen")
        if not paths:return
        p=filedialog.asksaveasfilename(title="Neues privates ZIP",defaultextension=".zip",filetypes=[("ZIP","*.zip")])
        if not p:return
        ok=messagebox.askyesno("Privates Archiv","Ausgewählte Dateien lokal als unverschlüsseltes ZIP sichern? Keine Cloud-Übertragung.",parent=self.root)
        if ok:self.safe(lambda:evidence_bundle.create(p,paths,confirmed=True))
    def evidence_verify(self):
        p=filedialog.askopenfilename(title="Privates Belegpaket",filetypes=[("ZIP","*.zip")])
        if p:self.safe(lambda:evidence_bundle.verify(p))
    def ddt_sources_compare(self):
        paths=filedialog.askopenfilenames(title="Lokale DDT-Indizes",filetypes=[("DDT XML / ZIP","*.xml *.zip")])
        if not paths:return
        self.safe(lambda:ddt_compare.indexes(paths,self.fields["Projekt"].get(),self.fields["Gruppe"].get(),
                   [self.fields[k].get() for k in ("Diag","Supplier","Soft","Version")]))
    def ddt_layout_compare(self):
        a=self.select_ddt_definition()
        if not a:return
        b=self.select_ddt_definition()
        if not b:return
        self.safe(lambda:ddt_compare.compare_definitions(a,b))
    def oem_read_preflight(self):
        selected=self.select_ddt_definition()
        if not selected:return
        log=filedialog.askopenfilename(title="Abgeschlossene Identifikationsaufzeichnung",filetypes=[("Identifikation JSONL","*.jsonl")])
        if not log:return
        target=simpledialog.askstring("ECU-Adresse","Physische Quelladresse (hex)",parent=self.root)
        if not target:return
        prefixes=simpledialog.askstring("Antwortdefinitionen","Bis zu drei 61xx-Präfixe, mit Komma getrennt; leer für nur DTC",parent=self.root)
        if prefixes is None:return
        dtc=messagebox.askyesno("Fehlercodes","Auch Fehlerspeicher-Leseprüfung vorbereiten?",parent=self.root)
        def run():
            r=renault_reads.prepare(*selected,self.fields["Projekt"].get(),target.strip().upper(),renault_reads.identity_frame(log),[p.strip().upper() for p in prefixes.split(",") if p.strip()],read_dtc=dtc)
            return {k:v for k,v in r.items() if k!="catalogue"}
        self.safe(run)
    def project_coverage(self):
        paths=filedialog.askopenfilenames(title="Lokale DDT-Indizes",filetypes=[("DDT XML / ZIP","*.xml *.zip")])
        if not paths:return
        seen={r["ecu"] for t in (self.obd_data or []) if t.get("protocol") in ("kwp_fast","kwp_slow") for r in t["records"] if r.get("status")=="ok" and "ecu" in r}
        def run():
            observed=[{"address":a} for a in sorted(seen)]
            inv=project_inventory.build(paths,self.fields["Projekt"].get(),observed)
            return {"inventory":inv,"inspection":ecu_inspection.plan(inv,observed)}
        self.safe(run)
    def address_candidates(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst KWP-Aufzeichnung laden");return
        paths=filedialog.askopenfilenames(title="Lokale DDT-XML-Definitionen",filetypes=[("DDT XML","*.xml")])
        if not paths:return
        self.safe(lambda:ddt_address.match(self.obd_data,[ddt_address.load(p) for p in paths],self.fields["Projekt"].get()))
    def decode_renault(self):
        p=filedialog.askopenfilename(title="CanZE Felddefinition",filetypes=[("CanZE CSV","*.csv")])
        if not p:return
        variant=simpledialog.askstring("CanZE Variante","Explizite Variante: "+", ".join(canze_catalog.VARIANTS),parent=self.root)
        if not variant:return
        q=filedialog.askopenfilename(title="Aufgezeichnete Payloads",filetypes=[("Payload JSON","*.json")])
        if not q:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            v=variant.strip().upper()
            catalog=canze_catalog.load(p,v)
            decoded=renault_decode.decode(catalog,renault_decode.load_payloads(q,v))
            self.series=renault_decode.series(decoded)
            return decoded
        self.safe(run)
    def dtc(self):
        if self.obd_data is None:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        self.show({"Fehlercode-Beobachtungen":summarize_dtc(self.obd_data),"Hinweis":"Keine Abfrage ist nicht gleich fehlerfrei. Nur geladene Daten."})
    def save_diagnostic_report(self):
        try:
            i=self.vehicle.current()
            if i<0 or not self.obd_data:raise ValueError("Fahrzeug und OBD-Datensatz auswählen")
            vehicle=self.vehicles[i]
            if not messagebox.askyesno("Zuordnung bestätigen",f"Geladene OBD-Daten manuell {vehicle['name']} zuordnen? Keine automatische Fahrzeugidentifikation.",parent=self.root):return
            data=build_report(vehicle,self.obd_data,self.obd_source)
            folder=default_path().parent/"reports"/vehicle["id"]
            folder.mkdir(parents=True,exist_ok=True)
            from datetime import datetime,timezone
            filename=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".json"
            path=save_report(folder/filename,data)
            self.show({"Privater Diagnosebericht":str(path),"Hinweis":"Nur lokale Speicherung; keine vollständige Fahrzeugdiagnose."})
        except Exception as e:messagebox.showerror("JoDiag",str(e))
    def history(self):
        def run():
            i=self.vehicle.current()
            if i<0:raise ValueError("Fahrzeug auswählen")
            ident=self.vehicles[i]["id"]
            root=default_path().parent/"reports"
            result=list_reports(root,ident)
            if len(result["reports"])>=2:
                newest,older=result["reports"][:2]
                if newest["source"]==older["source"]:
                    result["latest_comparison"]=compare_reports(read_report(root/ident/older["file"],ident),read_report(root/ident/newest["file"],ident))
                else:result["comparison_note"]="Letzte zwei Berichte haben unterschiedliche Quelltypen."
            return result
        self.safe(run)
    def workshop_create(self):
        try:
            i=self.vehicle.current()
            if i<0:raise ValueError("Fahrzeug auswählen")
            complaint=simpledialog.askstring("Werkstattakte","Beanstandung / Prüfauftrag",parent=self.root)
            if not complaint:return
            options=", ".join(c["id"] for c in knowledge.catalog())
            topics=simpledialog.askstring("Prüfbereiche","Kennungen mit Komma trennen (optional): "+options,parent=self.root)
            if topics is None:return
            case=workshop.create(self.vehicles[i],complaint,[x.strip() for x in topics.split(",") if x.strip()])
            self.workshop_save(case)
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.root)
    def workshop_save(self,case):
        from datetime import datetime,timezone
        folder=default_path().parent/"workshop"/case["vehicle"]["id"]
        folder.mkdir(parents=True,exist_ok=True)
        stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        p=workshop.save(folder/(case["case_id"]+"-"+stamp+".json"),case)
        self.show({"file":str(p),**workshop.status(case)})
    def workshop_edit(self):
        p=filedialog.askopenfilename(title="Private Werkstattakte (neueste Revision)",filetypes=[("Werkstattakte JSON","*.json")])
        if not p:return
        try:
            case=workshop.load(p)
            self.show(workshop.status(case))
            action=simpledialog.askstring("Werkstattakte","Aktion: step, repair, before, after, candidate (Abbruch: nur ansehen)",parent=self.root)
            if not action:return
            if action=="step":
                step=simpledialog.askstring("Prüfschritt","Schritt-ID aus Akte",parent=self.root)
                if not step:return
                state=simpledialog.askstring("Prüfschritt","pending, observed, inconclusive, not_applicable",parent=self.root)
                if not state:return
                note=simpledialog.askstring("Prüfschritt","Tatsächliche Beobachtung / Ergebnis",parent=self.root)
                if not note:return
                case=workshop.observe(case,step,state,note)
            elif action=="repair":
                note=simpledialog.askstring("Arbeit","Tatsächlich ausgeführte Arbeit",parent=self.root)
                if not note:return
                case=workshop.repair(case,note)
            elif action=="candidate":
                r=filedialog.askopenfilename(title="Private Offline-Kandidatenanalyse",filetypes=[("JSON","*.json")])
                if not r:return
                note=simpledialog.askstring("Kandidatenanalyse","Quelle, Zuordnung und Grenzen dokumentieren",parent=self.root)
                if not note:return
                ok=messagebox.askyesno("Kandidatenbeleg","Nur als unbestätigte Offline-Analyse zuordnen, nicht als Messung oder Reparaturnachweis?",parent=self.root)
                if not ok:return
                case=workshop.attach_candidate(case,r,note,confirmed=True)
            elif action in ("before","after"):
                r=filedialog.askopenfilename(title="Privater Diagnosebericht",filetypes=[("Diagnosebericht JSON","*.json")])
                if not r:return
                note=simpledialog.askstring("Beleg","Betriebszustand und Zuordnung dokumentieren",parent=self.root)
                if not note:return
                case=workshop.attach(case,r,action,note)
            else:raise ValueError("Unbekannte Aktion")
            self.workshop_save(case)
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.root)
    def workshop_compare(self):
        try:
            i=self.vehicle.current()
            if i<0:raise ValueError("Fahrzeug auswählen")
            ident=self.vehicles[i]["id"]
            a=filedialog.askopenfilename(title="Vorher-Bericht",filetypes=[("Diagnosebericht JSON","*.json")])
            if not a:return
            b=filedialog.askopenfilename(title="Nachher-Bericht",filetypes=[("Diagnosebericht JSON","*.json")])
            if not b:return
            note=simpledialog.askstring("Vergleichsbedingungen","Temperatur, Last, Drehzahl und übrige Bedingungen dokumentieren",parent=self.root)
            if not note:return
            ok=messagebox.askyesno("Vergleich bestätigen","Sind die Messbedingungen für diesen Vergleich ausreichend vergleichbar?",parent=self.root)
            if ok:self.show(workshop.compare(read_report(a,ident),read_report(b,ident),conditions_confirmed=True,conditions_note=note))
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.root)
    def read_obd(self,path,loader):
        self.obd_data=None;self.obd_source=None;self.series=[]
        rows=loader(path)
        self.series=obd_series(rows)
        self.obd_data=rows
        self.obd_source={import_can:"can_import",import_log:"kwp_import",replay_recording:"live_recording"}[loader]
        return rows
    def can(self):
        p=filedialog.askopenfilename(filetypes=[("CAN JSON","*.json")])
        if p:self.safe(lambda:self.read_obd(p,import_can))
    def connect(self):
        ConnectDialog(self.root,self.accept_recording)
    def accept_recording(self,rows):
        self.obd_data=None;self.obd_source=None;self.series=[]
        self.series=obd_series(rows)
        self.obd_data=rows;self.obd_source="live_recording"
        self.show(rows)
    def recording(self):
        p=filedialog.askopenfilename(filetypes=[("JoDiag JSONL","*.jsonl")])
        if p:self.safe(lambda:self.read_obd(p,replay_recording))
    def show(self,value):
        self.status.set(f"OBD-Datensatz: {self.obd_source or 'keiner'} | Messkanäle: {len(self.series)}")
        self.out.configure(state="normal");self.out.delete("1.0","end")
        self.out.insert("end",json.dumps(value,ensure_ascii=False,indent=2));self.out.configure(state="disabled")
    def safe(self,fn):
        try:self.show(fn())
        except Exception as e:messagebox.showerror("JoDiag",str(e))
    def add(self):
        p=filedialog.askopenfilename(filetypes=[("DDT Index","*.xml *.zip"),("Alle Dateien","*")])
        if not p:return
        def run():
            info=inspect(p)
            if p not in self.paths:self.paths.append(p);self.listbox.insert("end",p)
            return info
        self.safe(run)
    def match(self):
        self.safe(lambda:[{"source":p,"matches":compare(load(p),self.fields["Gruppe"].get(),[self.fields[k].get() for k in ("Diag","Supplier","Soft","Version")],self.fields["Projekt"].get() or None)} for p in self.paths])
    def audit(self):
        p=filedialog.askdirectory()
        if p:self.safe(lambda:coverage(p,self.fields["Projekt"].get(),german()))
    def obd(self):
        p=filedialog.askopenfilename(filetypes=[("JSON","*.json")])
        if p:self.safe(lambda:self.read_obd(p,import_log))
    def batch(self):
        p=filedialog.askopenfilename(filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            q=Path(p)
            if q.stat().st_size>1024*1024:raise ValueError("ECU-Liste zu groß")
            obs=json.loads(q.read_text(encoding="utf-8-sig"))
            return report(self.paths,obs,self.fields["Projekt"].get())
        self.safe(run)
    def import_external(self,module):
        p=filedialog.askopenfilename(filetypes=[("Normierte Messdaten","*.json")])
        if not p:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            data=module.load(p)
            self.series=module.series(data)
            return module.analyze(data)
        self.safe(run)
    def canze(self):self.import_canze(canze_log)
    def canze_drive(self):self.import_canze(canze_data)
    def import_canze(self,module):
        p=filedialog.askopenfilename(filetypes=[("CanZE Protokoll","*.log *.csv")])
        if not p:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            rows=module.load(p)
            self.series=module.series(rows)
            return module.analyze(rows)
        self.safe(run)
    def simulate(self):
        self.obd_data=None;self.obd_source=None;self.series=[]
        def run():
            report=test_report.build()
            names=[r["scenario"] for r in report["scenarios"] if "series" in r]
            choice=simpledialog.askstring("Simulationsdiagramm","Optional Szenario zur Messwertanzeige: "+", ".join(names),parent=self.root)
            if choice:
                selected=next((r for r in report["scenarios"] if r["scenario"]==choice.strip() and "series" in r),None)
                if selected is None:raise ValueError("Unbekanntes Diagrammszenario")
                self.series=[Series("SIMULATION / "+s["label"],s["unit"],s["axis"],tuple(tuple(p) for p in s["points"])) for s in selected["series"]]
            return report
        self.safe(run)
    def signal_catalog(self):
        p=filedialog.askopenfilename(filetypes=[("CanZE Felddefinition","*.csv")])
        if not p:return
        variant=simpledialog.askstring("CanZE Variante","Explizite Variante: "+", ".join(canze_catalog.VARIANTS),parent=self.root)
        if variant:self.safe(lambda:canze_catalog.load(p,variant.strip().upper()))
    def check_measurements(self):
        if not self.series:
            messagebox.showinfo("JoDiag","Zuerst Messwerte laden");return
        def run():
            names="\n".join(f"{i+1}: {s.label} [{s.unit}]" for i,s in enumerate(self.series[:100]))
            index=simpledialog.askinteger("Messkanal",names,parent=self.root,minvalue=1,maxvalue=min(100,len(self.series)))
            if index is None:return {"status":"cancelled"}
            s=self.series[index-1]
            raw=simpledialog.askstring("Regeln",f"Einheit {s.unit}: Minimum;Maximum;max. Sprung je Messpaar;konstante Werte in Folge. Leer = keine Grenze.",parent=self.root,initialvalue=";;;")
            if raw is None:return {"status":"cancelled"}
            parts=raw.split(";")
            if len(parts)!=4:raise ValueError("Vier durch Semikolon getrennte Felder erforderlich")
            vals=[float(v.replace(",",".")) if v.strip() else None for v in parts[:3]]
            flat=int(parts[3]) if parts[3].strip() else None
            return quality.inspect(s,lower=vals[0],upper=vals[1],max_step=vals[2],flat_samples=flat)
        self.safe(run)
    def oem_lookup(self):
        p=filedialog.askopenfilename(filetypes=[("Lokale Herstellerdefinitionen","*.json")])
        if not p:return
        def run():
            catalog=oem_dtc.load(p);scope={}
            for key in oem_dtc.FIELDS:
                value=simpledialog.askstring("Steuergerät manuell identifizieren",key,parent=self.root)
                if value is None:return {"status":"cancelled"}
                scope[key]=value
            code=simpledialog.askstring("Fehlercode","Originalcode",parent=self.root)
            if code is None:return {"status":"cancelled"}
            return oem_dtc.lookup(catalog,scope,code.strip().upper())
        self.safe(run)
    def save_test_report(self):
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Simulationstestbericht","*.json")])
        if p:
            def run():
                r=test_report.build();test_report.save(p,r);return {"path":p,"kind":"simulation","passed":r["passed"],"total":r["total"]}
            self.safe(run)
    def compare_test_reports(self):
        old=filedialog.askopenfilename(title="Älterer Testbericht",filetypes=[("Simulationstestbericht","*.json")])
        if not old:return
        new=filedialog.askopenfilename(title="Neuerer Testbericht",filetypes=[("Simulationstestbericht","*.json")])
        if new:self.safe(lambda:test_report.compare(test_report.load(old),test_report.load(new)))
    def ev_data(self):self.import_external(ev)
    def measure_data(self):self.import_external(measure_import)
    def compare_measurement(self):
        if not self.obd_data or self.obd_source!="live_recording":
            messagebox.showinfo("JoDiag","Zuerst eine zeitgestempelte echte Live-Aufzeichnung laden");return
        p=filedialog.askopenfilename(title="Externe Messaufzeichnung",filetypes=[("Messdaten JSON","*.json")])
        if not p:return
        try:
            data=measure_import.load(p)
            a=simpledialog.askfloat("Zeitbezug","OBD-Zeit desselben Ereignisses [s]",parent=self.root)
            if a is None:return
            b=simpledialog.askfloat("Zeitbezug","Messgeräte-Zeit desselben Ereignisses [s]",parent=self.root)
            if b is None:return
            note=simpledialog.askstring("Zeitbezug","Gemeinsames Ereignis und Messaufbau beschreiben",parent=self.root)
            if not note:return
            ok=messagebox.askyesno("Manueller Vergleich","Beide Dateien sind echte Aufzeichnungen desselben Versuchs. Zeitbezug nur manuell; keine garantierte Synchronisation. Bestätigen?",parent=self.root)
            if not ok:return
            second=None
            if messagebox.askyesno("Zweites Ereignis","Zweiten gemeinsamen Zeitpunkt für lineare Zeitachsenanpassung angeben?",parent=self.root):
                a2=simpledialog.askfloat("Zeitbezug","OBD-Zeit des zweiten Ereignisses [s]",parent=self.root)
                if a2 is None:return
                b2=simpledialog.askfloat("Zeitbezug","Messgeräte-Zeit des zweiten Ereignisses [s]",parent=self.root)
                if b2 is None:return
                second=(a2,b2)
            channels,metadata=measure_compare.prepare(self.obd_data,data,obd_kind="recorded",obd_anchor_s=a,measure_anchor_s=b,anchor_note=note,confirmed=True,second_anchor=second)
            self.show(metadata)
            MultiChart(self.root,channels)
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.root)
    def print_report(self):
        def run():
            i=self.vehicle.current()
            if i<0:raise ValueError("Fahrzeug auswählen")
            ident=self.vehicles[i]["id"]
            folder=default_path().parent/"reports"/ident
            p=filedialog.askopenfilename(initialdir=folder,filetypes=[("Diagnosebericht","*.json")])
            if not p:return {"Export":"Abgebrochen"}
            data=read_report(p,ident)
            dest=filedialog.asksaveasfilename(defaultextension=".html",filetypes=[("Druckbarer HTML-Bericht","*.html")])
            if not dest:return {"Export":"Abgebrochen"}
            return {"Export":str(save_html(dest,data)),"Hinweis":"Lokal im Browser öffnen und drucken oder als PDF speichern."}
        self.safe(run)
    def renault(self):
        self.safe(lambda:inventory(self.paths,self.fields["Projekt"].get()))
    def lpg_mapped(self):
        p=filedialog.askopenfilename(filetypes=[("Hersteller-CSV","*.csv")])
        if not p:return
        m=filedialog.askopenfilename(filetypes=[("Explizite Zuordnung","*.json")])
        if not m:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            rows=convert(p,read_mapping(m))
            self.series=lpg_series(rows)
            return summarize(rows)
        self.safe(run)
    def rdks(self):
        p=filedialog.askopenfilename(filetypes=[("RDKS JSON / JSONL","*.json *.jsonl")])
        if not p:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            result,statuses=analyze_rdks(load_rdks(p))
            self.series=rdks_series(statuses)
            return result
        self.safe(run)

def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
