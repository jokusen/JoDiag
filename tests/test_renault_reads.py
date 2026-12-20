import tempfile
import unittest
from pathlib import Path
from jodiag import renault_reads,renault_read_lab,identity_lab,ddt_terms
from jodiag.kwp_lab import frame
class RenaultReadTests(unittest.TestCase):
    def test_scenarios(self):
        r=renault_read_lab.run_all()
        self.assertEqual(len(r),14)
        self.assertTrue(all(x["passed"] for x in r),r)
    def test_preflight(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ecu.xml";p.write_text(renault_read_lab.XML)
            raw=frame(identity_lab.payload(),ecu=0x7a)
            r=renault_reads.prepare(p,None,"x65","7A",raw,["61A0"],read_dtc=True)
            self.assertEqual(r["status"],"ready_for_explicit_test")
            self.assertEqual(r["vehicle_requests_sent"],0)
            for prefixes in (["3BA0"],["6180"],["6181"],["61A0","61A0"]):
                with self.assertRaises(ValueError):renault_reads.prepare(p,None,"x65","7A",raw,prefixes)
            with self.assertRaises(ValueError):renault_reads.capture("SIM",0,p.with_suffix(".jsonl"),p,None,"x65","7A",raw,["61A0"],factory=lambda *a:self.fail("Opened transport"))
    def test_identity_log_requires_close(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"id.jsonl";p.write_text('{"kind":"identification_raw","response":"example"}\n')
            with self.assertRaises(ValueError):renault_reads.identity_frame(p)
    def test_glossary_extended(self):
        self.assertEqual(ddt_terms.annotate("Température d eau")["topic"],"coolant")
        self.assertIsNone(ddt_terms.annotate("not known")["german"])
