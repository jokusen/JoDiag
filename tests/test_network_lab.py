import unittest,tempfile
from pathlib import Path
from jodiag import network_lab,local_regression
class NetworkTests(unittest.TestCase):
    def test_scenarios(self):
        rows=network_lab.run_all()
        self.assertEqual(len(rows),10)
        self.assertTrue(all(r["passed"] and r["hardware_access"] is False for r in rows))
    def test_missing_is_not_empty(self):
        r=network_lab.run("missing_ecu")
        self.assertIsNone(r["faults"]["7E9"]["codes"])
        self.assertEqual(r["faults"]["7E9"]["status"],"not_observed")
    def test_reproducible_scenario_results(self):
        self.assertEqual(network_lab.run_all(),network_lab.run_all())
    def test_fingerprint_changes_with_test(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"tests").mkdir();p=root/"tests"/"test_a.py";p.write_text("a")
            a=local_regression.fingerprint(root);p.write_text("b");self.assertNotEqual(a,local_regression.fingerprint(root))
    def test_gui(self):
        try:
            import tkinter as tk
            from jodiag.network_lab_gui import NetworkDialog
            root=tk.Tk()
        except (ImportError,RuntimeError) as exc:self.skipTest(str(exc))
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        dlg=NetworkDialog(root);dlg.single();self.assertEqual(dlg.status.get(),"Bestanden")
        dlg.all();self.assertEqual(dlg.status.get(),"10/10 bestanden")
