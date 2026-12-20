"""One-purpose identification dialog, no bus activity until explicit confirmation."""
import tkinter as tk
from tkinter import ttk,messagebox
import queue
import threading
from . import auto_vehicle,renault_vin,zoe_vin,clio_scan
from .live_run import BAUDS

class AutoDialog:
    def __init__(self,parent,on_result):
        self.parent=parent;self.on_result=on_result
        self.window=tk.Toplevel(parent);self.window.title("JoDiag | Fahrzeug automatisch erkennen")
        self.window.transient(parent);self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.worker=None;self.events=queue.Queue();self.stop=threading.Event()
        box=ttk.Frame(self.window,padding=18);box.pack(fill="both",expand=True)
        ttk.Label(box,text="Fahrzeug automatisch erkennen",style="Title.TLabel").pack(anchor="w")
        ttk.Label(box,text="Fahrzeug steht sicher, Zündung an, Motor aus. Standard-OBD oder ausdrücklich gewählte Renault-FIN-Lesung.",wraplength=550).pack(anchor="w",pady=(5,12))
        self.rows=auto_vehicle.ports()
        ttk.Label(box,text="Serieller USB-Adapter (Port prüfen)").pack(anchor="w")
        self.port=ttk.Combobox(box,values=[r["port"] for r in self.rows],width=35)
        self.port.pack(fill="x");self.port.set(auto_vehicle.preferred_port(self.rows) or "")
        ttk.Label(box,text="Baudrate").pack(anchor="w",pady=(8,0))
        self.baud=ttk.Combobox(box,values=BAUDS,state="readonly");self.baud.set("115200");self.baud.pack(fill="x")
        self.targets=renault_vin.load()
        self.use_fallback=tk.BooleanVar(value=False)
        if self.targets:
            self.fallback_button=ttk.Checkbutton(box,text="Clio ABS-FIN-Alternative (experimentell, lokale Referenz)" if "reference" in self.targets[0] else "Renault FIN-Alternative (experimentell, bekannte Steuergeräte)",variable=self.use_fallback)
            self.fallback_button.pack(anchor="w",pady=(8,0))
        self.use_scan=tk.BooleanVar(value=False)
        self.scan_profile=self.targets[0] if len(self.targets)==1 and "reference" in self.targets[0] else None
        if self.scan_profile:
            self.scan_button=ttk.Checkbutton(box,text="Clio: sechs bekannte Steuergeräte identifizieren (nur lesen)",variable=self.use_scan)
            self.scan_button.pack(anchor="w",pady=(8,0))
        self.zoe_profile=None
        try:self.zoe_profile=zoe_vin.load()
        except (OSError,ValueError,KeyError) as exc:messagebox.showwarning("Zoe FIN-Profil",str(exc),parent=self.window)
        self.use_zoe=tk.BooleanVar(value=False)
        if self.zoe_profile:
            self.zoe_button=ttk.Checkbutton(box,text="Zoe UCH-FIN direkt lesen (lokale Referenz, experimentell)",variable=self.use_zoe)
            self.zoe_button.pack(anchor="w",pady=(8,0))
        self.status=tk.StringVar(value="Bereit. Keine Fahrzeugabfragen gesendet.")
        ttk.Label(box,textvariable=self.status,wraplength=550).pack(anchor="w",pady=12)
        row=ttk.Frame(box);row.pack(fill="x")
        self.run_button=ttk.Button(row,text="Erkennen (Stillstand bestätigt)",style="Primary.TButton",command=self.start)
        self.run_button.pack(side="left")
        self.cancel_button=ttk.Button(row,text="Abbrechen",command=self.close);self.cancel_button.pack(side="right")
        self.poll_id=self.window.after(100,self.poll)
    def start(self):
        if self.worker is not None:return
        port=self.port.get().strip()
        try:baud=int(self.baud.get())
        except ValueError:baud=0
        if not port or baud not in BAUDS:
            self.status.set("Bitte Adapter-Port und Baudrate auswählen.");return
        if sum(bool(x.get()) for x in (self.use_fallback,self.use_zoe,self.use_scan))>1:
            self.status.set("Bitte nur eine Renault-Alternative auswählen.");return
        self.run_button.configure(state="disabled");self.port.configure(state="disabled");self.baud.configure(state="disabled")
        self.status.set("Adapter und Spannung werden geprüft …")
        events=self.events;stop=self.stop
        targets=self.targets if self.use_fallback.get() else []
        scan=self.scan_profile if self.use_scan.get() else None
        if self.scan_profile:self.scan_button.configure(state="disabled")
        zoe=self.zoe_profile if self.use_zoe.get() else None
        if self.zoe_profile:self.zoe_button.configure(state="disabled")
        if self.targets:self.fallback_button.configure(state="disabled")
        def run():
            try:
                notify=lambda s:events.put(("progress",s))
                if scan:
                    result=clio_scan.run(port,baud,scan,confirmed=True,cancelled=stop.is_set,notify=notify)
                    result["private_scan_log"]=str(clio_scan.save(result))
                else:result=zoe_vin.identify(port,baud,zoe,confirmed=True,cancelled=stop.is_set,notify=notify) if zoe else auto_vehicle.identify(port,baud,confirmed=True,cancelled=stop.is_set,notify=notify)
                if targets:result=renault_vin.fallback(port,baud,result,targets,confirmed=True,cancelled=stop.is_set,notify=notify)
                events.put(("done",result))
            except Exception as exc:events.put(("error",str(exc)))
        self.worker=threading.Thread(target=run,daemon=False);self.worker.start()
    def close(self):
        if self.worker is not None:
            self.stop.set();self.status.set("Abbruch angefordert – Sitzung wird beendet.");return
        self.window.after_cancel(self.poll_id);self.window.destroy()
    def poll(self):
        self.poll_id=self.window.after(100,self.poll)
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:return
            if kind=="progress":self.status.set(data);continue
            self.worker.join()
            self.worker=None
            self.close()
            if kind=="error":messagebox.showerror("Fahrzeugerkennung",data,parent=self.parent)
            else:self.on_result(data)
            return
