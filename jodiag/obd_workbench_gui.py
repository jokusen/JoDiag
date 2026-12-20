"""Offline-only visual inventory view with local report export."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from . import obd_workbench
from .ui_results import ResultView

STATUS={"fault_observed":"Fehlercode gemeldet","no_confirmed_codes_observed":"Keine bestätigten Codes gemeldet","fault_status_unknown":"Fehlerstatus unbekannt"}
class WorkbenchDialog:
    def __init__(self,parent,report):
        self.report=report
        self.window=tk.Toplevel(parent);self.window.title("JoDiag | OBD2-Diagnoseübersicht");self.window.geometry("1080x700")
        top=ttk.Frame(self.window,padding=10);top.pack(fill="x")
        ttk.Label(top,text="Antwortende Steuergeräte – standardisierte OBD2-Diagnose",style="Title.TLabel").pack(anchor="w")
        ttk.Label(top,text="Keine vollständige Steuergeräteidentifikation oder Fahrzeugfreigabe.").pack(anchor="w")
        bar=ttk.Frame(top);bar.pack(fill="x",pady=6)
        ttk.Button(bar,text="Druckbericht speichern",command=self.export).pack(side="left",padx=4)
        ttk.Button(bar,text="Vorher / Nachher vergleichen",command=self.compare).pack(side="left",padx=4)
        ttk.Button(bar,text="Gesamtübersicht",command=self.overview).pack(side="left",padx=4)
        ttk.Label(top,text="Empfohlene Live-PIDs: "+(", ".join(report["measurement_plan"]["selected"]) or "keine")).pack(anchor="w")
        panel=ttk.Frame(self.window,padding=10);panel.pack(fill="x")
        self.table=ttk.Treeview(panel,columns=("ecu","state","confirmed","pending","permanent","ready"),show="headings",height=6)
        for k,title,width in (("ecu","Adresse",110),("state","Befund",260),("confirmed","Bestätigt",100),("pending","Ausstehend",100),("permanent","Permanent",100),("ready","Readiness offen",120)):
            self.table.heading(k,text=title);self.table.column(k,width=width,minwidth=70)
        self.table.pack(side="left",fill="x",expand=True)
        sb=ttk.Scrollbar(panel,orient="vertical",command=self.table.yview);sb.pack(side="right",fill="y");self.table.configure(yscrollcommand=sb.set)
        self.table.tag_configure("fault_observed",foreground="#9C2626")
        self.table.tag_configure("fault_status_unknown",foreground="#805B12")
        for i,e in enumerate(report["ecus"]):
            nums=[str(len(e["faults"][k]["codes"])) if e["faults"][k]["codes"] is not None else "—" for k in ("confirmed","pending","permanent")]
            ready=str(e["readiness_counts"]["incomplete"]) if e["readiness_status"]=="ok" else "—"
            self.table.insert("","end",iid=str(i),values=(e["address"],STATUS[e["status"]],*nums,ready),tags=(e["status"],))
        details=ttk.Frame(self.window,padding=(10,0,10,10));details.pack(fill="both",expand=True)
        self.results=ResultView(details);self.table.bind("<<TreeviewSelect>>",self.select)
        self.overview()
    def overview(self):
        self.results.show(self.report,[])
    def select(self,event=None):
        items=self.table.selection()
        if not items:return
        self.results.show(self.report["ecus"][int(items[0])],[])
    def export(self):
        p=filedialog.asksaveasfilename(parent=self.window,defaultextension=".html",filetypes=[("Druckbericht","*.html")])
        if not p:return
        try:obd_workbench.save_html(p,self.report);messagebox.showinfo("JoDiag","Privater Druckbericht gespeichert.",parent=self.window)
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.window)
    def compare(self):
        p=filedialog.askopenfilename(parent=self.window,title="Spätere OBD2-Inventur auswählen",filetypes=[("JSONL","*.jsonl")])
        if not p:return
        if not messagebox.askyesno("Vergleich","Geladene Aufnahme ist vorher, neue Aufnahme nachher; gleiches Fahrzeug und vergleichbare Betriebsbedingungen?",parent=self.window):return
        conditions=simpledialog.askstring("Prüfbedingungen","Betriebsbedingungen und Vergleichsgrundlage dokumentieren:",parent=self.window)
        if not conditions:return
        try:self.results.show(obd_workbench.compare(self.report,obd_workbench.load(p),confirmed=True,conditions=conditions),[])
        except Exception as exc:messagebox.showerror("JoDiag",str(exc),parent=self.window)
