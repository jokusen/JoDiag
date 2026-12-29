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
from .drive_logger_gui import DriveDialog
from .multi_chart import MultiChart
from .dtc_info import summarize as summarize_dtc
from .reports import build as build_report, save as save_report
from . import ev, measure_import, canze_log, canze_data
from . import canze_catalog, oem_dtc, quality, test_report, renault_decode, ddt_address, lambda_review, knowledge, measure_compare, workshop, reference_profiles, renault_kwp_id, inspection_plan, ddt_offline, project_inventory, ddt_terms, ddt_fault_response, ecu_inspection, renault_reads, ddt_compare, can_stream, signal_profiles, evidence_bundle, measure_csv, datasets, dataset_rules, j1939, diagnostic_payload, guided, local_knowledge
from .assistant import plan as diagnosis_plan
from .print_report import save_html
from .history import list_reports,read as read_report,compare as compare_reports
from . import ui_style
from .ui_results import ResultView
from . import obd_workbench
from .obd_workbench_gui import WorkbenchDialog
from .manufacturer_workbench_gui import ManufacturerDialog
from .network_lab_gui import NetworkDialog
from . import oem_recordings,ev_workshop,rdks_history,workshop_flow
from .auto_vehicle_gui import AutoDialog
from . import auto_vehicle, vin_links, icarsoft_history, icarsoft_vin_evidence, icarsoft_scn, ecu_catalog, obdb_decode, scan_plan, virtual_scan, dynamic_lab, hypothesis_lab, knowledge_store, document_review, knowledge_bridge, compatibility, icarsoft_import, diagnostic_store, diagnostic_context, recorded_replay, function_registry, fault_reasoning, repair_learning, obd_extended

