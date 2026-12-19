"""Simulated GUI integration. Headless systems skip only this display test."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
try:
    import tkinter as tk
    from jodiag.connect_gui import ConnectDialog
except ImportError:
    tk = None
from jodiag.live_run import capture
from jodiag.live import SETUP
from test_live_run import Transport

@unittest.skipIf(tk is None, "Tk unavailable")
class ConnectGuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest("No graphical display: " + str(exc))
        self.addCleanup(self.root.destroy)
        self.rows=[]
        self.dialog=ConnectDialog(self.root,self.rows.extend)
        self.addCleanup(self.dialog.close)
        self.dialog.port.set("SIM")
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def finish(self):
        deadline=time.monotonic()+5
        while self.dialog.worker is not None and time.monotonic()<deadline:
            self.root.update()
            time.sleep(.01)
        self.assertIsNone(self.dialog.worker)

    def test_adapter_and_recording_flow(self):
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True), patch(
            "jodiag.connect_gui.adapter_check",return_value={"adapter_identity":"SIM","vehicle_requests_sent":0}) as check:
            self.dialog.probe()
            self.finish()
            check.assert_called_once_with("SIM",115200)
        self.assertIn("Adapterantwort erhalten",self.dialog.status.get())
        p=Path(self.tmp.name)/"test.jsonl"
        t=Transport({**{c:b"OK\r>" for c in SETUP},
                      "0100":b"7E8 06 41 00 08 18 00 00\r>",
                      "010C":b"7E8 04 41 0C 0C 80\r>"})
        def simulated(*args,**kwargs):
            return capture(*args,**kwargs,factory=lambda *a:t,delay=lambda s:None)
        self.dialog.pids["010C"].set(True)
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True), patch(
            "jodiag.connect_gui.filedialog.asksaveasfilename",return_value=str(p)), patch(
            "jodiag.connect_gui.capture",side_effect=simulated):
            self.dialog.run_capture()
            self.finish()
        self.assertTrue(t.closed)
        self.assertEqual(self.dialog.status.get(),"Beendet: ok")
        self.dialog.view()
        self.assertEqual(self.rows[-1]["records"][0]["value"],800)

    def test_tcp_mode_probe_and_capture(self):
        self.dialog.mode.set("WLAN/TCP");self.dialog.update_mode()
        self.dialog.port.set("192.168.10.1")
        self.dialog.tcp_port.insert(0,"35000")
        self.assertEqual(str(self.dialog.refresh.cget("state")),"disabled")
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True),patch(
            "jodiag.connect_gui.tcp_probe",return_value={"adapter_identity":"SIM"}) as check:
            self.dialog.probe();self.finish()
            check.assert_called_once_with("192.168.10.1",35000)
        p=Path(self.tmp.name)/"tcp.jsonl"
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True),patch(
            "jodiag.connect_gui.filedialog.asksaveasfilename",return_value=str(p)),patch(
            "jodiag.connect_gui.capture",return_value="ok") as run:
            self.dialog.run_capture();self.finish()
            from jodiag.tcp_transport import TcpTransport
            self.assertIs(run.call_args.kwargs["factory"],TcpTransport)
            self.assertEqual(run.call_args.args[:2],("192.168.10.1",35000))

    def test_ble_mode_probe_only(self):
        from unittest.mock import AsyncMock
        self.dialog.mode.set("BLE");self.dialog.update_mode()
        self.dialog.port.set("00:11:22:33:44:55")
        self.dialog.tx.insert(0,"0000fff1-0000-1000-8000-00805f9b34fb")
        self.dialog.rx.insert(0,"0000fff2-0000-1000-8000-00805f9b34fb")
        self.assertEqual(str(self.dialog.run_button.cget("state")),"disabled")
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True),patch(
            "jodiag.connect_gui.ble_probe",new_callable=AsyncMock,return_value={"adapter_identity":"SIM"}) as check:
            self.dialog.probe();self.finish()
            self.assertEqual(check.await_count,1)
        with patch("jodiag.connect_gui.capture") as capture:
            self.dialog.run_capture();capture.assert_not_called()
        self.assertEqual(str(self.dialog.run_button.cget("state")),"disabled")
        self.dialog.mode.set("Serial");self.dialog.update_mode()
        self.assertEqual(str(self.dialog.run_button.cget("state")),"normal")

    def test_simulation_not_vehicle_report(self):
        from jodiag.gui import App
        app=App(self.root)
        app.obd_data=[{"command":"03","records":[]}]
        app.obd_source="live_recording"
        with patch("jodiag.gui.simpledialog.askstring",return_value=None):app.simulate()
        self.assertIsNone(app.obd_data)
        self.assertIsNone(app.obd_source)
        self.assertIn('"kind": "simulation"',app.out.get("1.0","end"))

    def test_organized_pages_and_assistant(self):
        from jodiag.gui import App
        app=App(self.root)
        self.assertEqual([app.tabs.tab(t,"text") for t in app.tabs.tabs()],
                         ["Start","Diagnose","Messwerte","Werkstatt","Fahrzeugsysteme","Datenbanken","Renault","QualityLab"])
        self.assertIn("Renault Offline-Dekodierung",app.actions)
        app.obd_data=[{"command":"03","records":[{"status":"ok","ecu":"7E8","codes":["P0133"]}]}]
        app.diagnosis_assistant()
        self.assertIn("P0133",app.out.get("1.0","end"))

    def test_kwp_fast_gui_capture_and_replay(self):
        from jodiag import kwp_live,kwp_lab
        from jodiag.simulator import SimTransport
        p=Path(self.tmp.name)/"kwp.jsonl"
        t=SimTransport({**{c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATPC")},
                        "0100":kwp_lab.frame("41 00 08 18 00 00"),
                        "010C":kwp_lab.frame("41 0C 0C 80")})
        self.dialog.protocol.current(1);self.dialog.pids["010C"].set(True)
        real=kwp_live.capture
        def simulated(*a,**kw):
            return real(*a,**kw,factory=lambda *args:t,delay=lambda _:None)
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True),patch(
            "jodiag.connect_gui.filedialog.asksaveasfilename",return_value=str(p)),patch(
            "jodiag.connect_gui.kwp_live.capture",side_effect=simulated):
            self.dialog.run_capture();self.finish()
        self.assertTrue(t.closed)
        self.assertEqual(self.dialog.status.get(),"Beendet: ok")
        self.dialog.view()
        self.assertEqual(self.rows[-1]["records"][0]["value"],800)
        self.assertEqual(str(self.dialog.protocol.cget("state")),"readonly")

    def test_kwp_disallows_can_flow_control(self):
        self.dialog.protocol.current(1);self.dialog.multiframe.set(True);self.dialog.dtc.set(True)
        with patch("jodiag.connect_gui.kwp_live.capture") as capture:
            self.dialog.run_capture()
            capture.assert_not_called()
        self.assertIn("Flow Control",self.dialog.status.get())

    def test_workshop_actions_available_without_vehicle_access(self):
        from jodiag.gui import App
        app=App(self.root)
        for label in ("Werkstattakte anlegen","Werkstattakte bearbeiten","Vorher / Nachher"):
            self.assertIn(label,app.actions)
        with patch("jodiag.gui.messagebox.showerror") as error, patch("jodiag.gui.workshop.create") as create:
            app.workshop_create()
            error.assert_called_once()
            create.assert_not_called()

    def test_focused_gui_rejects_missing_target_before_io(self):
        self.dialog.protocol.current(1)
        self.dialog.focused.set(True)
        self.dialog.pids["0114"].set(True)
        with patch("jodiag.connect_gui.kwp_live.capture") as capture:
            self.dialog.run_capture()
            capture.assert_not_called()
        self.assertIn("Zieladresse",self.dialog.status.get())

    def test_focused_gui_simulated_target(self):
        from jodiag import kwp_live,kwp_lab
        from jodiag.simulator import SimTransport
        p=Path(self.tmp.name)/"focused.jsonl"
        t=SimTransport({**{c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATPC")},
                        "0100":kwp_lab.frame("41 00 00 00 10 00",ecu=0x7a),
                        "0114":kwp_lab.frame("41 14 50 80",ecu=0x7a)})
        self.dialog.protocol.current(1);self.dialog.target.insert(0,"7A")
        self.dialog.focused.set(True);self.dialog.pids["0114"].set(True)
        real=kwp_live.capture
        def simulated(*a,**kw):
            return real(*a,**kw,factory=lambda *args:t,delay=lambda _:None)
        with patch("jodiag.connect_gui.messagebox.askyesno",return_value=True),patch(
            "jodiag.connect_gui.filedialog.asksaveasfilename",return_value=str(p)),patch(
            "jodiag.connect_gui.kwp_live.capture",side_effect=simulated):
            self.dialog.run_capture();self.finish()
        self.assertEqual(self.dialog.status.get(),"Beendet: ok")
        self.dialog.view()
        self.assertEqual(self.rows[-1]["target"],"7A")
        self.assertEqual(self.rows[-1]["records"][0]["value"],.4)
