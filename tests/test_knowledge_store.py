import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import knowledge_store as k,knowledge_lab as lab,workshop

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.d=k.append({"schema":k.SCHEMA,"entries":[]},lab.fixture())
    def test_quality(self):
        self.assertTrue(all(x["passed"] for x in lab.run_all()))
    def test_tamper(self):
        d=k.revise(self.d,"synthetic-card",status="reviewed_reference",note="review")
        bad=copy.deepcopy(d);bad["entries"][0]["summary"]="changed"
        with self.assertRaises(ValueError):k.validate(bad)
        bad=copy.deepcopy(d);bad["entries"][1]["scope"]["value"]["revision"]="2"
        with self.assertRaises(ValueError):k.validate(bad)
    def test_scope_and_review(self):
        for value in ("unknown","*"):
            with self.assertRaises(ValueError):k.scope_exact({**lab.SCOPE,"revision":value})
        sim=k.append({"schema":k.SCHEMA,"entries":[]},lab.fixture("simulation"))
        with self.assertRaises(ValueError):k.revise(sim,"synthetic-card",status="reviewed_reference",note="review")
        self.assertFalse(k.search(self.d,"sensor",kind="recorded")["matches"])
    def test_private_case(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"case.json"
            case=workshop.create({"id":"synthetic","name":"PRIVATE_NAME","kind":"car","confidence":"unconfirmed"},"PRIVATE_COMPLAINT")
            case=workshop.repair(case,"PRIVATE_REPAIR")
            workshop.save(p,case)
            e,st=k.from_case(p,"case-test",k.scope_exact(lab.SCOPE))
            self.assertNotIn("PRIVATE_",str(e));self.assertFalse(st["repair_verified"])
            self.assertTrue(k.check_document(e["sources"][0],p)["sha256_matches"])
            self.assertEqual(st["repair_entries"],1)
    def test_exclusive_save(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"index.json";k.save(p,self.d)
            with self.assertRaises(FileExistsError):k.save(p,self.d)
            self.assertEqual(k.load(p),self.d)
    def test_source_reference_not_verified(self):
        e=lab.fixture()
        self.assertEqual(e["review_status"],"unreviewed")
        with self.assertRaises(ValueError):k.source_url("file:///private","section","license")
        with self.assertRaises(ValueError):k.append(self.d,e)
