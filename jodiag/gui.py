"""JoDiag desktop viewer with explicit experimental connection dialog."""
import json
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from .catalog import inspect,coverage
from .database import load,compare
from .ddt_preview import german
from .rdks import sample
from .obd_replay import import_log
from .identify import report
from .fleet import load_fleet,describe,default_path
from .lpg import load_csv,summarize
from .can_replay import import_log as import_can
from .telemetry import lpg_series,obd_series
from .interfaces import profiles
from .live import replay_recording
from .chart import Chart
from .connect_gui import ConnectDialog

class App:
    def __init__(self,root):
        self.root=root
        root.title("JoDiag – Diagnose")
        root.geometry("1000x640")
        self.paths=[]
        self.series=[]
        self.vehicles=[]
        f=ttk.Frame(root,padding=12); f.pack(fill="both",expand=True)
        ttk.Label(f,text="JoDiag | Datenbank & Messwerte",font=("TkDefaultFont",16,"bold")).pack(anchor="w")
        ttk.Label(f,text="Lokale Auswertung | Experimentelle Leseverbindung separat | Keine Codierung").pack(anchor="w",pady=6)
        row=ttk.Frame(f);row.pack(fill="x")
        ttk.Button(row,text="Datenbank hinzufügen",command=self.add).pack(side="left")
        ttk.Button(row,text="Übersetzungsabdeckung",command=self.audit).pack(side="left")
        ttk.Button(row,text="RDKS-JSON importieren",command=self.rdks).pack(side="left")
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
                rows=load_csv(p);self.series=lpg_series(rows)
                return summarize(rows)
            self.safe(run)
    def chart(self):
        try:Chart(self.root,self.series)
        except Exception as e:messagebox.showerror("JoDiag",str(e))
    def read_obd(self,path,loader):
        rows=loader(path)
        self.series=obd_series(rows)
        return rows
    def can(self):
        p=filedialog.askopenfilename(filetypes=[("CAN JSON","*.json")])
        if p:self.safe(lambda:self.read_obd(p,import_can))
    def connect(self):
        ConnectDialog(self.root,self.accept_recording)
    def accept_recording(self,rows):
        self.series=obd_series(rows)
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
    def rdks(self):
        p=filedialog.askopenfilename(filetypes=[("JSON","*.json")])
        if not p:return
        def run():
            q=Path(p)
            if q.stat().st_size>16*1024*1024:raise ValueError("JSON too large")
            data=json.loads(q.read_text(encoding="utf-8"))
            return [sample(x) for x in data] if isinstance(data,list) else sample(data)
        self.safe(run)
def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
