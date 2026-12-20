import json,tempfile,unittest
from pathlib import Path
from jodiag import workshop_flow as f,workshop,workshop_flow_lab as lab,obd_extended,obd_status_lab,simulator,diagnostic_store
from test_icarsoft_history import SAMPLE,encoded,VIN

class FlowTests(unittest.TestCase):
    def test_scenarios(self):
        self.assertTrue(all(x["passed"] for x in lab.run_all()))
    def test_inventory_and_checks(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);capture=p/"a.jsonl";t=simulator.SimTransport(obd_status_lab.fixture("6"))
            obd_extended.capture("SIM",0,capture,"6",confirmed=True,health=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            # Exercise recorded reader with a synthetic fixture only.
            rows=[json.loads(line) for line in capture.read_text().splitlines()];rows[0]["kind"]="recorded";capture.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            case=workshop.create(lab.VEHICLE,"Synthetic test")
            report=f.build(lab.VEHICLE,case,p,inventory_path=capture,confirmed=True)
            self.assertEqual({x["code"] for x in report["findings"]},{"P0171","P0301"})
            self.assertTrue(any(x["kind"]=="manual_check" for x in report["next_steps"]))
            self.assertFalse(report["repair_verified"])
    def test_historical_only_exact_vehicle(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);db=p/"db.sqlite3";(p/("20261212120000_"+VIN+"_SYNTHETIC.log")).write_bytes(encoded(SAMPLE.replace("Synthetic ECU","ABS")))
            diagnostic_store.import_reports(p,db)
            case=workshop.create(lab.VEHICLE,"Synthetic test")
            r=f.build(lab.VEHICLE,case,p,historical_store=db,confirmed=True)
            self.assertEqual(len(r["historical_systems"]),1)
            other={**lab.VEHICLE,"id":"other","vin":"VF1ABCDEF12345679"}
            r=f.build(other,workshop.create(other,"test"),p,historical_store=db,confirmed=True)
            self.assertFalse(r["historical_systems"])
    def test_case_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):f.build({**lab.VEHICLE,"id":"other"},workshop.create(lab.VEHICLE,"test"),td,confirmed=True)
    def test_attach_selected_new_revision(self):
        from jodiag import oem_workshop_lab
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);o=p/"oem.json";o.write_text(json.dumps(oem_workshop_lab.bundle([oem_workshop_lab.tx()])))
            case=workshop.create(lab.VEHICLE,"test")
            revised=f.attach_selected(case,oem_paths=[o,o],note="Synthetic evidence",confirmed=True)
            self.assertEqual(len(case["events"]),0)
            self.assertEqual(len(revised["events"]),1)
            self.assertEqual(revised["events"][0]["recording_kind"],"simulation")
            self.assertEqual(f.attach_selected(revised,oem_paths=[o],note="repeat",confirmed=True),revised)
            r=f.build(lab.VEHICLE,revised,p,oem_paths=[o],confirmed=True)
            self.assertTrue(r["evidence"][0]["linked_to_case"])
            r=f.build(lab.VEHICLE,revised,p,confirmed=True)
            self.assertTrue(any(x["kind"]=="missing_evidence" for x in r["next_steps"]))
