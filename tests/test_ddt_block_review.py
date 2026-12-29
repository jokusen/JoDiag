import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import ddt_block_review as b,renault_read_lab,identity_lab
from jodiag.kwp_lab import frame

class BlockReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"definition.xml"
        self.p.write_text(renault_read_lab.XML)
        self.ident=self.p.with_suffix(".jsonl")
        rows=[{"kind":"identification_raw","response":frame(identity_lab.payload(),0x7A)},
              {"kind":"close","response":"OK"}]
        self.ident.write_text("".join(json.dumps(r)+"\n" for r in rows))
        self.args=(self.p,None,"x65","7A",self.ident)
    def recording(self,payload="61 A0 04 00 08",kind="simulation"):
        return {"schema":"jodiag.oem_recording.v1","scope":"x65","kind":kind,
            "transactions":[{"protocol":"kwp","transport":"kwp_short","response_id":"7A",
                              "request":"21 A0","frame":frame(payload,0x7A)}]}
    def test_candidate(self):
        r,_=b.prepare(*self.args)
        self.assertEqual(r["definition_status"],"exact_local_candidate")
        self.assertGreater(r["block_count"],0)
        self.assertFalse(r["live_authorized"])
    def test_revision_diff(self):
        self.p.write_text(renault_read_lab.XML.replace('Version="7308"','Version="7505"'))
        r,_=b.prepare(*self.args)
        self.assertEqual(r["closest_differences"],[["Version"]])
        self.assertEqual(r["definition_status"],"revision_unconfirmed")
        with self.assertRaises(ValueError):b.replay(*self.args,self.recording(kind="recorded"))
        self.assertGreater(b.replay(*self.args,self.recording())["decoded_field_occurrences"],0)
    def test_positive_negative_and_bad_frame(self):
        r=b.replay(*self.args,self.recording())
        self.assertEqual(r["transactions"][0]["values"][0]["value"],128)
        self.assertFalse(r["identity_verified"])
        self.assertEqual(b.replay(*self.args,self.recording("7F 21 12"))["transactions"][0]["values"],[])
        for payload in ("61 A1 04 00 08","61 A0 04"):
            with self.assertRaises(ValueError):b.replay(*self.args,self.recording(payload))
        q=self.recording()
        q["transactions"][0]["frame"]=frame("61 A0 04 00 08",0x6E)
        with self.assertRaises(ValueError):b.replay(*self.args,q)
    def test_scope_and_write_rejection(self):
        q=self.recording()
        q["transactions"][0]["request"]="3B A0"
        with self.assertRaises(ValueError):b.replay(*self.args,q)
        with self.assertRaises(ValueError):b.prepare(self.p,None,"x99","7A",self.ident)
    def test_duplicate_identity(self):
        self.p.write_text(renault_read_lab.XML.replace("</AutoIdents>",'<AutoIdent DiagVersion="4" Supplier="ABC" Soft="0025" Version="7308"/></AutoIdents>'))
        self.assertEqual(b.prepare(*self.args)[0]["definition_status"],"ambiguous")
        with self.assertRaises(ValueError):b.replay(*self.args,self.recording(kind="recorded"))
