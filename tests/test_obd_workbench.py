import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import obd_extended as e,obd_workbench as w,obd_status_lab as lab
from jodiag.simulator import SimTransport

def snapshot(path,changes=None,*,auto=True):
    f={**lab.fixture("6"),"0105":"7E8 03 41 05 50"}
    if changes:f.update(changes)
    t=SimTransport(f)
    result=e.capture("SIM",0,path,"6",confirmed=True,health=True,auto_select=auto,
                     selected=() if auto else (0x10,),factory=lambda *a:t,delay=lambda _:None,kind="simulation")
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["kind"]="recorded" # synthetic fixture only, exercises recorded reader
    path.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
    return result,t

class WorkbenchTests(unittest.TestCase):
    def test_auto_plan_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.jsonl";r,t=snapshot(p)
            chosen=r["automatic_measurement_plan"]["selected"]
            self.assertIn("10",chosen);self.assertLessEqual(len(chosen),8)
            self.assertTrue(all("01"+pid in t.commands for pid in chosen))
            self.assertEqual(e.replay(p)["automatic_measurement_plan"],r["automatic_measurement_plan"])
            report=w.load(p);ecu=report["ecus"][0]
            self.assertEqual(ecu["faults"]["confirmed"]["codes"],["P0171"])
            self.assertEqual(ecu["faults"]["pending"]["codes"],["P0301"])
            self.assertEqual(ecu["findings"][0]["categories"],["confirmed","permanent"])
            self.assertFalse(report["repair_verified"])
            self.assertIn("P0301",w.render(report))
            out=Path(d)/"r.html";w.save_html(out,report)
            with self.assertRaises(FileExistsError):w.save_html(out,report)
    def test_compare_scoped(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.jsonl";q=Path(d)/"b.jsonl"
            snapshot(p,auto=False)
            snapshot(q,{"03":"7E8 02 43 00","07":"NO DATA","0110":"7E8 04 41 10 02 58"},auto=False)
            a,b=w.load(p),w.load(q)
            with self.assertRaises(ValueError):w.compare(a,b)
            r=w.compare(a,b,confirmed=True,conditions="Same conditions, synthetic")
            ecu=r["ecus"][0];self.assertEqual(ecu["faults"]["confirmed"]["only_before"],["P0171"])
            self.assertEqual(ecu["faults"]["pending"]["status"],"not_comparable")
            self.assertEqual(ecu["measurements"][0]["mean_delta"],1)
            self.assertFalse(r["repair_verified"])
            with self.assertRaises(ValueError):w.compare(a,a,confirmed=True,conditions="same")
    def test_guard_and_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.jsonl"
            with self.assertRaises(ValueError):e.capture("SIM",0,p,"6",confirmed=True,auto_select=True,factory=lambda *a:self.fail("opened"))
            with self.assertRaises(ValueError):e.capture("SIM",0,p,"6",confirmed=True,health=True,auto_select=True,selected=(0x10,),factory=lambda *a:self.fail("opened"))
        r=e.inventory("6",{"0100":"7E8 06 41 00 08 00 00 00"}.__getitem__)
        self.assertEqual(w.overview(r,e.NUMERIC)["ecus"][0]["faults"]["confirmed"]["status"],"not_requested")
    def test_conflicting_vin_and_escape(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.jsonl";q=Path(d)/"b.jsonl";snapshot(p,auto=False);snapshot(q,{"03":"7E8 02 43 00"},auto=False)
            a,b=w.load(p),w.load(q)
            a["ecus"][0]["vehicle_info"]={"0902":{"vin":"TEST0000000000001"}}
            b["ecus"][0]["vehicle_info"]={"0902":{"vin":"TEST0000000000002"}}
            with self.assertRaises(ValueError):w.compare(a,b,confirmed=True,conditions="test")
            a["ecus"][0]["address"]="<script>"
            self.assertNotIn("<script>",w.render(a))
            self.assertNotIn("TEST0000000000001",w.render(a))
    def test_gui(self):
        try:
            import tkinter as tk
            from jodiag.obd_workbench_gui import WorkbenchDialog
            root=tk.Tk()
        except (ImportError,RuntimeError) as exc:self.skipTest(str(exc))
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.jsonl";snapshot(p);dlg=WorkbenchDialog(root,w.load(p))
            root.update_idletasks();self.assertEqual(len(dlg.table.get_children()),1)
            dlg.table.selection_set("0");dlg.select()
            self.assertIn("P0171",dlg.results.raw.get("1.0","end"))
