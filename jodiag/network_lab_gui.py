"""One-window synthetic workshop test browser."""
import tkinter as tk
from tkinter import ttk,messagebox
from . import network_lab,combination_lab,exploration_lab
from .ui_results import ResultView

class NetworkDialog:
    def __init__(self,parent):
        self.window=tk.Toplevel(parent);self.window.title("JoDiag | Virtuelle Werkstatt");self.window.geometry("1080x700")
        top=ttk.Frame(self.window,padding=10);top.pack(fill="x")
        ttk.Label(top,text="Virtuelles Fahrzeugnetz und Messbox",style="Title.TLabel").pack(anchor="w")
        ttk.Label(top,text="Ausschließlich erfundene Testdaten. Kein Fahrzeugzugriff.",wraplength=950).pack(anchor="w")
        bar=ttk.Frame(top);bar.pack(fill="x",pady=8)
        self.choice=ttk.Combobox(bar,values=network_lab.SCENARIOS,state="readonly");self.choice.set(network_lab.SCENARIOS[0]);self.choice.pack(side="left")
        ttk.Button(bar,text="Szenario prüfen",command=self.single).pack(side="left",padx=5)
        ttk.Button(bar,text="Alle Szenarien",command=self.all).pack(side="left",padx=5)
        ttk.Button(bar,text="Kombinationsmatrix",command=self.matrix).pack(side="left",padx=5)
        ttk.Button(bar,text="Exploration",command=self.explore).pack(side="left",padx=5)
        self.status=tk.StringVar(value="Bereit");ttk.Label(bar,textvariable=self.status).pack(side="left",padx=10)
        body=ttk.Frame(self.window,padding=10);body.pack(fill="both",expand=True)
        self.results=ResultView(body)
    def single(self):
        try:
            r=network_lab.run(self.choice.get());self.status.set("Bestanden" if r["passed"] else "Fehler")
            from .telemetry import Series
            self.results.show(r,[Series(s["label"],s["unit"],s["axis"],tuple(tuple(p) for p in s["points"])) for s in r.get("series",[])])
        except Exception as exc:messagebox.showerror("QualityLab",str(exc),parent=self.window)
    def all(self):
        try:
            r=network_lab.run_all();self.status.set(f"{sum(x['passed'] for x in r)}/{len(r)} bestanden");self.results.show(r,[])
        except Exception as exc:messagebox.showerror("QualityLab",str(exc),parent=self.window)

    def matrix(self):
        try:
            rows=combination_lab.run_all();coverage=combination_lab.coverage(rows)
            self.status.set(f"{coverage['passed']}/{coverage['expected']} bestanden")
            self.results.show({"coverage":coverage,"failures":[r for r in rows if not r["passed"]],"hardware_access":False},[])
        except Exception as exc:messagebox.showerror("QualityLab",str(exc),parent=self.window)

    def explore(self):
        try:
            rows=exploration_lab.run_all();r=exploration_lab.assess(rows)
            self.status.set(f"{sum(x['passed'] for x in rows)}/{len(rows)} bestanden")
            self.results.show(r,[])
        except Exception as exc:messagebox.showerror("QualityLab",str(exc),parent=self.window)
