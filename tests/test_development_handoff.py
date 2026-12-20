import copy,tempfile,unittest
from pathlib import Path
from jodiag import development_handoff as h,development_store as d
class HandoffTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)/"store.sqlite"
        self.plan=h.prepare(self.p,"a"*32,4);self.receipt=h.execute(self.plan)
    def test_exact_import_and_replay(self):
        r=h.import_fixture(self.p,self.plan,self.receipt)
        self.assertEqual((r["executed"],r["passed"]),(4,4))
        self.assertFalse(r["authority_issued"])
        with self.assertRaises(ValueError):h.import_fixture(self.p,self.plan,self.receipt)
        self.assertEqual(d.status(self.p)["configurations"],4)
    def test_changed_receipt_denied(self):
        for field,value in (("revision","b"*64),("request","b"*32),("hardware_access",True),("rows",self.receipt["rows"][:-1])):
            with self.subTest(field=field),self.assertRaises(ValueError):
                h.import_fixture(self.p,self.plan,{**self.receipt,field:value})
        r=copy.deepcopy(self.receipt);r["rows"].reverse()
        with self.assertRaises(ValueError):h.import_fixture(self.p,self.plan,r)
        r=copy.deepcopy(self.receipt);r["rows"][0]["checks"]={"made_up":True}
        with self.assertRaises(ValueError):h.import_fixture(self.p,self.plan,r)
        self.assertEqual(d.status(self.p)["configurations"],0)
    def test_parallel_plans_stale(self):
        other=h.prepare(self.p,"b"*32,4);r=h.execute(other)
        d.cycle(self.p,4)
        with self.assertRaises(ValueError):h.import_fixture(self.p,other,r)
        self.assertEqual(d.status(self.p)["configurations"],4)
    def test_no_arbitrary_workload(self):
        for changes in ({"profile":"other"},{"seeds":[True]},{"seeds":[128,128]},{"command":"anything"},{"revision":"a"*64}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):h.execute({**self.plan,**changes})
