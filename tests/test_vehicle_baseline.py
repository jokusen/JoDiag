"""Private reference profile contract; only disposable synthetic input fixtures."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from jodiag import vehicle_baseline as b, adaptive_study as a, kwp_long_logger as l

class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.vehicle={"id":"test-car","name":"Fixture","kind":"car","confidence":"unconfirmed"}
    def fixture(self,name,pressure,*,missing=False):
        p=self.root/(name+".csv")
        with p.open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f)
            w.writerow(["Time",*[x[0] for x in a.INPUTS.values()]])
            w.writerow(["sec",*[x[1] for x in a.INPUTS.values()]])
            for t in range(61):
                w.writerow([f"{t//60:02d}:{t%60:02d}",0,800, "" if missing else 70,pressure])
        return b.source(p,"icarsoft_csv")
    def test_build_and_compare(self):
        refs=[self.fixture(str(p),p) for p in (300,310,320)]
        q=b.build(self.vehicle,refs,epoch="before-repair",confirmed=True)
        self.assertEqual(len(q["sources"]),3)
        self.assertTrue(all(g["status"]=="empirical_comparison_candidate" for g in q["groups"]))
        pressure=next(g for g in q["groups"] if g["pid"]=="010B")
        self.assertEqual((pressure["observed_min"],pressure["observed_max"]),(30,32))
        self.assertFalse(q["healthy_reference_verified"])
        self.assertFalse(q["manufacturer_reference"])
        self.assertFalse(q["independent_journeys_verified"])
        other=b.compare(self.vehicle,refs,self.fixture("candidate",450),epoch="before-repair",confirmed=True)
        finding=next(g for g in other["findings"] if g["key"][-1]=="010B")
        self.assertEqual(finding["status"],"outside_observed_range")
        self.assertFalse(other["fault_cause_verified"])
        with self.assertRaises(ValueError):b.compare(self.vehicle,refs,refs[0],epoch="before-repair",confirmed=True)
    def test_insufficient_duplicate_and_missing(self):
        src=self.fixture("a",300)
        same=self.fixture("copy",300)
        q=b.build(self.vehicle,[src,same],epoch="current",confirmed=True)
        self.assertEqual(q["duplicates_skipped"],1)
        self.assertTrue(all(g["status"]=="insufficient_reference" for g in q["groups"]))
        q=b.build(self.vehicle,[self.fixture("missing",300,missing=True)],epoch="current",confirmed=True)
        self.assertEqual(q["groups"],[])
        self.assertGreater(q["excluded_observations"],0)
    def test_scope_and_association(self):
        src=self.fixture("a",300)
        with self.assertRaises(ValueError):b.build(self.vehicle,[src],epoch="current")
        with self.assertRaises(ValueError):b.build(self.vehicle,[src],epoch="../bad",confirmed=True)
        with self.assertRaises(ValueError):b.build(self.vehicle,[src,{**src,"kind":"simulation"}],epoch="current",confirmed=True)
        with self.assertRaises(ValueError):b.build(self.vehicle,[src,{**src,"scope":{"format":"kwp_session"}}],epoch="current",confirmed=True)
        d=self.root/"simulated"
        l.demo(d,"7A",60,profile=l.PREP_PROFILE)
        with self.assertRaises(ValueError):b.source(d,"kwp_session")
    def test_private_immutable_snapshots(self):
        q=b.build(self.vehicle,[self.fixture("a",300)],epoch="current",confirmed=True)
        with patch.object(b.fleet,"default_path",return_value=self.root/"fleet.json"):
            p=b.save(q)
            self.assertEqual(p,b.save(q))
            original=p.read_bytes()
            p2=b.save({**q,"epoch":"after-repair"})
            self.assertNotEqual(p,p2)
            self.assertEqual(p.read_bytes(),original)

if __name__=="__main__":unittest.main()
