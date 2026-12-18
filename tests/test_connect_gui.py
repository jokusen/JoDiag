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
