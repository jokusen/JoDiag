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
from . import canze_catalog, oem_dtc, quality, test_report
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
        row=ttk.Frame(f);row.pack(fill="x")
        ttk.Button(row,text="Datenbank hinzufügen",command=self.add).pack(side="left")
        ttk.Button(row,text="Übersetzungsabdeckung",command=self.audit).pack(side="left")
        ttk.Button(row,text="RDKS-Archiv importieren",command=self.rdks).pack(side="left")
        ttk.Button(row,text="OBD-Protokoll importieren",command=self.obd).pack(side="left")
        ttk.Button(row,text="ECU-Liste vergleichen",command=self.batch).pack(side="left")
        fleetbar=ttk.Frame(f);fleetbar.pack(fill="x",pady=4)
        ttk.Button(fleetbar,text="Fahrzeugliste laden",command=self.fleet).pack(side="left")
        self.vehicle=ttk.Combobox(fleetbar,state="readonly",width=48)
        self.vehicle.pack(side="left",padx=4)
        self.vehicle.bind("<<ComboboxSelected>>",self.select_vehicle)
        ttk.Button(fleetbar,text="Autogas-CSV auswerten",command=self.lpg).pack(side="left")
        extra=ttk.Frame(f);extra.pack(fill="x",pady=4)
        ttk.Button(extra,text="CAN-Protokoll importieren",command=self.can).pack(side="left")
        ttk.Button(extra,text="Live-Aufzeichnung öffnen",command=self.recording).pack(side="left")
        ttk.Button(extra,text="Messwertverlauf",command=self.chart).pack(side="left")
        ttk.Button(extra,text="Verbinden / prüfen",command=self.connect).pack(side="left")
        ttk.Button(extra,text="Schnittstellen",command=lambda:self.show(profiles())).pack(side="left")
        reports=ttk.Frame(f);reports.pack(fill="x",pady=4)
        ttk.Button(reports,text="Fehlercodes erklären",command=self.dtc).pack(side="left")
        ttk.Button(reports,text="Diagnosebericht speichern",command=self.save_diagnostic_report).pack(side="left")
        ttk.Button(reports,text="Diagnosehistorie",command=self.history).pack(side="left")
        ttk.Button(reports,text="Messwertvergleich",command=self.multi_chart).pack(side="left")
        specialized=ttk.Frame(f);specialized.pack(fill="x",pady=4)
        ttk.Button(specialized,text="Renault-Projektübersicht",command=self.renault).pack(side="left")
        ttk.Button(specialized,text="Autogas-CSV zuordnen",command=self.lpg_mapped).pack(side="left")
        sources=ttk.Frame(f);sources.pack(fill="x",pady=4)
        ttk.Button(sources,text="Zoe / EV Messdaten",command=self.ev_data).pack(side="left")
        ttk.Button(sources,text="JoMeasure-Datei",command=self.measure_data).pack(side="left")
        ttk.Button(sources,text="Bericht druckbar exportieren",command=self.print_report).pack(side="left")
        testbar=ttk.Frame(f);testbar.pack(fill="x",pady=4)
        ttk.Button(testbar,text="CanZE-Feldprotokoll",command=self.canze).pack(side="left")
        ttk.Button(testbar,text="CanZE-Fahrprotokoll",command=self.canze_drive).pack(side="left")
        ttk.Button(testbar,text="Diagnose-Simulation (offline)",command=self.simulate).pack(side="left")
        lab=ttk.Frame(f);lab.pack(fill="x",pady=4)
        ttk.Button(lab,text="CanZE-Signalkatalog",command=self.signal_catalog).pack(side="left")
        ttk.Button(lab,text="Messwertprüfung",command=self.check_measurements).pack(side="left")
        ttk.Button(lab,text="Hersteller-Fehlercode",command=self.oem_lookup).pack(side="left")
        ttk.Button(lab,text="Testbericht speichern",command=self.save_test_report).pack(side="left")
        ttk.Button(lab,text="Testberichte vergleichen",command=self.compare_test_reports).pack(side="left")
        self.listbox=tk.Listbox(f,height=4);self.listbox.pack(fill="x",pady=5)
        row=ttk.Frame(f);row.pack(fill="x")
        self.fields={}
        for name,default in [("Projekt","x65"),("Gruppe","Injection"),("Diag",""),("Supplier",""),("Soft",""),("Version","")]:
            ttk.Label(row,text=name).pack(side="left")
            ent=ttk.Entry(row,width=10);ent.insert(0,default);ent.pack(side="left",padx=3);self.fields[name]=ent
        ttk.Button(row,text="Vergleichen",command=self.match).pack(side="left")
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
