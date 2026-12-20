import unittest
from jodiag import compatibility as c,ddt_lab,ddt_offline
from tempfile import TemporaryDirectory
from pathlib import Path
from test_icarsoft_scn import HEADER,tx,kwp

class CompatibilityTests(unittest.TestCase):
    def test_historical_source_and_layout(self):
        q=kwp(1,0xf1,b"\x21\xa0");a=kwp(0xf1,1,b"\x61\xa0\x04\x00\x08")
        raw=HEADER+tx(1,0x51,q)+tx(2,0x52,a)+tx(3,0x51,q)+tx(4,0x52,kwp(0xf1,2,b"\x61\xa0\x04\x00\x08"))+tx(5,0x51,q)+tx(6,0x52,kwp(0xf1,1,b"\x7f\x21\x12"))
        rows=c.historical(raw)
        self.assertEqual(len(rows["01"]),2)
        with TemporaryDirectory() as td:
            p=Path(td)/"test.xml";p.write_text(ddt_lab.XML)
            cat=ddt_offline.catalog(p)
            a=c.evaluate(cat,rows["01"],identity_match=True)[0]
            self.assertEqual(a["counts"],{"decoded_candidate":1,"not_decoded":1})
            self.assertEqual(a["evidence_status"],"historical_layout_candidate")
            self.assertFalse(a["automatic_reads_authorized"])
            self.assertEqual(c.evaluate(cat,rows["01"],identity_match=False)[0]["evidence_status"],"unconfirmed")
            b=c.field_signature(cat["requests"][0])
            cat["requests"][0]["fields"][0]["step"]*=2
            self.assertNotEqual(b,c.field_signature(cat["requests"][0]))
    def test_raw_supplier(self):
        p=bytearray(26);p[:2]=b"\x61\x80";p[7]=4;p[8:11]=b"\x0021";p[16:20]=bytes.fromhex("00040007")
        self.assertEqual(c.identity_fields(p),("4","003231","0004","0007"))
