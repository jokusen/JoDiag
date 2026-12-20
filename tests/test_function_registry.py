import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from jodiag import function_registry as f,diagnostic_store as s
class RegistryTests(unittest.TestCase):
    def test_scopes_and_special_candidates(self):
        refs=[{"id":x,"scope":x,"revision":"r","sha256":"a"*64,"license_note":"synthetic","status":"pinned_source_parsed","source_files":["x.json"]} for x in ("a","b")]
        cat={"entries":[{"transport":"can","request":"710","response":"712","read_selector_metadata":"221234","source_command_index":1}],
            "unresolved_address_metadata":[{"source_command_index":2,"header_raw":"DA10","reply_raw":"10","selector_metadata":"221235","reason":"special"}]}
        with patch("jodiag.diagnostic_context.reference_overview",return_value=refs),patch("jodiag.ecu_catalog.load_reference",return_value=cat):
            r=f.build(".")
        self.assertEqual((r["group_count"],r["reference_function_count"]),(4,4))
        self.assertEqual(len(f.search(r,"a","221234")["groups"]),1)
        self.assertTrue(all(not g["automatic_reads_authorized"] for g in r["groups"]))
    def test_measurement_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.json"
            p.write_text(json.dumps({"schema":"jodiag.measure.v1","kind":"simulation","source":"synthetic","calibration_status":"not_applicable","channels":{"voltage":"V"},"samples":[{"time_s":0,"voltage":1},{"time_s":1,"voltage":None}]}))
            r=f.measurement_evidence(p)
            self.assertEqual(r["analysis"]["channels"]["voltage"]["missing"],1)
            self.assertFalse(r["repair_verified"])
            from jodiag import workshop
            case=workshop.create({"id":"test","name":"Synthetic","kind":"component","confidence":"unconfirmed"},"test")
            with self.assertRaises(ValueError):workshop.attach_measurement(case,p,"test")
            case=workshop.attach_measurement(case,p,"synthetic",confirmed=True)
            self.assertEqual(workshop.status(case)["measurement_links"][0]["measurement_kind"],"simulation")
            self.assertFalse(workshop.status(case)["repair_verified"])
    def test_recording_review(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);db=p/"store.sqlite3";(p/"x.csv").write_text("Time,Voltage\nsec,V\n00:00,1\n00:01,\n")
            s.import_recordings(p,db)
            r=f.recording_review(store=db)
            self.assertEqual((r["recording_count"],r["channel_count"]),(1,1))
            self.assertEqual(r["recordings"][0]["channels"][0]["missing"],1)
            self.assertFalse(r["fault_cause_verified"])
