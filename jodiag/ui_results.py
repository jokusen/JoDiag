"""Structured result views with a bounded tree; original JSON remains accessible."""
import json
import tkinter as tk
from tkinter import ttk
from .ui_style import SURFACE,INK,BORDER,MUTED

LABELS={
 "kind":"Datenherkunft","scope":"Geltungsbereich","note":"Hinweis","status":"Status","checks":"Prüfhinweise",
 "steps":"Prüfschritte","step":"Prüfschritt","action":"Empfohlene Prüfung","evidence":"Beobachtungsgrundlage",
 "channels":"Messkanäle","measurements":"Messwerte","records":"Antworten","transactions":"Abfragen",
 "vehicle":"Fahrzeug","source":"Quelle","source_sha256":"Quellen-Prüfsumme","conditions":"Prüfbedingungen",
 "repair_verified":"Reparatur nachgewiesen","identity_verified":"Identität nachgewiesen","missing":"Fehlende Werte",
 "samples":"Messpunkte","label":"Bezeichnung","unit":"Einheit","value":"Wert","min":"Minimum","max":"Maximum",
 "code":"Fehlercode","codes":"Fehlercodes","meaning":"Bedeutung","findings":"Prüfergebnisse",
 "passed":"Bestanden","total":"Gesamt","scenario":"Testszenario","issues":"Auffälligkeiten",
 "vehicle_requests_sent":"Gesendete Fahrzeugabfragen","automatic_execution":"Automatische Ausführung"
}
def display(v):
    if v is None:return "Nicht vorhanden / unbekannt"
    if type(v) is bool:return "Ja" if v else "Nein"
    if isinstance(v,float):return f"{v:.8g}"
    return str(v)

def caption(key):
    return LABELS.get(key,key.replace("_"," "))

def channel_rows(series,limit=1024):
    result=[]
    for s in series[:limit]:
        vals=[v for _,v in s.points if v is not None]
        result.append((s.label,s.unit,display(vals[-1]) if vals else "—",display(min(vals)) if vals else "—",
                       display(max(vals)) if vals else "—",str(len(s.points)),str(len(s.points)-len(vals)),s.axis))
    return result

class ResultView:
    def __init__(self,parent):
        self.tabs=ttk.Notebook(parent);self.tabs.pack(fill="both",expand=True)
        a=ttk.Frame(self.tabs);b=ttk.Frame(self.tabs);c=ttk.Frame(self.tabs)
        self.tabs.add(a,text="Ergebnisse");self.tabs.add(b,text="Messkanäle");self.tabs.add(c,text="Rohdaten / JSON")
        self.tree=ttk.Treeview(a,columns=("value",),show="tree headings")
        self.tree.heading("#0",text="Information");self.tree.heading("value",text="Wert / Erläuterung")
        self.tree.column("#0",width=270,minwidth=160);self.tree.column("value",width=570,minwidth=160)
        self._scroll(a,self.tree)
        self.channels=ttk.Treeview(b,columns=("label","unit","last","min","max","count","missing","axis"),show="headings")
        for key,title,width in (("label","Messkanal",250),("unit","Einheit",65),("last","Letzter gült.",125),("min","Min",82),("max","Max",82),("count","Punkte",68),("missing","Fehlend",70),("axis","Achse",180)):
            self.channels.heading(key,text=title);self.channels.column(key,width=width,minwidth=55,stretch=key=="label")
        self._scroll(b,self.channels)
        self.raw=tk.Text(c,wrap="none",state="disabled",background=SURFACE,foreground=INK,
                         insertbackground=INK,relief="flat",padx=12,pady=10,font=("TkFixedFont",10))
        self._scroll(c,self.raw)
        self.tree.bind("<Control-c>",self.copy_tree_value)
        self.tree.bind("<Double-1>",self.open_detail)
    def _scroll(self,parent,widget):
        parent.rowconfigure(0,weight=1);parent.columnconfigure(0,weight=1)
        widget.grid(row=0,column=0,sticky="nsew")
        y=ttk.Scrollbar(parent,orient="vertical",command=widget.yview);y.grid(row=0,column=1,sticky="ns")
        x=ttk.Scrollbar(parent,orient="horizontal",command=widget.xview);x.grid(row=1,column=0,sticky="ew")
        widget.configure(yscrollcommand=y.set,xscrollcommand=x.set)
    def copy_tree_value(self,event=None):
        items=self.tree.selection()
        if items:
            text="\n".join(f"{self.tree.item(i,'text')}: {self.tree.set(i,'value')}" for i in items)
            self.tree.clipboard_clear();self.tree.clipboard_append(text)
        return "break"
    def open_detail(self,event=None):
        items=self.tree.selection()
        if not items:return
        item=items[0]
        if self.tree.get_children(item):return
        window=tk.Toplevel(self.tree);window.title(self.tree.item(item,"text"))
        window.geometry("680x280")
        box=tk.Text(window,wrap="word",background=SURFACE,foreground=INK,padx=12,pady=12)
        box.pack(fill="both",expand=True,padx=8,pady=8)
        box.insert("1.0",self.tree.set(item,"value"));box.configure(state="disabled")
        ttk.Button(window,text="Schließen",command=window.destroy).pack(pady=(0,8))
    def show(self,value,series):
        raw=json.dumps(value,ensure_ascii=False,indent=2)
        self.raw.configure(state="normal");self.raw.delete("1.0","end");self.raw.insert("end",raw);self.raw.configure(state="disabled")
        self.tree.delete(*self.tree.get_children())
        self.channels.delete(*self.channels.get_children())
        count=0;limited=False
        def add(parent,label,obj,depth):
            nonlocal count,limited
            if count>=1500 or depth>16:
                limited=True;return
            count+=1
            if isinstance(obj,dict):
                node=self.tree.insert(parent,"end",text=label,values=(f"{len(obj)} Angaben",),open=depth<2)
                for k,v in obj.items():
                    if count>=1500:limited=True;break
                    add(node,caption(str(k)),v,depth+1)
            elif isinstance(obj,list):
                node=self.tree.insert(parent,"end",text=label,values=(f"{len(obj)} Einträge",),open=depth<2 and len(obj)<30)
                for i,v in enumerate(obj):
                    if count>=1500:limited=True;break
                    name=f"{i+1}"
                    if isinstance(v,dict):
                        candidate=next((v.get(k) for k in ("title","step","channel","label","code","name","scenario","ecu") if isinstance(v.get(k),str)),None)
                        if candidate:name=f"{i+1}. {candidate}"
                    add(node,name,v,depth+1)
            else:
                self.tree.insert(parent,"end",text=label,values=(display(obj),))
        if isinstance(value,dict):
            for k,v in value.items():
                if count>=1500:limited=True;break
                add("",caption(str(k)),v,0)
        else:add("","Ergebnis",value,0)
        if limited:self.tree.insert("","end",text="Ansicht begrenzt",values=("Vollständige Ausgabe im Rohdaten-Reiter",))
        for row in channel_rows(series):self.channels.insert("","end",values=row)
        self.tabs.select(0)
