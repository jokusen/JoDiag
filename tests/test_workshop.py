import tempfile
import unittest
from pathlib import Path
from jodiag import workshop
from jodiag.reports import build,save

V={"id":"demo","name":"Demo","kind":"car","confidence":"unconfirmed"}
def report(value,when,protocol="kwp_fast",target=None,missing=False):
    rows=[{"command":"010C","protocol":protocol,"elapsed_s":1,"records":[{"ecu":"7A","status":"ok","label":"RPM","unit":"rpm","value":value}]}]
    if target:rows[0]["target"]=target
    if missing:rows.append({**rows[0],"elapsed_s":2,"records":[{"status":"NO DATA"}]})
    r=build(V,rows,"live_recording");r["created_utc"]=when;return r

class WorkshopTests(unittest.TestCase):
    def test_revision_and_steps(self):
        a=workshop.create(V,"Synthetic complaint",["electrical"])
        self.assertTrue(a["steps"])
        b=workshop.observe(a,"s1","inconclusive","Synthetic measurement")
        c=workshop.repair(b,"Synthetic work")
        self.assertEqual(a["events"],[])
        self.assertEqual(workshop.status(c)["steps"][0]["status"],"inconclusive")
        self.assertFalse(workshop.status(c)["repair_verified"])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"case.json";workshop.save(p,c)
            self.assertEqual(workshop.load(p),c)
            with self.assertRaises(FileExistsError):workshop.save(p,b)
        with self.assertRaises(ValueError):workshop.observe(c,"s999","observed","invalid")
    def test_report_hash_link(self):
        a=workshop.create(V,"Synthetic")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";save(p,report(800,"2026-01-01T00:00:00+00:00"))
            b=workshop.attach(a,p,"before","Synthetic baseline")
            self.assertEqual(len(b["events"][0]["sha256"]),64)
            with self.assertRaises(ValueError):workshop.attach(b,p,"after","Duplicate")
    def test_comparison(self):
        a=report(800,"2026-01-01T00:00:00+00:00")
        b=report(820,"2026-01-02T00:00:00+00:00")
        opts={"conditions_confirmed":True,"conditions_note":"Synthetic comparable conditions"}
        r=workshop.compare(a,b,**opts)
        self.assertEqual(r["measurements"][0]["mean_delta"],20)
        self.assertFalse(r["repair_verified"])
        with self.assertRaises(ValueError):workshop.compare(a,b)
        with self.assertRaises(ValueError):workshop.compare(a,report(820,b["created_utc"],target="7A"),**opts)
        m=workshop.compare(a,report(820,b["created_utc"],missing=True),**opts)
        self.assertEqual(m["measurements"],[])
        self.assertEqual(m["not_comparable"][0]["reason"],"missing_or_invalid_samples")
    def test_candidate_not_repair_or_measurement(self):
        a=workshop.create(V,"Synthetic")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"candidate.json";p.write_text('{"kind":"simulation"}')
            with self.assertRaises(ValueError):workshop.attach_candidate(a,p,"Candidate")
            b=workshop.attach_candidate(a,p,"Synthetic candidate only",confirmed=True)
            r=workshop.status(b)
            self.assertEqual(len(r["candidate_links"]),1)
            self.assertEqual(r["report_links"],[])
            self.assertEqual(r["repair_entries"],0)
            self.assertFalse(r["repair_verified"])
            with self.assertRaises(ValueError):workshop.attach_candidate(b,p,"Duplicate",confirmed=True)
