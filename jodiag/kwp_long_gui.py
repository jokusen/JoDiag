"""KWP logger dialog, explicit local stand/closed-course start and stop."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import queue
import threading
from pathlib import Path
from . import kwp_long_logger as logger, drive_logger, kwp_profile_check
from .multi_chart import MultiChart


class KwpLongDialog:
    def __init__(self,parent):
        self.window=tk.Toplevel(parent)
        self.window.title("JoDiag | KWP2000 – Stand / Testgelände")
        self.window.geometry("800x640")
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
        self.profile=tk.StringVar(value=logger.PROFILE_LABELS["gesamt"])
        self.custom_pids=tuple(logger.PERIODS)
        self.profile_hint=tk.StringVar()
        self.confirm=tk.BooleanVar(value=False)
        self.trial_ready=False
        self.segmented=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value="Bereit – keine Fahrzeugverbindung")
        self.series=[]
        self.path=None
        f=ttk.Frame(self.window,padding=16);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Clio – gezielte KWP2000-Langzeitmessung",font=("TkDefaultFont",16,"bold")).pack(anchor="w")
        ttk.Label(f,text="Standmessungen und begrenzter Bewegungstest auf abgesperrtem Testgelände. Nur Standard-OBD2-Lesewerte, keine Freigabe für öffentliche Straßen.",wraplength=700).pack(anchor="w",pady=8)
        row=ttk.Frame(f);row.pack(fill="x")
        ttk.Radiobutton(row,text="Demo (offline)",variable=self.mode,value="demo",command=self.profile_changed).pack(side="left")
        ttk.Radiobutton(row,text="Standmessung",variable=self.mode,value="record",command=self.profile_changed).pack(side="left",padx=12)
        ttk.Radiobutton(row,text="Bewegungstest (Testgelände)",variable=self.mode,value="trial",command=self.select_trial).pack(side="left")
        ttk.Radiobutton(f,text="Dauertest (Stand, bis 60 min)",variable=self.mode,value="endurance",command=self.select_endurance).pack(anchor="w",pady=(4,0))
        row=ttk.Frame(f);row.pack(fill="x",pady=8)
        ttk.Label(row,text="Port").pack(side="left")
        self.ports=ttk.Combobox(row,textvariable=self.port,state="readonly",width=10);self.ports.pack(side="left",padx=5)
        ttk.Button(row,text="Ports suchen",command=self.refresh).pack(side="left")
        ttk.Label(row,text="ECU-Adresse").pack(side="left",padx=(12,3))
        ttk.Combobox(row,textvariable=self.target,values=logger.TARGETS,state="readonly",width=6).pack(side="left")
        ttk.Label(row,text="Dauer (s)").pack(side="left",padx=(12,3))
        ttk.Entry(row,textvariable=self.seconds,width=6).pack(side="left")
        ttk.Label(f,text="7A: bisher mehr Messwerte; 6E: weniger. Keine bestätigte Steuergerätebezeichnung.",wraplength=700).pack(anchor="w")
        row=ttk.Frame(f);row.pack(fill="x",pady=6)
        ttk.Label(row,text="Messprofil").pack(side="left")
        self.profile_box=ttk.Combobox(row,textvariable=self.profile,
            values=list(logger.PROFILE_LABELS.values()),state="readonly",width=30)
        self.profile_box.pack(side="left",padx=5)
        self.profile_box.bind("<<ComboboxSelected>>",lambda _:self.profile_changed())
        self.custom_button=ttk.Button(row,text="Messgrößen wählen",command=self.choose_custom)
        self.custom_button.pack(side="left",padx=5)
        ttk.Label(f,textvariable=self.profile_hint,wraplength=700).pack(anchor="w")
        self.profile_changed()
        ttk.Checkbutton(f,text="Start im Stand, sicher im Freien; kein weiteres Diagnoseprogramm aktiv.",variable=self.confirm).pack(anchor="w",pady=8)
        ttk.Checkbutton(f,text="Segmentierte Speicherung (Einzelmessung)",variable=self.segmented).pack(anchor="w")
        row=ttk.Frame(f);row.pack(fill="x")
        self.start_button=ttk.Button(row,text="Start",command=self.start);self.start_button.pack(side="left")
        self.stop_button=ttk.Button(row,text="Stopp",state="disabled",command=self.stop.set);self.stop_button.pack(side="left",padx=5)
        self.open_button=ttk.Button(row,text="Aufzeichnung öffnen",command=self.open);self.open_button.pack(side="left",padx=5)
        self.chart_button=ttk.Button(row,text="Messwertverlauf",state="disabled",command=self.chart);self.chart_button.pack(side="left")
        self.batch_button=ttk.Button(f,text="Gebündelter Profiltest (Stand)",command=self.start_batch)
        self.batch_button.pack(anchor="w",pady=(6,0))
        ttk.Label(f,textvariable=self.status,wraplength=700).pack(anchor="w",pady=8)
        self.output=tk.Text(f,height=15,wrap="word");self.output.pack(fill="both",expand=True)
        self.refresh()
        self.window.after(100,self.poll)

    def select_trial(self):
        if self.worker is not None:return
        self.target.set("7A")
        self.seconds.set(str(logger.PREP_SECONDS))
        self.profile.set(logger.PROFILE_LABELS[logger.PREP_PROFILE])
        self.segmented.set(False)
        self.confirm.set(False)
        self.profile_changed()

    def select_endurance(self):
        if self.worker is not None:return
        self.target.set("7A")
        self.seconds.set("1200")
        self.profile.set(logger.PROFILE_LABELS[logger.PREP_PROFILE])
        self.segmented.set(True)
        self.confirm.set(False)
        self.profile_changed()

    def profile_key(self):
        return next(k for k,v in logger.PROFILE_LABELS.items() if v==self.profile.get())

    def profile_changed(self):
        key=self.profile_key()
        custom=self.custom_pids if key=="custom" else None
        periods=logger.profile_periods(key,custom)
        self.custom_button.configure(state="normal" if key=="custom" else "disabled")
        if self.mode.get()=="endurance":
            self.profile_hint.set("Dauertest im Stand: 1–3600 s, ECU 7A, segmentierte Speicherung, Spannungsprüfung etwa alle 10 s.")
        elif self.mode.get()=="trial":
            self.profile_hint.set("Testgelände: ECU 7A, 60 s / 80 Abfragen maximal, Start im Stand. Schrittgeschwindigkeit, Beifahrer bedient. Keine öffentliche Straße.")
        elif key==logger.PREP_PROFILE:
            self.profile_hint.set("Nur Stand / ECU 7A / maximal 60 s und 80 Abfragen. Adapterspannung etwa alle 10 s prüfen.")
        else:
            self.profile_hint.set(f"{len(periods)} gewünschte PIDs; Geschwindigkeit bleibt enthalten. Nur tatsächlich unterstützte Werte werden abgefragt.")

    def choose_custom(self):
        if self.worker is not None:return
        from .obd_replay import PIDS,STATE_PIDS
        window=tk.Toplevel(self.window)
        window.title("Messgrößen auswählen")
        window.transient(self.window);window.grab_set()
        variables={}
        for i,cmd in enumerate(logger.PERIODS):
            pid=int(cmd[2:],16)
            name=PIDS[pid][0] if pid in PIDS else STATE_PIDS.get(pid,"MIL / Fehleranzahl")
            var=tk.BooleanVar(value=cmd=="010D" or cmd in self.custom_pids)
            variables[cmd]=var
            b=ttk.Checkbutton(window,text=f"{cmd} – {name}",variable=var)
            b.grid(row=i//2,column=i%2,sticky="w",padx=8,pady=4)
            if cmd=="010D":b.configure(state="disabled")
        def close():
            window.destroy()
            self.window.grab_set()
        def save():
            selected=tuple(k for k,v in variables.items() if v.get())
            if len(selected)<2:
                messagebox.showerror("Auswahl","Mindestens eine weitere Messgröße wählen.",parent=window)
                return
            self.custom_pids=selected
            self.profile_changed();close()
        ttk.Button(window,text="Übernehmen",command=save).grid(row=8,column=0,pady=8)
        ttk.Button(window,text="Abbrechen",command=close).grid(row=8,column=1,pady=8)
        window.protocol("WM_DELETE_WINDOW",close)

    def destroyed(self,event):
        if event.widget is self.window:self.stop.set()

    def refresh(self):
        try:
            from . import adapter_discovery
            rows=adapter_discovery.inventory()
            self.ports["values"]=[r["port"] for r in rows]
            if self.port.get() not in self.ports["values"]:
                self.port.set("")
            if not self.port.get():
                candidate=adapter_discovery.select(rows)
                if candidate["port"]:
                    self.port.set(candidate["port"])
                    self.status.set("USB-Kandidat vorausgewählt – Identität erst bei lokalem Start prüfen.")
        except (ImportError,OSError):
            self.ports["values"]=[]
            self.port.set("")

    def start(self):
        if self.worker is not None:return
        try:
            mode=self.mode.get();seconds=int(self.seconds.get());target=self.target.get()
            port=self.port.get();confirmed=self.confirm.get();segmented=self.segmented.get()
            endurance=mode=="endurance"
            maximum=logger.ENDURANCE_SECONDS if endurance else logger.MAX_SECONDS
            if target not in logger.TARGETS or not 1<=seconds<=maximum:
                raise ValueError(f"ECU wählen, Dauer 1–{maximum} s")
            if mode in ("record","trial","endurance") and (not port or not confirmed):
                raise ValueError("Port und Standbedingungen bestätigen")
            profile=self.profile_key();custom=self.custom_pids if profile=="custom" else None
            logger.profile_periods(profile,custom)
            if profile==logger.PREP_PROFILE and (target!="7A" or seconds>(logger.ENDURANCE_SECONDS if endurance else logger.PREP_SECONDS)):
                raise ValueError("Vorbereitungsprofil: ECU 7A und zulässige Dauer erforderlich")
            trial=mode=="trial"
            if endurance:
                if target!="7A" or profile!=logger.PREP_PROFILE or not segmented:
                    raise ValueError("Dauertest: ECU 7A, Vorbereitungsprofil und segmentierte Speicherung erforderlich")
                if not messagebox.askyesno("Dauertest im Stand",
                    "Nur im Stand, Fahrzeug gegen Wegrollen sichern, sichere Stromversorgung und Aufsicht. "
                    "Motor nur im Freien laufen lassen, nicht unbeaufsichtigt. "
                    "Laptop darf nicht in Standby wechseln. Bei Auffälligkeiten Stopp drücken. "
                    "Keine Fahrt. Jetzt starten?",parent=self.window):
                    return
            if trial:
                if profile!=logger.PREP_PROFILE or target!="7A" or segmented:
                    raise ValueError("Bewegungstest: festes Vorbereitungsprofil, ECU 7A, bisheriges Dateiformat")
                if not messagebox.askyesno("Experimenteller Bewegungstest",
                    "Nur abgesperrtes, nicht öffentliches Testgelände mit Erlaubnis, Motor läuft, Fahrzeug steht. "
                    "Laptop und Kabel sicher befestigt, Beifahrer bedient; Fahrer schaut nicht auf den Rechner. "
                    "Erst nach Start-im-Stand-Meldung langsam anfahren, bei Auffälligkeiten sicher anhalten. "
                    "Maximal 60 s / 80 Leseabfragen; bei gemessener Geschwindigkeit über 15 km/h endet die Diagnose. "
                    "Keine Geschwindigkeitsbegrenzung des Fahrzeugs und keine Straßenzulassung. "
                    "Adapter-Eignung für Bewegung ist noch nicht bestätigt. Bedingungen erfüllt?",
                    parent=self.window):
                    return
            path=drive_logger.new_path()
        except (ValueError,OSError) as exc:
            messagebox.showerror("Start",str(exc),parent=self.window);return
        self.path=path;self.stop.clear();self.series=[]
        self.profile_box.configure(state="disabled");self.custom_button.configure(state="disabled")
        self.batch_button.configure(state="disabled")
        self.start_button.configure(state="disabled");self.open_button.configure(state="disabled")
        self.stop_button.configure(state="normal");self.chart_button.configure(state="disabled")
        self.trial_ready=False
        self.status.set("Bewegungstest: Fahrzeug steht, auf Startmeldung warten." if trial else "Aufzeichnung läuft – Fahrzeug im Stand lassen.")
        def run():
            try:
                if mode=="demo":logger.demo(path,target,seconds,cancelled=self.stop.is_set,profile=profile,custom=custom,segmented=segmented)
                else:logger.capture(port,target,path,seconds=seconds,confirmed=confirmed,
                                    cancelled=self.stop.is_set,notify=lambda n:self.messages.put(("progress",n)),
                                    profile=profile,custom=custom,segmented=segmented,
                                    motion_trial=trial,trial_confirmed=trial,ready=lambda:self.messages.put(("trial_ready",None)),endurance=endurance)
                self.messages.put(("done",logger.analyze(path)))
            except Exception as exc:self.messages.put(("error",str(exc)))
        self.worker=threading.Thread(target=run);self.worker.start()

    def start_batch(self):
        if self.worker is not None:return
        mode=self.mode.get()
        if mode in ("trial","endurance"):
            messagebox.showerror("Profiltest","Für diesen Test nur den normalen Startknopf verwenden.",parent=self.window)
            return
        port=self.port.get()
        if self.target.get()!="7A":
            messagebox.showerror("Profiltest","Für den gebündelten Clio-Test ECU 7A auswählen.",parent=self.window)
            return
        if mode=="record":
            if not port or not self.confirm.get():
                messagebox.showerror("Profiltest","Port und Standbedingungen bestätigen.",parent=self.window)
                return
            if not messagebox.askyesno("Gebündelter Standtest",
                "Vier Leseaufzeichnungen, zusammen 140 s Messzeit plus Einrichtung und Pausen. Fahrzeug sicher im Freien abstellen, Motor nur im Leerlauf, keine Fahrt. Bei Auffälligkeiten Stopp drücken. Jetzt beginnen?",parent=self.window):
                return
        try:path=drive_logger.new_path()
        except OSError as exc:
            messagebox.showerror("Profiltest",str(exc),parent=self.window);return
        self.path=path;self.stop.clear();self.series=[]
        self.profile_box.configure(state="disabled");self.custom_button.configure(state="disabled")
        self.start_button.configure(state="disabled");self.open_button.configure(state="disabled")
        self.batch_button.configure(state="disabled");self.chart_button.configure(state="disabled")
        self.stop_button.configure(state="normal");self.status.set("Profiltest startet – Fahrzeug im Stand lassen.")
        def run():
            try:
                progress=lambda text:self.messages.put(("batch_progress",text))
                if mode=="demo":
                    kwp_profile_check.demo(path,cancelled=self.stop.is_set,notify=progress)
                else:
                    kwp_profile_check.capture(port,path,confirmed=True,cancelled=self.stop.is_set,notify=progress)
                self.messages.put(("batch_done",kwp_profile_check.analyze(path)))
            except Exception as exc:self.messages.put(("error",str(exc)))
        self.worker=threading.Thread(target=run);self.worker.start()

    def show_batch(self,report):
        self.series=[]
        self.chart_button.configure(state="disabled")
        lines=[f"Profiltest {report['kind']} / ECU 7A",str(self.path),
               f"Status: {report['status']} – {report['passed']}/4 Profile bestanden",
               f"Fahrfreigabe: nein", ""]
        for step in report["steps"]:
            lines.append(f"{logger.PROFILE_LABELS[step['profile']]}: {step['status']}")
            if "requests" in step:
                lines.append(f"  {step['requests']} Abfragen, Abschluss: {step['close_confirmed']}")
                for pid in ("010C","0114","0115","0105"):
                    t=step.get("intervals",{}).get(pid)
                    if t and t["mean_interval_s"] is not None:
                        lines.append(f"  {pid}: {t['samples']} Werte / {t['mean_interval_s']:.2f} s")
            if step.get("reason"):lines.append("  "+step["reason"])
        lines += ["","Einzelmessung öffnen: Unterordner im Profiltest auswählen.",
                  "Das Ergebnis ist nur eine Standprüfung, keine Fahrqualifikation."]
        self.output.delete("1.0","end");self.output.insert("end","\n".join(lines))

    def show(self,value):
        report,self.series=value
        r=report.get("result") or {}
        lines=[f"{report['kind']} / ECU {report['target']} / {report['requests']} Abfragen",
               f"Status: {r.get('status','unvollständig')} / Sitzung beendet: {r.get('close_confirmed')}",
               f"Messprofil: {logger.PROFILE_LABELS.get(report.get('profile'),'unbekannt')}",
               f"Nicht unterstützte gewünschte PIDs: {r.get('unavailable',[])}",
               f"Zeitsteuerung: {report.get('scheduler','unbekannt')}",
               f"Ausgelassene geplante Zeitfenster: {sum(r.get('missed_slots',{}).values())}",
               f"Deaktivierte Kanäle: {r.get('disabled',{})}",str(self.path),""]
        if report.get("test_scope")==logger.TRIAL_SCOPE:
            lines += ["Experimenteller Bewegungstest (Testgelände)",f"Bewegung beobachtet: {r.get('movement_observed')}", "Keine öffentliche Fahrfreigabe."]
        if report.get("test_scope")==logger.ENDURANCE_SCOPE:
            lines += ["Dauertest im Stand"]
            if r.get("measurement_window_s") is not None:
                lines.append(f"Messdauer: {r['measurement_window_s']:.1f} s")
        if "recovery" in report:
            rec=report["recovery"]
            lines += ["UNVOLLSTÄNDIG – nur lesbarer Präfix, kein bestätigter Sitzungsabschluss.",
                      f"Nicht interpretierte Restbytes: {sum(rec['omitted_tail_bytes'].values())}",
                      "Originale unverändert; kein automatischer Transfer."]
        if "measurement_segments" in r:
            lines.append(f"Geprüfte Messdateisegmente: {len(r['measurement_segments'])}")
        if report.get("profile")==logger.PREP_PROFILE:
            lines += [f"Spannungsprüfungen: {r.get('voltage_checks','unvollständig')}",
                      f"Letzte Adapterspannung: {r.get('last_adapter_voltage_v')} V",
                      "Testgelände; keine öffentliche Fahrfreigabe." if report.get("test_scope")==logger.TRIAL_SCOPE else "Nur Stand; keine Fahrfreigabe."]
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
                if k=="progress":
                    if self.trial_ready:self.status.set(f"Start im Stand bestätigt – Test läuft ({v} Abfragen). Nur Beifahrer bedient.")
                    elif self.mode.get()!="trial":self.status.set(f"{v} Abfragen gespeichert")
                elif k=="trial_ready":
                    self.trial_ready=True
                    self.status.set("Start im Stand bestätigt – Beifahrer: langsames Anfahren möglich.")
                elif k=="batch_progress":self.status.set(v)
                else:
                    if k=="done":
                        self.show(v);self.status.set("Gespeichert – Ergebnis und Sitzungsende prüfen.")
                    elif k=="batch_done":
                        self.show_batch(v);self.status.set("Profiltest beendet – Einzelberichte und Ergebnis prüfen.")
                    else:self.status.set("Abbruch: "+v)
                    self.worker=None
                    self.trial_ready=False
                    self.batch_button.configure(state="normal")
                    self.start_button.configure(state="normal");self.open_button.configure(state="normal")
                    self.stop_button.configure(state="disabled")
                    self.confirm.set(False)
                    self.profile_box.configure(state="readonly");self.profile_changed()
        except queue.Empty:pass
        self.window.after(100,self.poll)

    def open(self):
        p=filedialog.askdirectory(parent=self.window,initialdir=drive_logger.DEFAULT_ROOT)
        if p:
            try:
                self.path=Path(p)
                if (self.path/"profile-check.json").is_file():self.show_batch(kwp_profile_check.analyze(self.path))
                else:
                    if not (self.path/"result.json").exists():
                        import json
                        scope=json.loads((self.path/"session.json").read_text(encoding="utf-8"))
                        if scope.get("test_scope")==logger.ENDURANCE_SCOPE:
                            from . import recording_recovery
                            self.show(recording_recovery.review(self.path))
                            self.status.set("Unvollständige Aufzeichnung – nur lesbare Messwerte.")
                            return
                    self.show(logger.analyze(self.path))
            except (ValueError,OSError,KeyError) as exc:messagebox.showerror("Datei",str(exc),parent=self.window)

    def chart(self):
        if self.series:MultiChart(self.window,self.series)

    def close(self):
        if self.worker is not None:
            self.stop.set();self.status.set("Sitzung wird beendet; Fenster erst danach schließen.")
        else:self.window.destroy()
