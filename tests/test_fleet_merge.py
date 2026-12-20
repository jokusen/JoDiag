import unittest,tempfile
from pathlib import Path
from jodiag import fleet_merge as m
from test_icarsoft_history import VIN

def item(i="clio",name="Renault Clio II",confidence="confirmed",**kw):
    return {"id":i,"name":name,"kind":"car","confidence":confidence,"backends":["ddt_kwp"],**kw}
def fleet(*rows):return {"schema":"jodiag.fleet.v1","vehicles":list(rows)}
class MergeTests(unittest.TestCase):
    def test_merge_and_idempotence(self):
        a=fleet(item(model="ABC"),item("zoe","Renault Zoe"))
        b=fleet(item(name="Renault Clio",confidence="partial"))
        r=m.merge(a,b)
        self.assertEqual(r["status"],"ready");self.assertEqual(r["vehicle_count"],2)
        self.assertEqual(r["fleet"]["vehicles"][0]["confidence"],"partial")
        self.assertEqual(r["fleet"]["vehicles"][0]["model"],"ABC")
        self.assertEqual(m.merge(r["fleet"],r["fleet"])["fleet"],r["fleet"])
    def test_conflicts_and_links(self):
        self.assertEqual(m.merge(fleet(item(model="A")),fleet(item(model="B")))["status"],"conflict")
        a=fleet(item(),item("zoe","Renault Zoe"))
        self.assertEqual(m.merge_links({VIN:["clio"]},{},a),{VIN:["clio"]})
        with self.assertRaises(ValueError):m.merge_links({VIN:["clio"]},{VIN:["zoe"]},a)
    def test_checked_replace(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fleet.json";b=p.with_name("backup.json");p.write_bytes(b"old")
            with self.assertRaises(ValueError):m.apply(p,{},"bad",b)
            self.assertFalse(b.exists())
            m.apply(p,{},m.digest(b"old"),b)
            self.assertEqual(b.read_bytes(),b"old")
