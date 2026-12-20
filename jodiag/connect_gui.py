"""Explicit diagnostic connection dialog. No I/O on opening."""
import asyncio
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path
import json
from .live import list_ports, READS, replay_recording
from .live_run import BAUDS, adapter_check, capture
from .obd_replay import PIDS, STATE_PIDS
from . import kwp_live, unified_live, obd_extended
from .network import tcp_probe,ble_probe,ble_settings
from .tcp_transport import TcpTransport,validate_endpoint

class ConnectDialog:
    def __init__(self, parent, on_recording):
        self.window = tk.Toplevel(parent)
        self.window.title("JoDiag – Verbindung (experimentell)")
        self.on_recording = on_recording
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        self.log_path = None
        self.ports = []
        f = ttk.Frame(self.window, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Keine automatische Verbindung. Hardware noch nicht freigegeben.",
                  wraplength=560).pack(anchor="w")
        modes=ttk.Frame(f);modes.pack(fill="x",pady=4)
        ttk.Label(modes,text="Verbindung").pack(side="left")
        self.mode=ttk.Combobox(modes,values=("Serial","WLAN/TCP","BLE"),state="readonly",width=15)
        self.mode.set("Serial");self.mode.pack(side="left",padx=5)
        self.mode.bind("<<ComboboxSelected>>",self.update_mode)
        line = ttk.Frame(f); line.pack(fill="x", pady=6)
        self.port_label=ttk.Label(line,text="Port");self.port_label.pack(side="left")
        self.port = ttk.Combobox(line, width=24)
        self.port.pack(side="left")
        self.refresh = ttk.Button(line, text="Ports suchen", command=self.scan)
        self.refresh.pack(side="left", padx=4)
        self.baud = ttk.Combobox(line, values=BAUDS, state="readonly", width=10)
        self.baud.set("115200")
        self.baud.pack(side="left")
        self.network_fields=ttk.Frame(f)
        self.tcp_port=ttk.Entry(self.network_fields,width=10)
        self.tx=ttk.Entry(self.network_fields,width=38)
        self.rx=ttk.Entry(self.network_fields,width=38)
        self.response=tk.BooleanVar(value=True)
        self.network_widgets=[]
        self.check = ttk.Button(f, text="Adapter prüfen (ohne Fahrzeugabfragen)", command=self.probe)
        self.check.pack(fill="x", pady=4)
        ttk.Separator(f).pack(fill="x", pady=8)
        ttk.Label(f, text="Standardisierte OBD-Leseabfragen – Protokoll bewusst wählen").pack(anchor="w")
        self.protocol=ttk.Combobox(f,values=("CAN 11 Bit / 500 kbit/s","KWP2000 FastInit","KWP2000 5 Baud","CAN 29 Bit / 500 kbit/s","CAN 11 Bit / 250 kbit/s","CAN 29 Bit / 250 kbit/s"),state="readonly",width=30)
        self.protocol.current(0);self.protocol.pack(anchor="w")
        target_line=ttk.Frame(f);target_line.pack(fill="x",pady=3)
        ttk.Label(target_line,text="FastInit: ECU-Adresse (optional, hex)").pack(side="left")
        self.target=ttk.Entry(target_line,width=5);self.target.pack(side="left",padx=4)
        self.focused=tk.BooleanVar(value=False)
        self.focus_button=ttk.Checkbutton(target_line,text="Schnell (1–2 PIDs)",variable=self.focused)
        self.focus_button.pack(side="left")
        self.log_protocol=0
        self.pids = {}
        self.controls = [self.refresh, self.check, self.protocol,self.target,self.focus_button]
        pid_box=ttk.LabelFrame(f,text="Messparameter auswählen",padding=5);pid_box.pack(fill="x",pady=4)
        for i,c in enumerate(sorted(READS - {"0100"})):
            var = tk.BooleanVar(value=False)
            pid = int(c[2:], 16)
            label = PIDS[pid][0] if pid in PIDS else STATE_PIDS.get(pid,"MIL / Fehleranzahl")
            button = ttk.Checkbutton(pid_box, text=f"{c} – {label}", variable=var)
            button.grid(row=i//2,column=i%2,sticky="w",padx=(0,8),pady=1)
            self.pids[c] = var
            self.controls.append(button)
        self.dtc = tk.BooleanVar(value=False)
        dtc_button = ttk.Checkbutton(f,text="Gespeicherte Fehlercodes einmal lesen",variable=self.dtc)
        dtc_button.pack(anchor="w")
        self.controls.append(dtc_button)
        self.multiframe=tk.BooleanVar(value=False)
        multi=ttk.Checkbutton(f,text="Experimentell: mehrteilige Fehlercodeantworten (Flow Control)",variable=self.multiframe)
        multi.pack(anchor="w");self.controls.append(multi)
        line = ttk.Frame(f); line.pack(fill="x", pady=4)
        ttk.Label(line, text="Messrunden (1–20)").pack(side="left")
        self.samples = ttk.Spinbox(line, from_=1, to=20, width=5)
        self.samples.set("1"); self.samples.pack(side="left", padx=6)
        self.run_button = ttk.Button(line, text="Aufzeichnung starten", command=self.run_capture)
        self.run_button.pack(side="left")
        self.stop_button = ttk.Button(line, text="Stopp", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=4)
        self.controls += [self.run_button, self.samples]
        self.inventory_button=ttk.Button(f,text="OBD2 – unterstützte PIDs / Freeze Frame",command=self.run_inventory)
        self.inventory_button.pack(fill="x",pady=4)
        self.controls.append(self.inventory_button)

        self.status = tk.StringVar(value="Bereit – Port manuell wählen oder suchen")
        ttk.Label(f, textvariable=self.status, wraplength=560).pack(anchor="w", pady=4)
        self.output = tk.Text(f, height=10, width=74, state="disabled", wrap="word")
        self.output.pack(fill="both", expand=True)
        self.view_button = ttk.Button(f, text="Aufzeichnung in JoDiag öffnen", command=self.view,
                                      state="disabled")
        self.view_button.pack(fill="x", pady=4)
        self.poll_id = self.window.after(100, self.poll)

    def update_mode(self,event=None):
        mode=self.mode.get()
        self.port.set("");self.port.configure(values=[])
        self.port_label.configure(text={"Serial":"Port","WLAN/TCP":"IPv4","BLE":"MAC"}[mode])
        self.refresh.configure(state="normal" if mode=="Serial" else "disabled")
        self.baud.configure(state="readonly" if mode=="Serial" else "disabled")
        self.run_button.configure(state="disabled" if mode=="BLE" else "normal")
        for w in self.network_fields.winfo_children():
            if w in (self.tcp_port,self.tx,self.rx):w.pack_forget();w.grid_forget()
            else:w.destroy()
        self.network_fields.pack_forget();self.network_widgets=[]
        if mode=="WLAN/TCP":
            self.network_fields.pack(fill="x",before=self.check)
            ttk.Label(self.network_fields,text="TCP-Port").pack(side="left")
            self.tcp_port.pack(side="left");self.network_widgets=[self.tcp_port]
        elif mode=="BLE":
            self.network_fields.pack(fill="x",before=self.check)
            ttk.Label(self.network_fields,text="TX UUID").grid(row=0,column=0)
            self.tx.grid(row=0,column=1)
            ttk.Label(self.network_fields,text="RX UUID").grid(row=1,column=0)
            self.rx.grid(row=1,column=1)
            b=ttk.Checkbutton(self.network_fields,text="GATT write with response",variable=self.response)
            b.grid(row=2,column=1,sticky="w");self.network_widgets=[self.tx,self.rx,b]

    def append(self, value):
        self.output.configure(state="normal")
        self.output.insert("end", json.dumps(value, ensure_ascii=False) + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def scan(self):
        try:
            self.ports = list_ports()
            self.port.configure(values=[p["port"] for p in self.ports])
            self.append(self.ports)
            self.status.set(f"{len(self.ports)} serielle Schnittstellen gefunden. Port bewusst wählen.")
        except Exception as exc:
            self.status.set(str(exc))

    def settings(self):
        port = self.port.get().strip()
        baud = int(self.baud.get())
        if not port or baud not in BAUDS:
            raise ValueError("Port und Baudrate auswählen")
        return port, baud

    def start(self, action, stoppable):
        if self.worker is not None:
            return
        self.stop_event.clear()
        self.mode.configure(state="disabled")
        for w in self.network_widgets:w.configure(state="disabled")
        self.stoppable = stoppable
        for widget in self.controls:
            widget.configure(state="disabled")
        self.port.configure(state="disabled")
        self.baud.configure(state="disabled")
        self.view_button.configure(state="disabled")
        self.stop_button.configure(state="normal" if stoppable else "disabled")
        self.status.set("Prüfung läuft …")
        def work():
            try:
                self.events.put(("done", action()))
            except Exception as exc:
                self.events.put(("error", str(exc)))
        self.worker = threading.Thread(target=work, daemon=False)
        self.worker.start()

    def probe(self):
        try:
            mode=self.mode.get()
            if mode=="Serial":
                port,baud=self.settings();action=lambda:adapter_check(port,baud)
            elif mode=="WLAN/TCP":
                host,port=validate_endpoint(self.port.get().strip(),int(self.tcp_port.get()));action=lambda:tcp_probe(host,port)
            elif mode=="BLE":
                addr,tx,rx=ble_settings(self.port.get().strip(),self.tx.get().strip(),self.rx.get().strip());response=self.response.get()
                action=lambda:asyncio.run(ble_probe(addr,tx,rx,response=response))
            else:raise ValueError("Unbekannte Verbindung")
            if not messagebox.askyesno("Adaptertest", "Nur einen exklusiv verfügbaren ELM-kompatiblen Adapter prüfen? Andere Diagnoseprogramme schließen.", parent=self.window):
                return
            self.start(action, False)
        except Exception as exc:
            self.status.set(str(exc))

    def run_capture(self):
        try:
            mode=self.mode.get()
            if mode=="Serial":port,baud=self.settings();extra={}
            elif mode=="WLAN/TCP":port,baud=validate_endpoint(self.port.get().strip(),int(self.tcp_port.get()));extra={"factory":TcpTransport}
            else:raise ValueError("BLE unterstützt nur Adapterprüfung")
            samples = int(self.samples.get())
            if not 1 <= samples <= 20:
                raise ValueError("Messrunden: 1–20")
            commands = tuple(c for c, v in self.pids.items() if v.get())
            read_dtc = self.dtc.get()
            multiframe=self.multiframe.get()
            protocol=self.protocol.current()
            target=self.target.get().strip().upper() or None
            focused=self.focused.get()
            if target or focused:
                if protocol!=1 or mode!="Serial":raise ValueError("Einzelsteuergerät nur seriell mit FastInit")
                kwp_live.validate_target(target)
                if focused and (target is None or read_dtc or not 1<=len(commands)<=2):
                    raise ValueError("Schnellmodus: Zieladresse, 1–2 PIDs, keine Fehlercodeabfrage")
            if protocol not in (0,1,2,3,4,5):raise ValueError("Protokoll auswählen")
            if protocol in (1,2,3,4,5) and mode!="Serial":raise ValueError("KWP aktuell nur seriell")
            if protocol in (1,2) and multiframe:raise ValueError("CAN Flow Control ist nicht für KWP verfügbar")
            if protocol in (3,4,5) and len(commands)>8:raise ValueError("Neue CAN-Protokolle: maximal acht Messparameter")
            if multiframe and not read_dtc:raise ValueError("Mehrteilige Antworten erfordern Fehlercodeabfrage")
            if not messagebox.askyesno("Experimentelle Fahrzeugabfrage",
                f"Nur bei sicher abgestelltem Fahrzeug und bewusst gewähltem Protokoll: {self.protocol.get()}. Ziel: {target or 'Standard'}, Schnellmodus: {focused}. "
                "Adapter zuvor prüfen, andere Diagnoseprogramme schließen. Adaptereinstellungen werden geändert. Bei Mehrrahmen sendet der Adapter Flow-Control-Frames. "
                "Keine Codierung oder Löschfunktion. Neue CAN-Protokolle nutzen adaptergesteuerte Flow-Control. Wirklich starten?", parent=self.window):
                return
            path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".jsonl",
                     filetypes=[("Private JoDiag-Aufzeichnung", "*.jsonl")])
            if not path:
                return
            p = Path(path)
            if p.exists():
                raise ValueError("Neue Datei auswählen; vorhandene Logs werden nicht überschrieben")
            self.log_path = p
            self.log_protocol=protocol
            opts={"confirmed":True,"read_dtc":read_dtc,"cancelled":self.stop_event.is_set,
                  "notify":lambda r:self.events.put(("row",r))}
            if protocol in (3,4,5):
                self.start(lambda:unified_live.capture(port,baud,p,{3:"7",4:"8",5:"9"}[protocol],commands,samples,**opts),True)
            elif protocol:
                self.start(lambda:kwp_live.capture(port,baud,p,"fast" if protocol==1 else "slow",commands,samples,target=target,focused=focused,**opts),True)
            else:
                self.start(lambda:capture(port,baud,p,commands,samples,multiframe=multiframe,**extra,**opts),True)
        except Exception as exc:
            self.status.set(str(exc))

    def run_inventory(self):
        try:
            if self.mode.get()!="Serial":raise ValueError("Erweiterte Inventur derzeit nur seriell")
            port,baud=self.settings()
            protocol={0:"6",1:"5",2:"4",3:"7",4:"8",5:"9"}[self.protocol.current()]
            if self.target.get().strip() or self.focused.get():raise ValueError("Inventur nutzt standardisierte funktionale OBD-Adressen; Zieladresse/Schnellmodus abwählen")
            if not messagebox.askyesno("OBD2-Inventur","Fahrzeug steht sicher, Zündung an, Motor aus, Adapter exklusiv verfügbar? Standardisierte Lesebefehle, keine Lösch- oder Codierfunktionen.",parent=self.window):return
            freeze=messagebox.askyesno("Freeze Frame","Gespeicherten Freeze Frame 00 zusätzlich lesen?",parent=self.window)
            health=messagebox.askyesno("Fehlerstatus / Readiness","Bestätigte, ausstehende und (bei CAN) permanente Fehlercodes sowie Bereitschaftsmonitore zusätzlich lesen?",parent=self.window)
            advanced=messagebox.askyesno("Erweiterte OBD2-Tests","Fahrzeuginformationen und gespeicherte Überwachungstests (Mode 05/06/09) zusätzlich lesen? VIN bleibt in privater Aufzeichnung.",parent=self.window)
            auto_select=health and messagebox.askyesno("Automatische Messwertauswahl","Aus den gemeldeten Fehlercodes und unterstützten PIDs automatisch bis zu acht Live-Messwerte auswählen?",parent=self.window)
            selected=tuple(int(c[2:],16) for c,v in self.pids.items() if v.get() and int(c[2:],16) in obd_extended.NUMERIC)
            if auto_select:selected=()
            else:
                # Default set includes some new, higher-page PIDs.
                if not selected:selected=(0x05,0x0C,0x10,0x2F,0x42,0x46,0x5C,0x5E)
                choices=", ".join(f"{p:02X}: {v[0]}" for p,v in sorted(obd_extended.NUMERIC.items()))
                entry=simpledialog.askstring("OBD2-Messparameter","Bis zu acht PIDs (Hex, Komma getrennt; leer = nur Inventur). "+choices,parent=self.window,initialvalue=",".join(f"{p:02X}" for p in selected))
                if entry is None:return
                selected=tuple(int(x.strip(),16) for x in entry.split(",") if x.strip())
                if len(selected)>8 or len(set(selected))!=len(selected) or not set(selected)<=set(obd_extended.NUMERIC):raise ValueError("Bis zu acht verschiedene unterstützte numerische PIDs auswählen")
            path=filedialog.asksaveasfilename(parent=self.window,defaultextension=".jsonl",filetypes=[("Private OBD2-Inventur","*.jsonl")])
            if not path:return
            if Path(path).exists():raise ValueError("Neue Datei auswählen")
            self.log_path=None
            self.start(lambda:obd_extended.capture(port,baud,path,protocol,freeze=freeze,selected=selected,health=health,advanced=advanced,auto_select=auto_select,confirmed=True,cancelled=self.stop_event.is_set),True)
        except Exception as exc:self.status.set(str(exc))

    def stop(self):
        self.stop_event.set()
        self.stop_button.configure(state="disabled")
        self.status.set("Stopp angefordert – laufende Abfrage endet zuerst.")

    def poll(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            self.append({kind:value})
            if kind in ("done", "error"):
                self.status.set("Beendet: " + (str(value) if isinstance(value, str) else "Adapterantwort erhalten"))
                # The worker may still be unwinding; wait for its actual exit below.
        if self.worker is not None and not self.worker.is_alive():
            # A terminal event can arrive just after the queue was drained.
            if not self.events.empty():
                self.poll_id = self.window.after(100, self.poll)
                return
            self.worker.join()
            self.worker = None
            for widget in self.controls:
                widget.configure(state="normal")
            self.protocol.configure(state="readonly")
            self.port.configure(state="normal")
            mode=self.mode.get()
            self.mode.configure(state="readonly")
            self.baud.configure(state="readonly" if mode=="Serial" else "disabled")
            self.refresh.configure(state="normal" if mode=="Serial" else "disabled")
            self.run_button.configure(state="disabled" if mode=="BLE" else "normal")
            for w in self.network_widgets:w.configure(state="normal")
            self.stop_button.configure(state="disabled")
            if self.log_path and self.log_path.is_file():
                self.view_button.configure(state="normal")
        self.poll_id = self.window.after(100, self.poll)

    def view(self):
        try:
            rows = replay_recording(self.log_path)
            if not rows:
                raise ValueError("Keine abgeschlossenen Messabfragen vorhanden")
            self.on_recording(rows)
        except Exception as exc:
            messagebox.showerror("JoDiag", str(exc), parent=self.window)

    def close(self):
        if self.worker is not None:
            if self.stoppable:
                self.stop()
            self.status.set("Vorgang läuft noch. Fenster nach Beendigung schließen.")
        else:
            self.window.after_cancel(self.poll_id)
            self.window.destroy()
