import unittest
from jodiag import obdb_decode as d

def f(ident,fmt):return d.normalize({"id":ident,"fmt":fmt})
def profile(fields,selector="010C"):
    return {"schema":"jodiag.obdb_signals.v1","source":{"scope":"synthetic"},
            "commands":[{"request":"7E0","response":"7E8","selector":selector,"fields":fields,"source_filter_metadata":{}}]}
class ObdbDecodeTests(unittest.TestCase):
    def read(self,fields,response,selector="010C"):
        return d.decode(profile(fields,selector),"7E0","7E8",selector,response,scope_confirmed=True)["values"]
    def test_numeric(self):
        field=f("RPM",{"len":16,"div":4,"max":16383.75,"nullmax":16383.5,"unit":"rpm"})
        self.assertEqual(self.read([field],"41 0C 0C 80")[0]["value"],800)
        self.assertEqual(self.read([field],"41 0C FF FF")[0]["status"],"source_null_threshold")
        self.assertEqual(self.read([field],"41 0C 01")[0]["status"],"missing_bytes")
    def test_signed_and_range(self):
        field=f("signed",{"len":8,"sign":True,"mul":2,"add":1,"min":-10,"max":10,"unit":"volts"})
        self.assertEqual(self.read([field],"41 0C FE")[0]["value"],-3)
        r=self.read([field],"41 0C 7F")[0]
        self.assertEqual(r["value"],255);self.assertEqual(r["status"],"outside_source_range")
    def test_packed_enum(self):
        fields=[f("FLAG",{"len":1,"max":1,"unit":"scalar"}),
                f("CNT",{"bix":1,"len":7,"max":127,"unit":"scalar"}),
                f("ENUM",{"bix":8,"len":8,"map":{"1":{"value":"ONE"}}})]
        r=self.read(fields,"41 01 85 01","0101")
        self.assertEqual([x["value"] for x in r],[1,5,"ONE"])
        self.assertEqual(self.read(fields,"41 01 85 02","0101")[-1]["status"],"unknown_enum")
    def test_exact_response_and_scope(self):
        p=profile([f("A",{"len":8,"max":255,"unit":"scalar"})])
        for a,b,q,r,confirmed in (("7E0","7E9","010C","41 0C 01",True),("7E0","7E8","010C","41 0D 01",True),("7E0","7E8","010C","41 0C 01",False)):
            with self.assertRaises(ValueError):d.decode(p,a,b,q,r,scope_confirmed=confirmed)
        self.assertEqual(d.decode(p,"7E0","7E8","010C","7F 01 12",scope_confirmed=True)["status"],"negative_response")
    def test_unsupported_format(self):
        for fmt in ({"len":8,"blsb":True,"max":255,"unit":"x"},{"len":8,"div":0,"max":255,"unit":"x"},{"len":0,"max":1,"unit":"x"},{"len":8,"map":{"256":{"value":"x"}}}):
            with self.assertRaises(ValueError):f("A",fmt)
