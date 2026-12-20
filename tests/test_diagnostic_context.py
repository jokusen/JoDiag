import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import diagnostic_context as c,diagnostic_store as s
from test_icarsoft_history import SAMPLE,VIN,encoded

class ContextTests(unittest.TestCase):
    def test_existing_link_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);hist=root/"hist";hist.mkdir();db=root/"store.sqlite3"
            (hist/("20261212120000_"+VIN+"_SYNTHETIC.log")).write_bytes(encoded(SAMPLE))
            s.import_reports(hist,db)
            vehicles=[{"id":"a","name":"Synthetic"}]
            r=c.assignments(vehicles,{},p=db)
            self.assertEqual(r["unassigned_reports"],1)
            r=c.assignments(vehicles,{VIN:["a"]},p=db)
            self.assertEqual(r["matched_reports"],1)
            self.assertNotIn(VIN,str(r))
            self.assertFalse(r["automatic_enrollment"])
            r=c.assignments(vehicles+[{"id":"b","name":"Another","vin":VIN}],{VIN:["a"]},p=db)
            self.assertEqual(r["groups"][0]["status"],"local_registry_conflict")
            r=c.assignments(vehicles,{VIN:["missing"]},p=db)
            self.assertEqual(r["groups"][0]["status"],"local_vehicle_missing")
    def test_unverified_filename_stays_unassigned(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"a.log").write_bytes(encoded(SAMPLE))
            db=root/"store.sqlite3";s.import_reports(root,db)
            r=c.assignments([{"id":"a","name":"Synthetic"}],{VIN:["a"]},p=db)
            self.assertEqual(r["groups"][0]["status"],"historical_consistency_review")
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as d:
            r=c.reference_overview(d)
            self.assertTrue(r)
            self.assertTrue(all(x["status"]=="local_source_missing" and not x["automatic_reads_authorized"] for x in r))
