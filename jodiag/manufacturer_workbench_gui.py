"""Private source-separated manufacturer navigation, no vehicle transport."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
from . import manufacturer_workbench as work,diagnostic_store,fleet,variant_plan,oem_recordings
from .ui_results import ResultView

class ManufacturerDialog:
    def __init__(self,parent,folder=None,store=None):
        self.folder=Path(folder) if folder is not None else fleet.default_path().parent/"reference-sources"
        self.store=Path(store) if store is not None else diagnostic_store.path()
        self.ddt_paths=();self.projects=();self.rdks_paths=()
        self.window=tk.Toplevel(parent);self.window.title("JoDiag | Herstellerdiagnose – Quellenübersicht");self.window.geometry("1120x750")
        top=ttk.Frame(self.window,padding=10);top.pack(fill="x")
        ttk.Label(top,text="Herstellerdiagnose – Steuergeräte und Datenquellen",style="Title.TLabel").pack(anchor="w")
        ttk.Label(top,text="Offline-Referenzen und historische Befunde; keine automatische Fahrzeugverbindung.").pack(anchor="w")
        bar=ttk.Frame(top);bar.pack(fill="x",pady=6)
        for title,callback in (("DDT-Index hinzufügen",self.add_ddt),("JoRDKS-Archive auswählen",self.add_rdks),("ECU-Identität abgleichen",self.identity),("Varianten-Prüfplan",self.plan),("Neu laden",self.refresh)):
            ttk.Button(bar,text=title,command=callback).pack(side="left",padx=4)
        self.status=tk.StringVar();ttk.Label(top,textvariable=self.status,wraplength=1050).pack(anchor="w")
        pane=ttk.Panedwindow(self.window,orient="horizontal");pane.pack(fill="both",expand=True,padx=10,pady=8)
        left=ttk.Frame(pane);right=ttk.Frame(pane);pane.add(left,weight=1);pane.add(right,weight=3)
        self.nav=ttk.Treeview(left,show="tree",selectmode="browse");self.nav.pack(fill="both",expand=True,side="left")
        scroll=ttk.Scrollbar(left,orient="vertical",command=self.nav.yview);scroll.pack(side="right",fill="y");self.nav.configure(yscrollcommand=scroll.set)
        self.results=ResultView(right);self.nav.bind("<<TreeviewSelect>>",self.select)
        self.refresh()
    def refresh(self):
        try:r=work.build(self.folder,store=self.store,ddt_paths=self.ddt_paths,projects=self.projects,rdks_paths=self.rdks_paths)
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.window);return
        self.report=r;self.nav.delete(*self.nav.get_children());self.nav.insert("","end",iid="overview",text="Gesamtübersicht")
        self.nav.insert("","end",iid="categories",text="Fahrzeugsysteme",open=True)
        for k,v in r["categories"].items():self.nav.insert("categories","end",iid="cat:"+k,text=f"{v['label']} ({v['ddt_groups']}/{v['historical_groups']})")
        self.nav.insert("","end",iid="sources",text="Referenzquellen",open=True)
        for src in r["reference_sources"]:self.nav.insert("sources","end",iid="src:"+src["id"],text=f"{src['scope']} ({src['function_count']})")
        self.nav.insert("","end",iid="recordings",text="iCarsoft-Aufzeichnungen")
        self.nav.insert("","end",iid="unresolved",text="Ungeklärte Adressen")
        self.nav.insert("","end",iid="readiness",text="Messwertdefinitionen – Abdeckung")
        count=r["historical_store"]
        self.status.set(f"{len(r['reference_sources'])} Referenzquellen | {r['reference_function_count']} Funktionsmetadaten | "+(f"{count['reports']} historische Berichte" if count else "Lokale iCarsoft-Datenbank fehlt"))
        self.nav.selection_set("overview");self.select()
    def select(self,event=None):
        selected=self.nav.selection()
        if not selected or not hasattr(self,"report"):return
        k=selected[0];r=self.report
        if k.startswith("cat:"):data=work.select(r,"category",k[4:])
        elif k.startswith("src:"):data=work.select(r,"source",k[4:])
        elif k=="recordings":data=r["recording_inventory"]
        elif k=="unresolved":data=r["unresolved_addresses"]
        elif k=="readiness":data=oem_recordings.reference_readiness(self.folder)
        elif k=="categories":data=r["categories"]
        elif k=="sources":data=[{k:v for k,v in s.items() if k!="groups"} for s in r["reference_sources"]]
        else:data={"note":r["note"],"categories":r["categories"],"reference_group_count":r["reference_group_count"],"reference_function_count":r["reference_function_count"],"historical_store":r["historical_store"],"rdks_records":r["rdks"]["records"],"rdks_errors":r["rdks"]["errors"]}
        self.results.show(data,[])
    def add_ddt(self):
        files=filedialog.askopenfilenames(parent=self.window,title="Lokale DDT-Indexdateien (maximal acht)",filetypes=[("DDT-Index","*.xml *.zip")])
        if not files:return
        try:default=", ".join(sorted({v["project"] for v in fleet.load_fleet() if v.get("project")}))
        except (ValueError,OSError):default=""
        projects=simpledialog.askstring("DDT-Projekte","Exakte Projektkennungen, Komma getrennt:",initialvalue=default,parent=self.window)
        if not projects:return
        self.ddt_paths=files;self.projects=tuple(x.strip() for x in projects.split(",") if x.strip());self.refresh()
    def add_rdks(self):
        files=filedialog.askopenfilenames(parent=self.window,title="Private JoRDKS-Aufzeichnungen",filetypes=[("RDKS-Archiv","*.json *.jsonl")])
        if files:self.rdks_paths=files;self.refresh()

    def identity(self):
        if not self.ddt_paths:messagebox.showinfo("JoDiag","Zuerst DDT-Index auswählen.",parent=self.window);return
        scope=simpledialog.askstring("ECU-Identität","Projekt, Funktionsgruppe, KWP-Adresse (Hex), durch Komma getrennt",parent=self.window)
        if not scope:return
        p=filedialog.askopenfilename(parent=self.window,title="Abgeschlossene ECU-Identifikationsaufzeichnung",filetypes=[("JSONL","*.jsonl")])
        if not p:return
        try:
            project,group,address=(x.strip() for x in scope.split(","))
            self.results.show(work.identity_review(self.ddt_paths,project,group,address.upper(),p),[])
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.window)

    def plan(self):
        if not self.ddt_paths:messagebox.showinfo("JoDiag","Zuerst DDT-Index auswählen.",parent=self.window);return
        project=simpledialog.askstring("Fahrzeugprojekt","Exakte Projektkennung",initialvalue=self.projects[0] if self.projects else "",parent=self.window)
        if not project:return
        addresses=simpledialog.askstring("Beobachtete Adressen","Optional bereits beobachtete logische Adressen, Komma getrennt",parent=self.window)
        if addresses is None:return
        try:self.results.show(variant_plan.build(self.ddt_paths,project.strip(),observed=[a.strip().upper() for a in addresses.split(",") if a.strip()]),[])
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.window)