class App:
    def __init__(self,root):
        self.root=root
        root.title("JoDiag | Werkstatt & Diagnose")
        root.geometry("1220x820");root.minsize(1000,720)
        ui_style.apply(root)
        self.brand_icon=None
        try:
            assets=Path(__file__).resolve().parent/"assets"
            self.window_icon=tk.PhotoImage(master=root,file=str(assets/"jodiag-64.png"))
            self.brand_icon=tk.PhotoImage(master=root,file=str(assets/"jodiag-40.png"))
            root.iconphoto(True,self.window_icon)
        except (OSError,tk.TclError):
            # Missing brand assets must not prevent diagnostic operation.
            self.brand_icon=None
        self.paths=[];self.series=[];self.vehicles=[]
        self.obd_data=None;self.obd_source=None
        self.actions={};self.action_pages={};self.nav={}
        self.page_names=("Start","Diagnose","Messwerte","Werkstatt","Fahrzeugsysteme","Datenbanken","Renault","QualityLab")
        self.descriptions={
            "Start":"Fahrzeug wählen, Aufzeichnung öffnen oder einen Prüfauftrag beginnen.",
            "Diagnose":"Verbindung, Aufzeichnungen und geführte Fehlersuche.",
            "Messwerte":"Messkanäle vergleichen, aufzeichnen und nach Regeln auswerten.",
            "Werkstatt":"Prüfaufträge, Reparaturhistorie und Berichte.",
            "Fahrzeugsysteme":"Elektrofahrzeuge, Autogas, RDKS und Nutzfahrzeuge.",
            "Datenbanken":"Quellen, Signaldefinitionen und technisches Fachwissen.",
            "Renault":"Spezielle Steuergerätefunktionen und Kompatibilitätsprüfung.",
            "QualityLab":"Simulationen, Testberichte und lokale Belegsicherung."}
        shell=ttk.Frame(root);shell.pack(fill="both",expand=True)
        sidebar=tk.Frame(shell,bg=ui_style.NAV,width=190);sidebar.pack(side="left",fill="y");sidebar.pack_propagate(False)
        brand=tk.Frame(sidebar,bg=ui_style.NAV);brand.pack(fill="x",padx=12,pady=(19,0))
        if self.brand_icon is not None:tk.Label(brand,image=self.brand_icon,bg=ui_style.NAV,borderwidth=0).pack(side="left",padx=(0,5))
        tk.Label(brand,text="JoDiag",bg=ui_style.NAV,fg="white",font=("TkDefaultFont",22,"bold"),anchor="w").pack(side="left")
        tk.Label(sidebar,text="WERKSTATT  /  DIAGNOSE",bg=ui_style.NAV,fg="#B6CEDD",font=("TkDefaultFont",8),anchor="w").pack(fill="x",padx=17,pady=(1,18))
        f=ttk.Frame(shell,padding=(16,12));f.pack(side="left",fill="both",expand=True)
        top=ttk.Frame(f);top.pack(fill="x")
        titlebox=ttk.Frame(top);titlebox.pack(side="left",fill="x",expand=True)
        self.page_title=tk.StringVar(value="Start")
        self.page_desc=tk.StringVar(value=self.descriptions["Start"])
        ttk.Label(titlebox,textvariable=self.page_title,style="Title.TLabel").pack(anchor="w")
        ttk.Label(titlebox,textvariable=self.page_desc,style="Subtle.TLabel",wraplength=680).pack(anchor="w",pady=(1,5))
        ttk.Button(top,text="Fahrzeug automatisch erkennen",style="Primary.TButton",command=self.auto_identify).pack(side="right",anchor="n",padx=(8,0))
        fleetbar=ttk.Frame(f,style="Card.TFrame",padding=(10,8));fleetbar.pack(fill="x",pady=(6,8))
        ttk.Label(fleetbar,text="Fahrzeug",style="Card.TLabel").pack(side="left",padx=(0,8))
        self.vehicle=ttk.Combobox(fleetbar,state="readonly",width=28)
        self.vehicle.pack(side="left",fill="x",expand=True)
        self.vehicle.bind("<<ComboboxSelected>>",self.select_vehicle)
        ttk.Button(fleetbar,text="Fahrzeugliste laden",command=self.fleet).pack(side="left",padx=(8,0))
        self.metric_values=[tk.StringVar(value=v) for v in ("Kein Fahrzeug","Keine OBD-Daten","0","0")]
        metrics=ttk.Frame(f);metrics.pack(fill="x",pady=(0,8))
        for i,(label,v) in enumerate(zip(("Auswahl","OBD-Datensatz","Abfragen geladen","Messkanäle"),self.metric_values)):
            card=ttk.Frame(metrics,style="Card.TFrame",padding=(10,6))
            card.grid(row=0,column=i,sticky="nsew",padx=(0,6) if i<3 else 0);metrics.columnconfigure(i,weight=1)
            ttk.Label(card,text=label,style="MetricCaption.TLabel").pack(anchor="w")
            ttk.Label(card,textvariable=v,style="Metric.TLabel",wraplength=210).pack(anchor="w")
        self.tabs=ttk.Notebook(f,style="Workspace.TNotebook");self.tabs.pack(fill="x",pady=(0,6))
        self.pages={}
        for name in self.page_names:
            page=ttk.Frame(self.tabs,padding=(0,2));self.tabs.add(page,text=name);self.pages[name]=page
            button=ttk.Button(sidebar,text=name,style="Nav.TButton",command=lambda n=name:self.navigate(n))
            button.pack(fill="x",padx=8,pady=2);self.nav[name]=button
        tk.Label(sidebar,text="LOKALE ARBEIT\nKeine automatische Verbindung",bg=ui_style.NAV,fg="#B6CEDD",justify="left",anchor="w",wraplength=165).pack(side="bottom",fill="x",padx=16,pady=16)
        def buttons(name,items):
            page=self.pages[name]
            for i,(label,action) in enumerate(items):
                button=ttk.Button(page,text=label,command=action)
                button.grid(row=i//3,column=i%3,sticky="ew",padx=3,pady=3)
                page.columnconfigure(i%3,weight=1)
                self.actions[label]=button;self.action_pages[label]=name
        buttons("Start",[
            ("Fahrzeug automatisch erkennen",self.auto_identify),("Aufzeichnung öffnen",self.recording),("Geführten Prüfplan erstellen",self.guided_diagnosis),
            ("Neuen Werkstattauftrag anlegen",self.workshop_create),("Integrierter Diagnoseablauf",self.workshop_flow_open),("Messwerte ansehen",self.multi_chart),
            ("Diagnosewissen ansehen",self.diagnostic_knowledge),("Offline-Simulation starten",self.simulate)])
        buttons("Diagnose",[
            ("Verbinden / prüfen",self.connect),("OBD-Protokoll importieren",self.obd),("OBD2-Inventur öffnen",self.obd_inventory_open),("OBD2-Diagnoseübersicht",self.obd_workbench_open),("Live-Aufzeichnung öffnen",self.recording),
            ("CAN-Protokoll importieren",self.can),("candump-Aufzeichnung",self.can_stream_import),("Fahrtlogger (passiv)",self.drive_logger_open),
            ("Fehlercodes erklären",self.dtc),("Diagnoseassistent",self.diagnosis_assistant),("Fehlerursachen eingrenzen",self.fault_reasoning_open),("Fehlerhypothesen mit Prüfbelegen",self.cause_assessment_open),
            ("Prüfplan aus Aufzeichnung",self.inspection_plan),("Geführte Diagnose",self.guided_diagnosis),("Steuergerätescan vorbereiten",self.scan_review),("Clio-Kompatibilität offline prüfen",self.compatibility_review),("Virtueller Gesamtscan",self.scan_simulation),("Aufgezeichnete Kommunikation offline prüfen",self.recorded_replay_open),("Dynamische Fehlersimulation",self.dynamic_simulation),("Hypothesen prüfen (Simulation)",self.hypothesis_simulation),("Wiederholungsprüfung (Simulation)",self.hypothesis_repeat),("Schnittstellen",lambda:self.show(profiles()))])
        buttons("Messwerte",[
            ("Messwertverlauf",self.chart),("Messwertvergleich",self.multi_chart),("Messwertprüfung",self.check_measurements),
            ("Sollwertprofil prüfen",self.reference_check),("Lambda-Auswertung",self.lambda_analysis),("JoMeasure-Datei",self.measure_data),
            ("Messgeräte-CSV importieren",self.measure_csv_import),("CAN-Signalprofil anwenden",self.signal_profile_import),
            ("Datensatz vereinheitlichen",self.dataset_convert),("Datensatz öffnen",self.dataset_open),
            ("Datensatz-Regelprüfung",self.dataset_check),("OBD + Messgerät vergleichen",self.compare_measurement)])
        buttons("Werkstatt",[
            ("iCarsoft-Bericht importieren",self.icarsoft_history_open),("iCarsoft Mehrmarken-Historie",self.icarsoft_batch_open),("Diagnosewissen aktualisieren",self.diagnostic_store_import),("Historische Fehlercodes suchen",self.diagnostic_store_search),("Historische Fehlerbefunde prüfen",self.historical_fault_review),("Diagnoseberichte zuordnen",self.diagnostic_assignments),("Diagnosequellen im Überblick",self.diagnostic_sources),("Steuergeräte und Funktionen",self.function_registry_open),("Herstellerdiagnose – Quellenübersicht",self.manufacturer_workbench_open),("Aufzeichnungen automatisch prüfen",self.recording_quality_open),("iCarsoft Messwert-/Diagnoseexport",self.icarsoft_export_open),("iCarsoft-Berichte vergleichen",self.icarsoft_compare),("iCarsoft FIN-Protokoll prüfen",self.icarsoft_vin_review),("iCarsoft SCN-Kommunikation untersuchen",self.icarsoft_scn_open),("Werkstattakte anlegen",self.workshop_create),("Werkstattakte bearbeiten",self.workshop_edit),("Reparaturergebnis auswerten",self.repair_learning_open),("Reparaturerfahrungen suchen",self.repair_learning_search),("Geprüfte Dokumentreferenzen",self.repair_document_context),("Vorher / Nachher",self.workshop_compare),
            ("Diagnosebericht speichern",self.save_diagnostic_report),("Diagnosehistorie",self.history),("Bericht druckbar exportieren",self.print_report)])
        buttons("Fahrzeugsysteme",[
            ("Zoe / EV Messdaten",self.ev_data),("CanZE-Feldprotokoll",self.canze),("CanZE-Fahrprotokoll",self.canze_drive),
            ("Renault Offline-Dekodierung",self.decode_renault),("RDKS-Archiv importieren",self.rdks),("Autogas-CSV auswerten",self.lpg),
            ("Autogas-CSV zuordnen",self.lpg_mapped),("J1939 / Nutzfahrzeuge offline",self.j1939_import),("UDS / KWP Antwort prüfen",self.payload_review),("OEM-Aufzeichnung auswerten",self.oem_replay_open),("EV-Batterie und Ladeverlauf",self.ev_workshop_open),("RDKS-Sensorhistorie",self.rdks_history_open)])
        buttons("Datenbanken",[
            ("Datenbank hinzufügen",self.add),("Übersetzungsabdeckung",self.audit),("ECU-Liste vergleichen",self.batch),
            ("Renault-Projektübersicht",self.renault),("CanZE-Signalkatalog",self.signal_catalog),("Offene ECU-Referenzen prüfen",self.ecu_reference_review),("OBDb-Messwert offline prüfen",self.obdb_payload_review),("Hersteller-Fehlercode",self.oem_lookup),
            ("Diagnosewissen",self.diagnostic_knowledge),("Lokales Fachwissen öffnen",self.local_knowledge_open),("Wissensindex durchsuchen",self.knowledge_search),("Wissensindex bearbeiten",self.knowledge_edit),("PDF-Fundstellen prüfen",self.pdf_review),("Fachwissen zur Fehlersuche",self.knowledge_context)])
        buttons("Renault",[
            ("KWP-Adresskandidaten",self.address_candidates),("Renault Identifikation offline",self.renault_id_match),("DDT-Messwertdefinitionen",self.ddt_values),
            ("DDT-Fehlercode nachschlagen",self.ddt_fault),("DDT-Fehlerantwort offline",self.ddt_fault_payload),("ECU-Projektabdeckung",self.project_coverage),
            ("OEM-Leseprüfung vorbereiten",self.oem_read_preflight),("DDT-Quellen vergleichen",self.ddt_sources_compare),("DDT-Layouts vergleichen",self.ddt_layout_compare)])
        self.listbox=tk.Listbox(self.pages["Datenbanken"],height=2,background=ui_style.SURFACE,foreground=ui_style.INK,relief="flat")
        self.listbox.grid(row=3,column=0,columnspan=3,sticky="ew",padx=3,pady=3)
        self.filter_frame=ttk.LabelFrame(f,text="DDT / Renault – Datenbankfilter",padding=5)
        self.fields={}
        for i,(name,default) in enumerate([("Projekt","x65"),("Gruppe","Injection"),("Diag",""),("Supplier",""),("Soft",""),("Version","")]):
            ttk.Label(self.filter_frame,text=name).grid(row=0,column=i,sticky="w")
            ent=ttk.Entry(self.filter_frame,width=9);ent.insert(0,default);ent.grid(row=1,column=i,sticky="ew",padx=3);self.fields[name]=ent
            self.filter_frame.columnconfigure(i,weight=1)
        ttk.Button(self.filter_frame,text="Vergleichen",command=self.match).grid(row=1,column=6)
        buttons("QualityLab",[
            ("Diagnose-Simulation (offline)",self.simulate),("Virtuelle Werkstatt",lambda:NetworkDialog(self.root)),("Testbericht speichern",self.save_test_report),("Testberichte vergleichen",self.compare_test_reports),
            ("Privates Belegpaket erstellen",self.evidence_create),("Belegpaket prüfen",self.evidence_verify),("Belegpaket-Restore testen",self.evidence_restore)])
        searchbar=ttk.Frame(f);searchbar.pack(fill="x",pady=(0,6));self.searchbar=searchbar
        self.actions_visible=True
        self.toggle_button=ttk.Button(searchbar,text="Funktionen ausblenden",command=self.toggle_actions);self.toggle_button.pack(side="right",padx=(6,0))
        ttk.Label(searchbar,text="Funktion finden",style="Subtle.TLabel").pack(side="left",padx=(0,8))
        self.search=tk.StringVar()
        self.search_entry=ttk.Entry(searchbar,textvariable=self.search,width=22);self.search_entry.pack(side="left")
        self.search_results=ttk.Combobox(searchbar,state="readonly");self.search_results.pack(side="left",fill="x",expand=True,padx=6)
        ttk.Button(searchbar,text="Öffnen",command=self.open_search).pack(side="right")
        self.search.trace_add("write",self.update_search)
        self.search_entry.bind("<Return>",lambda e:self.open_search())
        self.search_results.bind("<Return>",lambda e:self.open_search())
        root.bind("<Control-f>",lambda e:self.search_entry.focus_set())
        self.status=tk.StringVar(value="Keine Daten geladen")
        ttk.Label(f,textvariable=self.status,style="Subtle.TLabel").pack(side="bottom",anchor="w",pady=(6,0))
        self.results_frame=ttk.Frame(f);self.results_frame.pack(fill="both",expand=True)
        self.results=ResultView(self.results_frame);self.out=self.results.raw
        self.results.channels.bind("<Double-1>",self.open_selected_channel)
        self.navigate("Start");self.update_search()
        self.show({"Willkommen":"JoDiag – lokaler Werkstattarbeitsplatz","Erste Schritte":["Fahrzeug auswählen oder Fahrzeugliste laden","Aufzeichnung öffnen oder bewusst eine Leseverbindung starten","Geführte Diagnose und Messwerte prüfen","Werkstattakte und Belege speichern"],"Hinweis":"Keine automatische Fahrzeugverbindung. Keine Codierung oder Stellgliedansteuerung."})
        if default_path().is_file():
            try:self.populate_fleet(default_path());self.update_metrics()
            except Exception as exc:self.show({"Hinweis":"Fahrzeugliste konnte nicht geladen werden","Fehler":str(exc)})
    def navigate(self,name):
        if name not in self.pages:raise ValueError("Unbekannter Bereich")
        self.tabs.select(self.pages[name]);self.page_title.set(name);self.page_desc.set(self.descriptions[name])
        self.root.update_idletasks()
        self.tabs.configure(height=self.pages[name].winfo_reqheight())
        for n,b in self.nav.items():b.configure(style="NavActive.TButton" if n==name else "Nav.TButton")
        if not self.actions_visible:self.toggle_actions()
        if name in ("Datenbanken","Renault"):
            self.filter_frame.pack(fill="x",pady=(0,6),before=self.results_frame)
        else:self.filter_frame.pack_forget()
    def toggle_actions(self):
        if self.actions_visible:
            self.tabs.pack_forget();self.filter_frame.pack_forget()
            self.actions_visible=False;self.toggle_button.configure(text="Funktionen anzeigen")
        else:
            self.tabs.pack(fill="x",pady=(0,6),before=self.searchbar)
            self.actions_visible=True;self.toggle_button.configure(text="Funktionen ausblenden")
            if self.page_title.get() in ("Datenbanken","Renault"):
                self.filter_frame.pack(fill="x",pady=(0,6),before=self.results_frame)
    def open_selected_channel(self,event=None):
        items=self.results.channels.selection()
        if not items:return
        i=self.results.channels.index(items[0])
        if i<len(self.series):Chart(self.root,[self.series[i]])
    def update_search(self,*args):
        terms=self.search.get().casefold().split()
        self.search_labels=[label for label in self.actions if all(t in (self.action_pages[label]+" "+label).casefold() for t in terms)]
        self.search_results.configure(values=[self.action_pages[x]+"  /  "+x for x in self.search_labels])
        if self.search_labels:self.search_results.current(0)
        else:self.search_results.set("Keine passende Funktion")
    def open_search(self):
        i=self.search_results.current()
        if 0<=i<len(self.search_labels):
            label=self.search_labels[i];self.navigate(self.action_pages[label]);self.actions[label].invoke()
    def update_metrics(self):
        i=self.vehicle.current()
        name=self.vehicles[i]["name"] if 0<=i<len(self.vehicles) else "Kein Fahrzeug"
        source={"live_recording":"Aufzeichnung","can_import":"CAN-Import","kwp_import":"KWP-Import"}.get(self.obd_source,"Keine OBD-Daten")
        for v,x in zip(self.metric_values,(name,source,str(len(self.obd_data or [])),str(len(self.series)))):v.set(x)
        self.status.set(f"Lokale Ansicht  |  OBD-Datensatz: {source}  |  {len(self.series)} Messkanäle  |  Kein Nachweis einer aktiven Verbindung")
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
    def obd_workbench_open(self):
        p=filedialog.askopenfilename(title="Abgeschlossene OBD2-Inventur",filetypes=[("JSONL","*.jsonl")])
        if not p:return
        try:WorkbenchDialog(self.root,obd_workbench.load(p))
        except Exception as exc:messagebox.showerror("JoDiag",str(exc))
    def obd_inventory_open(self):
        p=filedialog.askopenfilename(title="Abgeschlossene OBD2-Inventur",filetypes=[("JSONL","*.jsonl")])
        if not p:return
        def run():
            r=obd_extended.replay(p)
            self.obd_data=None;self.obd_source=None;self.series=[]
            return r
        self.safe(run)
    def fault_reasoning_open(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        self.safe(lambda:fault_reasoning.review(self.obd_data))
    def cause_assessment_open(self):
        if not self.obd_data:
            messagebox.showinfo("JoDiag","Zuerst OBD-Aufzeichnung laden");return
        def run():
            review=fault_reasoning.review(self.obd_data)
            findings=review["findings"]
            if not findings:return review
            labels=[f"{i+1}: {f['ecu']} / {f['code']}" for i,f in enumerate(findings)]
            choice=simpledialog.askinteger("Fehlerbefund","Befundnummer: "+", ".join(labels),parent=self.root,minvalue=1,maxvalue=len(findings))
            if choice is None:return review
            f=findings[choice-1]
            path=filedialog.askopenfilename(title="Manuell zugeordnete Prüfbelege (JSON-Liste)",filetypes=[("JSON","*.json")])
            if not path:return repair_learning.next_checks(f)
            q=Path(path)
            if q.stat().st_size>1024*1024:raise ValueError("Prüfbeleg zu groß")
            observations=json.loads(q.read_text(encoding="utf-8-sig"))
            if not messagebox.askyesno("Prüfbelege zuordnen",f"Belege gehören zu {f['ecu']} / {f['code']} und den beschriebenen Betriebsbedingungen? Nur manuelle Zuordnung, kein Reparaturnachweis.",parent=self.root):return f
            return repair_learning.next_checks(f,observations)
        self.safe(run)
    def historical_fault_review(self):
        self.safe(fault_reasoning.history)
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
    def pdf_review(self):
        p=filedialog.askopenfilename(title="Privates PDF",filetypes=[("PDF","*.pdf")])
        if not p:return
        rights=simpledialog.askstring("Quelle","Lizenz / Nutzungsrecht (z.B. private Referenz, Weitergabe ungeklärt)",parent=self.root)
        if not rights:return
        self.safe(lambda:document_review.extract(p,rights))
    def knowledge_context(self):
        def run():
            d=self._knowledge_index()
            model=simpledialog.askstring("Diagnosethema",", ".join(knowledge_bridge.TOPICS),parent=self.root)
            if not model:return {"status":"cancelled"}
            scope=None
            if messagebox.askyesno("Geltungsbereich","Exakte Fahrzeug-/ECU-Variante eingeben?",parent=self.root):
                scope=self._knowledge_scope()
                if scope is None:return {"status":"cancelled"}
            general=messagebox.askyesno("Allgemeine Hinweise","Auch allgemeine Hinweise anzeigen?",parent=self.root)
            return knowledge_bridge.context(d,model.strip(),scope=scope,include_general=general)
        self.safe(run)
    def _knowledge_index(self):
        p=filedialog.askopenfilename(title="Wissensindex öffnen (Abbrechen: vorhandenes Basiswissen)",filetypes=[("JSON","*.json")])
        return knowledge_store.load(p) if p else knowledge_store.seed()
    def _knowledge_scope(self):
        scope={}
        for key in oem_dtc.FIELDS:
            value=simpledialog.askstring("Exakter Geltungsbereich",key,parent=self.root)
            if value is None:return None
            scope[key]=value
        return scope
    def knowledge_search(self):
        def run():
            d=self._knowledge_index()
            query=simpledialog.askstring("Fachwissen suchen","Suchbegriffe",parent=self.root)
            if not query:return {"status":"cancelled"}
            kind=simpledialog.askstring("Datenherkunft","recorded oder simulation",parent=self.root,initialvalue="recorded")
            if kind is None:return {"status":"cancelled"}
            scope=None
            if messagebox.askyesno("Geltungsbereich","Exakte Fahrzeug-/ECU-Variante eingeben?",parent=self.root):
                scope=self._knowledge_scope()
                if scope is None:return {"status":"cancelled"}
            general=messagebox.askyesno("Allgemeine Hinweise","Auch allgemeine, nicht fahrzeugspezifische Hinweise anzeigen?",parent=self.root)
            return knowledge_store.search(d,query,kind=kind.strip(),scope=scope,include_general=general)
        self.safe(run)
    def knowledge_edit(self):
        def run():
            d=self._knowledge_index()
            mode=simpledialog.askstring("Privater Wissensindex","Aktion: document, case, review, seed",parent=self.root,initialvalue="document")
            if mode is None:return {"status":"cancelled"}
            mode=mode.strip()
            if mode!="seed":
                ident=simpledialog.askstring("Eintrag","Eindeutige Kennung (a-z, 0-9, Bindestrich)",parent=self.root)
                if not ident:return {"status":"cancelled"}
                ident=ident.strip()
            if mode=="review":
                status=simpledialog.askstring("Prüfstatus","reviewed_reference oder withdrawn",parent=self.root)
                if status is None:return {"status":"cancelled"}
                note=simpledialog.askstring("Prüfvermerk","Manueller Quellenprüfvermerk",parent=self.root)
                if not note:return {"status":"cancelled"}
                d=knowledge_store.revise(d,ident,status=status.strip(),note=note)
            elif mode in ("document","case"):
                path=filedialog.askopenfilename(title="Lokale Quelldatei auswählen")
                if not path:return {"status":"cancelled"}
                scope=self._knowledge_scope()
                if scope is None:return {"status":"cancelled"}
                scope=knowledge_store.scope_exact(scope)
                if mode=="case":
                    e,_=knowledge_store.from_case(path,ident,scope)
                else:
                    values=[]
                    for label in ("Titel","Eigene kurze Zusammenfassung","Prüfbedingungen","Prüfschritt","Fundstelle (Seite/Abschnitt)","Lizenz / Nutzungsrecht"):
                        v=simpledialog.askstring("Quellenkarte",label,parent=self.root)
                        if not v:return {"status":"cancelled"}
                        values.append(v)
                    title,summary,conditions,check,locator,license_note=values
                    src=knowledge_store.source_file(path,locator,license_note)
                    e=knowledge_store.entry(ident,"manufacturer_reference",title,scope,summary,[conditions],[check],[src])
                d=knowledge_store.append(d,e)
            elif mode!="seed":raise ValueError("Unbekannte Aktion")
            dest=filedialog.asksaveasfilename(title="Neuen privaten Index speichern (keine bestehende Datei überschreiben)",initialdir=str(default_path().parent),defaultextension=".json",filetypes=[("JSON","*.json")])
            if not dest:return {"status":"cancelled"}
            path=knowledge_store.save(dest,d)
            return {"path":str(path),"revisions":len(d["entries"]),"entries":len({e["id"] for e in d["entries"]}),"note":"Privater Index. Quelldateien bleiben unverändert; keine automatische Fahrzeugdiagnose."}
        self.safe(run)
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
    def drive_logger_open(self):
        existing = getattr(self, "_drive_dialog", None)
        if existing is not None and existing.window.winfo_exists():
            existing.window.lift()
            return
        self._drive_dialog = DriveDialog(self.root)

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
    def workshop_flow_open(self):
        i=self.vehicle.current()
        if i<0:messagebox.showinfo("JoDiag","Zuerst Fahrzeug auswählen.");return
        p=filedialog.askopenfilename(title="Aktuelle private Werkstattakte",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            case=workshop.load(p)
            inv=filedialog.askopenfilename(title="Optional: abgeschlossene OBD2-Inventur",filetypes=[("JSONL","*.jsonl")])
            oem=filedialog.askopenfilenames(title="Optional: OEM-Transaktionsaufzeichnungen",filetypes=[("JSON","*.json")])
            measures=filedialog.askopenfilenames(title="Optional: JoMeasure-Messaufzeichnungen",filetypes=[("JSON","*.json")])
            if not messagebox.askyesno("Zuordnung","Alle ausgewählten Quellen gehören zum ausgewählten Fahrzeug und Auftrag? Simulationen bleiben separat.",parent=self.root):return {"status":"cancelled"}
            self.obd_data=None;self.obd_source=None;self.series=[]
            args=dict(inventory_path=inv or None,measurement_paths=measures,oem_paths=oem,historical_store=diagnostic_store.path(),registry=vin_links.load(),repair_folder=default_path().parent/"repair-learning",ddt_paths=self.paths if self.vehicles[i].get("project") else (),confirmed=True)
            result=workshop_flow.build(self.vehicles[i],case,default_path().parent/"reference-sources",**args)
            if (inv or measures or oem) and messagebox.askyesno("Werkstattakte","Quellen als neue Belege in einer zusätzlichen Aktenrevision speichern?",parent=self.root):
                note=simpledialog.askstring("Zuordnung","Messaufbau, Betriebszustand und Zuordnung der Belege beschreiben",parent=self.root)
                if note:
                    revised=workshop_flow.attach_selected(case,inventory_path=inv or None,measurement_paths=measures,oem_paths=oem,note=note,confirmed=True)
                    if revised!=case:
                        self.workshop_save(revised)
                        result=workshop_flow.build(self.vehicles[i],revised,default_path().parent/"reference-sources",**args)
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
            action=simpledialog.askstring("Werkstattakte","Aktion: step, repair, before, after, candidate, measurement (Abbruch: nur ansehen)",parent=self.root)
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
            elif action=="measurement":
                r=filedialog.askopenfilename(title="JoMeasure-Messaufzeichnung",filetypes=[("Messdaten JSON","*.json")])
                if not r:return
                note=simpledialog.askstring("Messbeleg","Messaufbau, Betriebszustand und Zuordnung dokumentieren",parent=self.root)
                if not note:return
                if not messagebox.askyesno("Messbeleg","Datei dieser Werkstattakte zuordnen? Kein unabhängiger Kalibrierungsnachweis.",parent=self.root):return
                case=workshop.attach_measurement(case,r,note,confirmed=True)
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
    def repair_learning_open(self):
        p=filedialog.askopenfilename(title="Aktuelle private Werkstattakte",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            case=workshop.load(p)
            a=filedialog.askopenfilename(title="Zugeordneter Vorher-Bericht",filetypes=[("JSON","*.json")])
            if not a:return {"status":"cancelled"}
            b=filedialog.askopenfilename(title="Zugeordneter Nachher-Bericht",filetypes=[("JSON","*.json")])
            if not b:return {"status":"cancelled"}
            ecu=simpledialog.askstring("Prüfbefund","Exakte Steuergeräteadresse",parent=self.root)
            code=simpledialog.askstring("Prüfbefund","Fehlercode aus Vorher-Bericht",parent=self.root)
            if not ecu or not code:return {"status":"cancelled"}
            note=simpledialog.askstring("Vergleich","Vergleichbare Betriebsbedingungen beschreiben",parent=self.root)
            if not note:return {"status":"cancelled"}
            outcome=simpledialog.askstring("Beobachtetes Fehlerbild","resolved (behoben), persists (weiter vorhanden), uncertain (unklar)",parent=self.root)
            if not outcome:return {"status":"cancelled"}
            if not messagebox.askyesno("Vergleich bestätigen","Gleiches Fahrzeug, vergleichbare Betriebsbedingungen und tatsächliches Ergebnis dokumentiert?",parent=self.root):return {"status":"cancelled"}
            r=repair_learning.review(case,a,b,ecu=ecu.strip().upper(),code=code.strip().upper(),conditions_note=note,observed_outcome=outcome.strip(),confirmed=True)
            out=repair_learning.save(r,default_path().parent/"repair-learning")
            return {**r,"private_review_file":str(out)}
        self.safe(run)
    def repair_learning_search(self):
        i=self.vehicle.current()
        if i<0:
            messagebox.showinfo("JoDiag","Zuerst Fahrzeug auswählen");return
        code=simpledialog.askstring("Reparaturerfahrungen","Exakter Fehlercode",parent=self.root)
        if code:self.safe(lambda:repair_learning.find(default_path().parent/"repair-learning",self.vehicles[i]["id"],code.strip().upper()))
    def repair_document_context(self):
        p=filedialog.askopenfilename(title="Privates Wissensverzeichnis",filetypes=[("JSON","*.json")])
        if not p:return
        query=simpledialog.askstring("Dokumentreferenzen","Suchbegriff, z. B. Netzteil, Messpunkt",parent=self.root)
        if query:self.safe(lambda:repair_learning.document_context(knowledge_store.load(p),query))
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
    def auto_identify(self):
        try:AutoDialog(self.root,self.accept_identity)
        except Exception as exc:messagebox.showerror("Fahrzeugerkennung",str(exc),parent=self.root)
    def accept_identity(self,result):
        if result.get("status")=="cancelled":return
        try:
            # Do not silently carry a prior vehicle's measurement data into a new identity.
            previous=self.vehicle.current()
            self.obd_data=None;self.obd_source=None;self.series=[];self.vehicle.set("")
            match=auto_vehicle.match_vehicle(result,self.vehicles,vin_links.load())
            if match["status"]=="local_match":
                i=next(i for i,v in enumerate(self.vehicles) if v["id"]==match["vehicle"]["id"])
                self.vehicle.current(i)
            elif match["status"]=="unknown_vin" and result.get("vin_method")=="zoe_uch_2181":
                messagebox.showinfo("Zoe erkannt","FIN stimmt mit der lokalen Zoe-Referenz überein. Fahrzeugzuordnung separat anhand der FIN am Fahrzeug bestätigen.",parent=self.root)
            elif match["status"]=="unknown_vin" and (0<=previous<len(self.vehicles) or len(self.vehicles)==1):
                if previous<0:previous=0
                candidate=self.vehicles[previous]
                if messagebox.askyesno("FIN privat zuordnen",f"FIN {result['vin']} dem lokalen Fahrzeug {candidate['name']} zuordnen? Nur bestätigen, wenn die FIN am Fahrzeug geprüft wurde.",parent=self.root):
                    if candidate.get("vin") not in (None,"",result["vin"]):raise ValueError("FIN widerspricht Fahrzeugliste")
                    vin_links.link(result["vin"],candidate["id"],confirmed=True)
                    self.vehicle.current(previous)
                    match=auto_vehicle.match_vehicle(result,self.vehicles,vin_links.load())
            i=self.vehicle.current()
            if i>=0:
                self.fields["Projekt"].delete(0,"end");self.fields["Projekt"].insert(0,self.vehicles[i].get("project") or "")
            else:self.fields["Projekt"].delete(0,"end")
            result={**result,"Lokale Zuordnung":match,"Hinweis":"FIN aus Steuergerät; Modell nur aus bestätigter lokaler Zuordnung. Kein vollständiger Steuergerätescan, keine Cloud-Abfrage."}
            identity_rows={r["ecu"]:r for r in result.get("fallback_results",[])}
            result["Diagnosewege"]=workshop_flow.identified(result,self.vehicles,vin_links.load(),default_path().parent/"reference-sources")
            result["Steuergeräteübersicht"]=[{"Adresse":a,"Kommunikation":"Standard-OBD bestätigt" if a in result.get("ecus",[]) else "Gezielte Renault-Antwort bestätigt",
                "Identifikationskennungen":identity_rows.get(a,{}).get("identifiers"),
                "FIN-Prüfung":identity_rows.get(a,{}).get("status","nicht separat geprüft"),
                "Fehlerspeicher":"noch nicht abgefragt"} for a in sorted(set(result.get("ecus",[]))|set(identity_rows))]
            self.show(result)
        except Exception as exc:
            self.show(result);messagebox.showerror("FIN-Zuordnung",str(exc),parent=self.root)
    def connect(self):
        ConnectDialog(self.root,self.accept_recording)
    def accept_recording(self,rows):
        self.obd_data=None;self.obd_source=None;self.series=[]
        self.series=obd_series(rows)
        self.obd_data=rows;self.obd_source="live_recording"
        self.show(rows)
    def icarsoft_compare(self):
        a=filedialog.askopenfilename(title="Älterer iCarsoft-Bericht",filetypes=[("Diagnosehistorie","*.log")])
        if not a:return
        b=filedialog.askopenfilename(title="Neuerer iCarsoft-Bericht",filetypes=[("Diagnosehistorie","*.log")])
        if not b:return
        def run():
            r=icarsoft_history.compare(a,b)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            return r
        self.safe(run)
    def compatibility_review(self):
        p=filedialog.askopenfilename(title="Privater Clio-Gesamtscan",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            from . import renault_vin
            profiles=renault_vin.load_abs()
            if len(profiles)!=1:raise ValueError("Lokales Clio-Referenzprofil erforderlich")
            profile=profiles[0]
            paths=[profile["source"]]
            extra=filedialog.askopenfilename(title="Zweites lokales DDT-Archiv (optional)",filetypes=[("ZIP","*.zip")])
            if extra and extra not in paths:paths.append(extra)
            result=compatibility.review(p,profile,paths)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            return result
        self.safe(run)
    def scan_review(self):
        p=filedialog.askopenfilename(title="Lokaler ECU-Adressvergleich",filetypes=[("ECU-Vergleich","*.json")])
        if not p:return
        def run():
            q=Path(p)
            if q.stat().st_size>ecu_catalog.MAX_BYTES:raise ValueError("Vergleich zu groß")
            report=json.loads(q.read_text(encoding="utf-8-sig"))
            if isinstance(report,dict) and "comparison" in report:report=report["comparison"]
            result=scan_plan.build(report)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            return result
        self.safe(run)
    def hypothesis_simulation(self):
        choice=simpledialog.askstring("Hypothesenprüfung","Synthetisches Fehlerbild: "+", ".join(dynamic_lab.SCENARIOS),parent=self.root,initialvalue="motor_idle_trim")
        if not choice:return
        def run():
            data=dynamic_lab.make(choice.strip())
            result=hypothesis_lab.from_dynamic(data)
            index=None
            if messagebox.askyesno("Simulationswissen","Passenden privaten Wissensindex als Lesekontext hinzufügen? Reale Referenzen bleiben von der Simulation getrennt.",parent=self.root):
                index=self._knowledge_index()
                result=knowledge_bridge.attach(result,index,include_general=True)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            for _ in range(12):
                self.show(result)
                tests=result["next_tests"]
                if not tests:break
                options="\n".join(t["test"]+": "+t["name"] for t in tests)
                test=simpledialog.askstring("Nächste simulierte Messung","Rangfolge nach Unterscheidbarkeit / Testaufwand. Abbrechen beendet die Bewertung.\n"+options,parent=self.root,initialvalue=tests[0]["test"])
                if test is None:break
                selected=next((t for t in tests if t["test"]==test.strip()),None)
                if selected is None:raise ValueError("Keine auswählbare Messung")
                outcome=simpledialog.askstring("Synthetisches Messergebnis",", ".join(selected["possible_observations"]+["unknown"]),parent=self.root,initialvalue="unknown")
                if outcome is None:break
                result=hypothesis_lab.review(result["model"],result["observations"]+[hypothesis_lab.evidence(selected["test"],outcome.strip(),"manually entered synthetic result")])
                if index is not None:result=knowledge_bridge.attach(result,index,include_general=True)
            return result
        self.safe(run)
    def hypothesis_repeat(self):
        a=simpledialog.askstring("Wiederholungsprüfung","Synthetisches Ausgangsbild: "+", ".join(dynamic_lab.SCENARIOS),parent=self.root,initialvalue="motor_idle_trim")
        if not a:return
        b=simpledialog.askstring("Wiederholungsprüfung","Synthetisches Vergleichsbild",parent=self.root,initialvalue="motor_normal")
        if not b:return
        def run():
            before=dynamic_lab.make(a.strip());after=dynamic_lab.make(b.strip())
            model=hypothesis_lab.from_dynamic(before)["model"]
            confirmed=messagebox.askyesno("Prüfbedingungen","Vergleichbare simulierte Prüfbedingungen bestätigen? Die Software prüft zusätzlich die Kontrollkanäle.",parent=self.root)
            result=hypothesis_lab.repeat(model,before,after,conditions_confirmed=confirmed)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            return result
        self.safe(run)
    def dynamic_simulation(self):
        choice=simpledialog.askstring("Dynamische Fehlersimulation","Nur synthetische Daten: "+", ".join(dynamic_lab.SCENARIOS),parent=self.root,initialvalue="ev_cell_drop")
        if not choice:return
        def run():
            r=dynamic_lab.run(choice.strip())
            self.obd_data=None;self.obd_source=None
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            self.series=[Series("SIMULATION / "+s["label"],s["unit"],s["axis"],tuple(tuple(p) for p in s["points"])) for s in r["series"]]
            return r
        self.safe(run)
    def recorded_replay_open(self):
        p=filedialog.askopenfilename(title="Privates iCarsoft-SCN-Protokoll",filetypes=[("SCN-Aufzeichnung","*.bin")])
        if not p:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            return recorded_replay.load(p)
        self.safe(run)
    def scan_simulation(self):
        model=simpledialog.askstring("Virtueller Gesamtscan","Nur Simulation: "+", ".join(virtual_scan.MODELS),parent=self.root,initialvalue="zoe_sim")
        if not model:return
        scenario=simpledialog.askstring("Simulationsfall",", ".join(virtual_scan.SCENARIOS),parent=self.root,initialvalue="normal")
        if not scenario:return
        def run():
            result=virtual_scan.run(model.strip(),scenario.strip())
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            return result
        self.safe(run)
    def obdb_payload_review(self):
        ref=simpledialog.askstring("OBDb-Quelle","Quellen-ID: obdb_sae_j1979 oder obdb_zoe_default",parent=self.root)
        if not ref:return
        p=filedialog.askopenfilename(title="Lokale OBDb-Referenzdatei",filetypes=[("Signalset","*.json")])
        if not p:return
        def run():
            profile=obdb_decode.load(p,ref.strip())
            if not messagebox.askyesno("Offline-Messwert","Eine ausdrücklich zugeordnete Antwort dekodieren? Andernfalls nur Definitionen anzeigen.",parent=self.root):
                return profile
            fields=[]
            for title in ("Anfrage-ID (hex)","Antwort-ID (hex)","Dienst und Kennung (hex, ohne Leerzeichen)","Vollständige positive oder negative Antwort (Hex-Bytes mit Leerzeichen)"):
                value=simpledialog.askstring("Offline-Messwert",title,parent=self.root)
                if value is None:return profile
                fields.append(value.strip().upper())
            kind=simpledialog.askstring("Datenherkunft","simulation oder recorded_payload",parent=self.root)
            if kind is None:return profile
            if not messagebox.askyesno("Zuordnung bestätigen","Quelle, Adresspaar und Antwort gehören zusammen? Keine Prüfung der ECU-Version oder Fahrzeugkompatibilität.",parent=self.root):
                return profile
            return obdb_decode.decode(profile,*fields,scope_confirmed=True,kind=kind.strip())
        self.safe(run)
    def ecu_reference_review(self):
        refs=ecu_catalog.references()
        ref=simpledialog.askstring("ECU-Referenz","Quellen-ID: "+", ".join(r["id"] for r in refs),parent=self.root)
        if not ref:return
        p=filedialog.askopenfilename(title="Lokale Referenzdatei (festgelegte Version)",filetypes=[("Referenzen","*.csv *.json"),("Alle Dateien","*")])
        if not p:return
        def run():
            catalog=ecu_catalog.load_reference(p,ref.strip())
            if messagebox.askyesno("Adressabgleich","Mit einem lokal ausgewerteten SCN-Protokoll vergleichen? Nur bestätigen, wenn die Quelle zur gewählten Fahrzeugvariante passt. Beim OBDb-Standardprofil ist die Variante nicht verifiziert.",parent=self.root):
                q=filedialog.askopenfilename(title="SCN-Auswertung JSON",filetypes=[("SCN-Auswertung","*.json")])
                if q:
                    if Path(q).stat().st_size>ecu_catalog.MAX_BYTES:raise ValueError("SCN-Auswertung zu groß")
                    report=json.loads(Path(q).read_text(encoding="utf-8"))
                    return ecu_catalog.compare([catalog],ecu_catalog.observed_scn(report),scope=catalog["source"]["scope"],observation_kind="external_scn_report")
            return catalog
        self.safe(run)
    def icarsoft_scn_open(self):
        p=filedialog.askopenfilename(title="Privates Renault SCN-Protokoll",filetypes=[("Diagnoseprotokoll","*.bin")])
        if not p:return
        q=filedialog.askopenfilename(title="Zugehöriger Bericht (optional; Abbruch ohne FIN-Abgleich)",filetypes=[("Diagnosehistorie","*.log")])
        def run():
            r=icarsoft_scn.load(p,q or None)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("");self.fields["Projekt"].delete(0,"end")
            return r
        self.safe(run)
    def icarsoft_vin_review(self):
        p=filedialog.askopenfilename(title="Privates Renault SCN-Protokoll",filetypes=[("Diagnoseprotokoll","*.bin")])
        if not p:return
        q=filedialog.askopenfilename(title="Zugehöriger iCarsoft-Diagnosebericht",filetypes=[("Diagnosehistorie","*.log")])
        if not q:return
        self.safe(lambda:icarsoft_vin_evidence.load(p,q))
    def diagnostic_assignments(self):
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            return diagnostic_context.local_assignments()
        self.safe(run)
    def manufacturer_workbench_open(self):
        ManufacturerDialog(self.root)
    def function_registry_open(self):
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            r=function_registry.build(default_path().parent/"reference-sources",store=diagnostic_store.path())
            source=simpledialog.askstring("Quellenfilter","Quellen-ID (leer: Übersicht): "+", ".join(x["id"] for x in r["sources"]),parent=self.root)
            if source:
                selector=simpledialog.askstring("Funktionsfilter","Optional: exakter Leseselektor",parent=self.root)
                return function_registry.search(r,source.strip(),selector.strip() if selector and selector.strip() else None)
            return {**r,"groups":[{k:v for k,v in g.items() if k!="functions"} for g in r["groups"]]}
        self.safe(run)
    def recording_quality_open(self):
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            return function_registry.recording_review()
        self.safe(run)
    def diagnostic_sources(self):
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            return diagnostic_context.overview()
        self.safe(run)
    def diagnostic_store_import(self):
        p=filedialog.askdirectory(title="Privater iCarsoft-Historienordner")
        if not p:return
        def run():
            r=diagnostic_store.import_reports(p)
            q=filedialog.askdirectory(title="Optional: Ordner mit iCarsoft-Aufzeichnungen")
            if q:r["recording_import"]=diagnostic_store.import_recordings(q)
            self.obd_data=None;self.obd_source=None;self.series=[]
            return r
        self.safe(run)
    def diagnostic_store_search(self):
        brand=simpledialog.askstring("Historische Fehlercodes","Herstellerkennung aus der Historie (z. B. 0x1C)",parent=self.root)
        if not brand:return
        code=simpledialog.askstring("Historische Fehlercodes","Exakter Fehlercode aus dem Testerbericht",parent=self.root)
        if not code:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            return diagnostic_store.search(brand,code)
        self.safe(run)
    def icarsoft_batch_open(self):
        p=filedialog.askdirectory(title="Privater iCarsoft-Historienordner")
        if not p:return
        def run():
            r=icarsoft_import.batch(p)
            r['private_corpus_path']=str(icarsoft_import.save_corpus(r))
            self.obd_data=None;self.obd_source=None;self.series=[]
            return r
        self.safe(run)
    def icarsoft_export_open(self):
        p=filedialog.askopenfilename(title="iCarsoft-Aufzeichnung",filetypes=[("Export","*.csv *.dat")])
        if not p:return
        def run():
            q=Path(p)
            if q.suffix.lower()==".csv":r=icarsoft_import.csv_record(q)
            elif q.name.startswith("datastream_"):r=icarsoft_import.stream(q.parent.parent if q.parent.name=="data" else q.parent)
            else:r=icarsoft_import.table(q)
            self.obd_data=None;self.obd_source=None
            self.series=icarsoft_import.series(r) if "frames" in r else []
            if "frames" in r:
                r["reference_summary"]=icarsoft_import.reference_summary(r)
            return r
        self.safe(run)
    def icarsoft_history_open(self):
        p=filedialog.askopenfilename(title="Privater iCarsoft-Diagnosebericht",filetypes=[("Diagnosehistorie","*.log"),("Alle Dateien","*")])
        if not p:return
        def run():
            r=icarsoft_history.load(p,multi_brand=True)
            self.obd_data=None;self.obd_source=None;self.series=[]
            self.vehicle.set("")
            self.fields["Projekt"].delete(0,"end")
            return r
        self.safe(run)
    def recording(self):
        p=filedialog.askopenfilename(filetypes=[("JoDiag JSONL","*.jsonl")])
        if p:self.safe(lambda:self.read_obd(p,replay_recording))
    def show(self,value):
        self.update_metrics()
        self.results.show(value,self.series)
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
    def oem_replay_open(self):
        p=filedialog.askopenfilename(title="OEM-Transaktionsaufzeichnung",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            profile=None
            if messagebox.askyesno("Referenz", "Explizit passende lokale OBDb-Referenz zur Messwertdekodierung auswählen?",parent=self.root):
                ref=simpledialog.askstring("Quelle","Exakte Referenz-ID",parent=self.root)
                q=filedialog.askopenfilename(title="Lokale OBDb-Referenz",filetypes=[("JSON","*.json")])
                if not ref or not q:raise ValueError("Referenz nicht ausgewählt")
                profile=obdb_decode.load(q,ref.strip())
            return oem_recordings.load(p,profile)
        self.safe(run)
    def ev_workshop_open(self):
        p=filedialog.askopenfilename(title="Normierte EV-Aufzeichnung",filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            data=ev.load(p);self.series=ev.series(data)
            return ev_workshop.analyze(data)
        self.safe(run)
    def rdks_history_open(self):
        paths=filedialog.askopenfilenames(title="Private JoRDKS-Archive",filetypes=[("JSON / JSONL","*.json *.jsonl")])
        if not paths:return
        def run():
            self.obd_data=None;self.obd_source=None;self.series=[]
            r=rdks_history.history(paths)
            if r["sensors"] and messagebox.askyesno("Radzuordnung","Manuell überprüfte Sensorpositionen für einen Radsatz dokumentieren? Keine Fahrzeugprogrammierung.",parent=self.root):
                vehicle=simpledialog.askstring("Fahrzeug","Lokale Fahrzeug-ID",parent=self.root)
                wheelset=simpledialog.askstring("Radsatz","Bezeichnung (z.B. Winter)",parent=self.root)
                if not vehicle or not wheelset:return r
                entry=simpledialog.askstring("Radzuordnung","VL=ID, VR=ID, HL=ID, HR=ID; nur bestätigte Positionen. Beobachtete IDs: "+", ".join(s["id"] for s in r["sensors"]),parent=self.root)
                note=simpledialog.askstring("Prüfbeleg","Wie wurden die Positionen überprüft?",parent=self.root)
                if not entry or not note:return r
                pairs=[x.strip().upper().split("=") for x in entry.split(",")]
                if any(len(x)!=2 for x in pairs) or len({x[0].strip() for x in pairs})!=len(pairs):raise ValueError("Ungültige Radpositionen")
                record=rdks_history.mapping(r,vehicle.strip(),wheelset,{k.strip():v.strip() for k,v in pairs},confirmed=True,note=note)
                p=filedialog.asksaveasfilename(title="Private Zuordnung speichern",defaultextension=".json",filetypes=[("JSON","*.json")])
                if p:rdks_history.save(p,record);r["operator_mapping"]=record
            return r
        self.safe(run)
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
