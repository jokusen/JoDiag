"""Local Tk capture dialog; no vehicle connection until explicit Start."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from . import drive_logger as logger


class DriveDialog:
    def __init__(self, root):
        self.window = tk.Toplevel(root)
        self.window.title("JoDiag | Passiver Fahrtlogger")
        self.window.geometry("760x530")
        self.window.minsize(700, 500)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.messages = queue.Queue()
        self.stop = threading.Event()
        self.window.bind("<Destroy>", self.destroyed, add="+")
        self.worker = None
        self.path = None
        self.mode = tk.StringVar(value="demo")
        self.port = tk.StringVar()
        self.baud = tk.StringVar(value="115200")
        self.seconds = tk.StringVar(value="30")
        self.qualification = tk.StringVar()
        self.status = tk.StringVar(value="Bereit. Keine Fahrzeugverbindung.")
        self.stationary = tk.BooleanVar()
        self.idle = tk.BooleanVar()
        f = ttk.Frame(self.window, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Fahrtaufzeichnung", font=("TkDefaultFont", 18, "bold")).pack(anchor="w")
        ttk.Label(f, text="Roh-CAN, keine Steuergeräteabfragen. Fahrt erst nach unabhängiger Silent-Mode-Prüfung.",
                  wraplength=680).pack(anchor="w", pady=(4, 12))
        row = ttk.Frame(f); row.pack(fill="x")
        for value, label in (("demo", "Demo (offline)"), ("bench", "Standtest (max. 30 s)"),
                             ("drive", "Fahrt (qualifiziert)")):
            ttk.Radiobutton(row, text=label, variable=self.mode, value=value).pack(side="left", padx=(0, 12))
        row = ttk.Frame(f); row.pack(fill="x", pady=8)
        ttk.Label(row, text="COM-Port").pack(side="left")
        self.ports = ttk.Combobox(row, textvariable=self.port, state="readonly", width=13)
        self.ports.pack(side="left", padx=6)
        ttk.Button(row, text="Ports suchen", command=self.refresh).pack(side="left")
        ttk.Label(row, text="Baud").pack(side="left", padx=(16, 3))
        ttk.Combobox(row, textvariable=self.baud, values=logger.BAUDS, state="readonly", width=9).pack(side="left")
        ttk.Label(row, text="Sekunden").pack(side="left", padx=(12, 3))
        ttk.Entry(row, textvariable=self.seconds, width=7).pack(side="left")
        row = ttk.Frame(f); row.pack(fill="x", pady=4)
        ttk.Button(row, text="Qualifikationsdatei wählen", command=self.select_qualification).pack(side="left")
        ttk.Label(row, textvariable=self.qualification, wraplength=430).pack(side="left", padx=8)
        ttk.Checkbutton(f, text="Fahrzeug steht, Start und Verkabelung sind sicher.", variable=self.stationary).pack(anchor="w")
        ttk.Checkbutton(f, text="Adapter ist frisch gestartet und im Leerlauf; kein anderes Diagnoseprogramm aktiv.",
                        variable=self.idle).pack(anchor="w")
        row = ttk.Frame(f); row.pack(fill="x", pady=12)
        self.start_button = ttk.Button(row, text="Aufzeichnung starten", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(row, text="Stoppen", command=self.stop.set, state="disabled")
        self.stop_button.pack(side="left", padx=8)
        self.open_button = ttk.Button(row, text="Gespeicherte Fahrt auswerten", command=self.open)
        self.open_button.pack(side="left")
        self.kwp_button = ttk.Button(f, text="Clio / KWP2000 Langzeitmessung (Stand)", command=self.open_kwp)
        self.kwp_button.pack(anchor="w", pady=3)
        ttk.Label(f, textvariable=self.status, wraplength=680).pack(anchor="w", pady=4)
        self.output = tk.Text(f, height=9, wrap="word")
        self.output.pack(fill="both", expand=True)
        self.refresh()
        self.window.after(100, self.poll)

    def destroyed(self, event):
        if event.widget is self.window:
            self.stop.set()

    def open_kwp(self):
        if self.worker is None:
            from .kwp_long_gui import KwpLongDialog
            existing=getattr(self,"_kwp_dialog",None)
            if existing is not None and existing.window.winfo_exists():
                existing.window.lift()
                return
            self._kwp_dialog=KwpLongDialog(self.window)

    def refresh(self):
        try:
            from serial.tools import list_ports
            self.ports["values"] = [p.device for p in list_ports.comports()]
        except ImportError:
            self.ports["values"] = []
        # Never select an unverified port automatically.

    def select_qualification(self):
        p = filedialog.askopenfilename(parent=self.window, filetypes=[("JSON", "*.json")])
        if p:
            self.qualification.set(p)

    def start(self):
        if self.worker is not None:
            return
        mode = self.mode.get()
        try:
            seconds = int(self.seconds.get())
            port, baud = self.port.get(), int(self.baud.get())
            q = self.qualification.get() if mode == "drive" else None
            stationary, idle = self.stationary.get(), self.idle.get()
            if mode != "demo":
                if not port or not stationary or not idle:
                    raise ValueError("Port auswählen und beide Stand-/Adapterbedingungen bestätigen.")
                if not 1 <= seconds <= logger.MAX_SECONDS or mode == "bench" and seconds > 30:
                    raise ValueError("Standtest maximal 30 s, Fahrt maximal 3600 s.")
                if mode == "drive":
                    if not q:
                        raise ValueError("Unabhängige Silent-Mode-Qualifikation fehlt.")
                    logger.read_qualification(q, port, baud)
            path = logger.new_path()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Start nicht möglich", str(exc), parent=self.window)
            return
        self.path = path
        self.stop.clear()
        self.kwp_button.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.open_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status.set("Aufzeichnung läuft – keine Bedienung während der Fahrt.")
        def run():
            try:
                if mode == "demo":
                    logger.demo(path)
                else:
                    logger.capture(port, baud, path, mode=mode, seconds=seconds,
                                   stationary_confirmed=stationary, fresh_idle_confirmed=idle,
                                   qualification=q, cancelled=self.stop.is_set,
                                   notify=lambda n, k: self.messages.put(("progress", (n, k))))
                self.messages.put(("done", logger.analyze(path)))
            except Exception as exc:
                self.messages.put(("error", str(exc)))
        self.worker = threading.Thread(target=run)
        self.worker.start()

    def show(self, data):
        r = data.get("result") or {}
        lines = [f"Quelle: {data['kind']} / {data['mode']}",
                 f"Frames: {data['frames']} · CAN-IDs: {data['distinct_ids']}",
                 f"Status: {r.get('status', 'unvollständige Aufnahme')} · Stop bestätigt: {r.get('stop_confirmed')}",
                 str(self.path), "", "Häufigste CAN-IDs (keine ECU-Zuordnung):"]
        lines += [f"{i['id']}  {i['frames']} Frames" for i in data["ids"][:30]]
        lines += ["", data["note"]]
        self.output.delete("1.0", "end")
        self.output.insert("end", "\n".join(lines))

    def poll(self):
        try:
            while True:
                event, value = self.messages.get_nowait()
                if event == "progress":
                    self.status.set(f"{value[0]} Frames · {value[1]} CAN-IDs")
                else:
                    if event == "done":
                        self.show(value)
                        self.status.set("Aufzeichnung gespeichert. Bitte Ergebnis und Stop-Bestätigung prüfen.")
                    else:
                        self.status.set("Abbruch: " + value)
                    self.worker = None
                    self.kwp_button.configure(state="normal")
                    self.start_button.configure(state="normal")
                    self.open_button.configure(state="normal")
                    self.stop_button.configure(state="disabled")
        except queue.Empty:
            pass
        self.window.after(100, self.poll)

    def open(self):
        path = filedialog.askdirectory(parent=self.window, initialdir=logger.DEFAULT_ROOT)
        if path:
            try:
                self.path = Path(path)
                self.show(logger.analyze(self.path))
            except (OSError, ValueError, KeyError) as exc:
                messagebox.showerror("Aufzeichnung", str(exc), parent=self.window)

    def close(self):
        child=getattr(self,"_kwp_dialog",None)
        if child is not None and child.window.winfo_exists():
            child.close()
            return
        if self.worker is not None:
            self.stop.set()
            self.status.set("Aufzeichnung wird beendet. Fenster nach Abschluss schließen.")
            return
        self.window.destroy()


def main():
    root = tk.Tk()
    root.withdraw()
    dialog = DriveDialog(root)
    dialog.window.protocol("WM_DELETE_WINDOW", lambda: dialog.close())
    root.wait_window(dialog.window)
    root.destroy()


if __name__ == "__main__":
    main()
