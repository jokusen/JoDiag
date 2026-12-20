import unittest
from jodiag import combination_lab as lab

class MatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=lab.run_all()
    def test_full_factorial_and_coverage(self):
        rows=self.rows;r=lab.coverage(rows)
        self.assertEqual((r["expected"],r["executed"],r["passed"]),(576,576,576))
        self.assertEqual((r["pair_expected"],r["pair_passed"]),(141,141))
        self.assertFalse(any(r[k] for k in ("missing","failed","duplicates","invalid","missing_pairs")))
    def test_coverage_gaps_and_duplicates(self):
        rows=self.rows
        r=lab.coverage(rows[1:]);self.assertEqual(r["missing"],[rows[0]["scenario"]])
        r=lab.coverage([rows[0],rows[0]]);self.assertEqual(len(r["duplicates"]),1);self.assertTrue(r["missing_pairs"])
        r=lab.coverage([{**rows[0],"passed":False}]);self.assertEqual(r["failed"],[rows[0]["scenario"]])
        self.assertTrue(lab.coverage([{**rows[0],"scenario":"wrong"}])["invalid"])
    def test_config_strict_and_reproducible(self):
        c=lab.configs()[0]
        self.assertEqual(lab.run(c),lab.run(dict(reversed(list(c.items())))))
        for x in ({**c,"responders":True},{**c,"protocol":"9"},{**c,"extra":True}):
            with self.assertRaises(ValueError):lab.run(x)
