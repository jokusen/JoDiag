"""Stationary KWP logger dialog, explicit local start and stop."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import queue
import threading
from pathlib import Path
from . import kwp_long_logger as logger, drive_logger
from .multi_chart import MultiChart


class KwpLongDialog:
    def __init__(self,parent):
        self.window=tk.Toplevel(parent)
        self.window.title("JoDiag | KWP2000 Langzeitmessung – Stand")
        self.window.geometry("760x580")
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.window.bind("<Destroy>",self.destroyed,add="+")
        self.worker=None
        self.stop=threading.Event()
        self.messages=queue.Queue()
        self.mode=tk.StringVar(value="demo")
        self.port=tk.StringVar()
        self.target=tk.StringVar()
        self.seconds=tk.StringVar(value="60")
        self.confirm=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value="Bereit – keine Fahrzeugverbindung")
        self.series=[]
        self.path=None
        f=ttk.Frame(self.window,padding=16);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Clio – gezielte KWP2000-Langzeitmessung",font=("TkDefaultFont",16,"bold")).pack(anchor="w")
        ttk.Label(f,text="Nur im Stand. Ein ausgewähltes Steuergerät; unterstützte Standardmesswerte werden automatisch erkannt. Keine Fahrfreigabe.",wraplength=700).pack(anchor="w",pady=8)
        row=ttk.Frame(f);row.pack(fill="x")
        ttk.Radiobutton(row,text="Demo (offline)",variable=self.mode,value="demo").pack(side="left")
        ttk.Radiobutton(row,text="Standmessung",variable=self.mode,value="record").pack(side="left",padx=12)
        row=ttk.Frame(f);row.pack(fill="x",pady=8)
        ttk.Label(row,text="Port").pack(side="left")
        self.ports=ttk.Combobox(row,textvariable=self.port,state="readonly",width=10);self.ports.pack(side="left",padx=5)
        ttk.Button(row,text="Ports suchen",command=self.refresh).pack(side="left")
        ttk.Label(row,text="ECU-Adresse").pack(side="left",padx=(12,3))
        ttk.Combobox(row,textvariable=self.target,values=logger.TARGETS,state="readonly",width=6).pack(side="left")
        ttk.Label(row,text="Dauer (s)").pack(side="left",padx=(12,3))
        ttk.Entry(row,textvariable=self.seconds,width=6).pack(side="left")
        ttk.Label(f,text="7A: bisher mehr Messwerte; 6E: weniger. Keine bestätigte Steuergerätebezeichnung.",wraplength=700).pack(anchor="w")
        ttk.Checkbutton(f,text="Fahrzeug steht sicher im Freien; kein weiteres Diagnoseprogramm aktiv.",variable=self.confirm).pack(anchor="w",pady=8)
        row=ttk.Frame(f);row.pack(fill="x")
        self.start_button=ttk.Button(row,text="Start",command=self.start);self.start_button.pack(side="left")
        self.stop_button=ttk.Button(row,text="Stopp",state="disabled",command=self.stop.set);self.stop_button.pack(side="left",padx=5)
        self.open_button=ttk.Button(row,text="Aufzeichnung öffnen",command=self.open);self.open_button.pack(side="left",padx=5)
        self.chart_button=ttk.Button(row,text="Messwertverlauf",state="disabled",command=self.chart);self.chart_button.pack(side="left")
        ttk.Label(f,textvariable=self.status,wraplength=700).pack(anchor="w",pady=8)
        self.output=tk.Text(f,height=15,wrap="word");self.output.pack(fill="both",expand=True)
        self.refresh()
        self.window.after(100,self.poll)

    def destroyed(self,event):
        if event.widget is self.window:self.stop.set()

    def refresh(self):
        try:
            from serial.tools import list_ports
            self.ports["values"]=[x.device for x in list_ports.comports()]
        except ImportError:self.ports["values"]=[]

    def start(self):
        if self.worker is not None:return
        try:
            mode=self.mode.get();seconds=int(self.seconds.get());target=self.target.get()
            port=self.port.get();confirmed=self.confirm.get()
            if target not in logger.TARGETS or not 1<=seconds<=logger.MAX_SECONDS:
                raise ValueError("ECU wählen, Dauer 1–300 s")
            if mode=="record" and (not port or not confirmed):
                raise ValueError("Port und Standbedingungen bestätigen")
            path=drive_logger.new_path()
        except (ValueError,OSError) as exc:
            messagebox.showerror("Start",str(exc),parent=self.window);return
        self.path=path;self.stop.clear();self.series=[]
        self.start_button.configure(state="disabled");self.open_button.configure(state="disabled")
        self.stop_button.configure(state="normal");self.chart_button.configure(state="disabled")
        self.status.set("Aufzeichnung läuft – Fahrzeug im Stand lassen.")
        def run():
            try:
                if mode=="demo":logger.demo(path,target,seconds,cancelled=self.stop.is_set)
                else:logger.capture(port,target,path,seconds=seconds,confirmed=confirmed,
                                    cancelled=self.stop.is_set,notify=lambda n:self.messages.put(("progress",n)))
                self.messages.put(("done",logger.analyze(path)))
            except Exception as exc:self.messages.put(("error",str(exc)))
        self.worker=threading.Thread(target=run);self.worker.start()

    def show(self,value):
        report,self.series=value
        r=report.get("result") or {}
        lines=[f"{report['kind']} / ECU {report['target']} / {report['requests']} Abfragen",
               f"Status: {r.get('status','unvollständig')} / Sitzung beendet: {r.get('close_confirmed')}",
               f"Zeitsteuerung: {report.get('scheduler','unbekannt')}",
               f"Ausgelassene geplante Zeitfenster: {sum(r.get('missed_slots',{}).values())}",
               f"Deaktivierte Kanäle: {r.get('disabled',{})}",str(self.path),""]
        if r.get("final_service_s") is not None:
            lines += [f"Gemessener Zeitbedarf inkl. Pause: {r['final_service_s']:.3f} s",
                      f"Abweichung vom ursprünglichen Soll (Anzahl): {sum(r.get('original_target_shortfall',{}).values())}"]
        lines += ["Tatsächliche Abstände (Mittel / Maximum):"]
        for pid,timing in report.get("intervals",{}).items():
            avg=timing.get("mean_interval_s");mx=timing.get("max_interval_s")
            if avg is not None:
                lines.append(f"{pid}: {avg:.2f} / {mx:.2f} s ({timing['samples']} Abfragen)")
        lines += ["","Messwerte:"]
        lines += [f"{c['label']}: {c['last']:.3g} {c['unit']}  ({c['samples']} Werte, min {c['min']:.3g}, max {c['max']:.3g})" for c in report["channels"]]
        self.output.delete("1.0","end");self.output.insert("end","\n".join(lines))
        self.chart_button.configure(state="normal" if self.series else "disabled")

    def poll(self):
        try:
            while True:
                k,v=self.messages.get_nowait()
                if k=="progress":self.status.set(f"{v} Abfragen gespeichert")
                else:
                    if k=="done":
                        self.show(v);self.status.set("Gespeichert – Ergebnis und Sitzungsende prüfen.")
                    else:self.status.set("Abbruch: "+v)
                    self.worker=None
                    self.start_button.configure(state="normal");self.open_button.configure(state="normal")
                    self.stop_button.configure(state="disabled")
                    self.confirm.set(False)
        except queue.Empty:pass
        self.window.after(100,self.poll)

    def open(self):
        p=filedialog.askdirectory(parent=self.window,initialdir=drive_logger.DEFAULT_ROOT)
        if p:
            try:self.path=Path(p);self.show(logger.analyze(self.path))
            except (ValueError,OSError,KeyError) as exc:messagebox.showerror("Datei",str(exc),parent=self.window)

    def chart(self):
        if self.series:MultiChart(self.window,self.series)

    def close(self):
        if self.worker is not None:
            self.stop.set();self.status.set("Sitzung wird beendet; Fenster erst danach schließen.")
        else:self.window.destroy()
