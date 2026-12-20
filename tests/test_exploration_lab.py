import unittest
from jodiag import exploration_lab as e
class ExplorationTests(unittest.TestCase):
    def test_seed_corpus(self):
        rows=e.run_all();r=e.assess(rows)
        self.assertEqual((r["expected"],r["executed"]),(153,153))
        self.assertFalse(any(r[k] for k in ("missing","unexpected","duplicates","invalid","missing_mutations","failures")))
    def test_reproducibility_and_priority(self):
        r=e.run(5);self.assertEqual(r,e.run(5))
        bad={**r,"passed":False,"checks":{"protocol_rejection":False}}
        report=e.assess([bad]);self.assertEqual(report["failures"][0]["priority"],0)
        self.assertEqual(report["failures"][0]["reproduce_seed"],5)
        self.assertTrue(report["missing"])
        self.assertTrue(e.assess([{**r,"configuration_sha256":"wrong"}])["invalid"])
    def test_new_cases(self):
        r=e.discover(128,12);self.assertEqual(r,e.discover(128,12))
        self.assertEqual((r["novel_cases"],r["passed"]),(12,12))
        with self.assertRaises(ValueError):e.discover(0,12)
        with self.assertRaises(ValueError):e.discover(128,257)
    def test_repairs(self):
        for model,a,b in e.REPAIRS:
            for v in ("resolved","missing","unchanged","unconfirmed","persists"):
                with self.subTest(model=model,variant=v):self.assertTrue(e.repair_case(model,a,b,v)["passed"])
