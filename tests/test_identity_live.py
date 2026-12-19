import tempfile
import unittest
from pathlib import Path
from jodiag import identity_lab,renault_ident_live

class IdentityLiveTests(unittest.TestCase):
    def test_scenarios(self):
        rows=identity_lab.run_all()
        self.assertEqual(len(rows),9)
        self.assertTrue(all(r["passed"] for r in rows),rows)
    def test_no_access_without_confirmation(self):
        with self.assertRaises(ValueError):
            renault_ident_live.capture("SIM",0,Path("unused.jsonl"),Path("unused.xml"),None,"x65","7A",factory=lambda *a:self.fail("hardware opened"))
    def test_definition_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ecu.xml";p.write_text(identity_lab.XML)
            self.assertEqual(renault_ident_live.definition(p,None,"x65","7A")["address"],"7A")
            for project,target in (("x99","7A"),("x65","6E")):
                with self.assertRaises(ValueError):renault_ident_live.definition(p,None,project,target)
            p.write_text(identity_lab.XML.replace("10400","9600"))
            with self.assertRaises(ValueError):renault_ident_live.definition(p,None,"x65","7A")
