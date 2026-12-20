import tempfile,unittest,copy
from pathlib import Path
from unittest.mock import patch
from jodiag import development_store as d,exploration_lab as e,test_report

class DevelopmentTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)/"test.sqlite3"
    def test_ingest_and_idempotence(self):
        rows=[e.run(128),e.run(129)]
        self.assertEqual(d.ingest(self.p,rows,"a"*64),d.ingest(self.p,rows,"a"*64))
        self.assertEqual(d.status(self.p)["observations"],2)
        d.ingest(self.p,rows,"b"*64)
        self.assertEqual(d.status(self.p)["observations"],4)
        self.assertEqual(d.status(self.p)["project_tags"],dict.fromkeys(d.PROJECTS,2))
    def test_failure_retained_and_suggestion(self):
        row=e.run(128);bad={**row,"passed":False,"checks":{**row["checks"],"protocol_rejection":False}}
        d.ingest(self.p,[bad],"a"*64);d.ingest(self.p,[row],"b"*64)
        f=d.status(self.p)["failed_observations"][0]
        self.assertEqual(f["priority"],0);self.assertEqual(f["reproduce_seed"],128);self.assertFalse(f["automatically_closed"])
        self.assertTrue(f["suggestions"])
    def test_new_selection_and_validation(self):
        a=d.cycle(self.p,8);b=d.cycle(self.p,8)
        self.assertFalse(set(a["seeds"])&set(b["seeds"]))
        self.assertEqual(d.status(self.p)["configurations"],16)
        with self.assertRaises(ValueError):d.ingest(self.p,[{**e.run(128),"kind":"recorded"}],"a"*64)
    def test_exception_fingerprint(self):
        with patch.object(e,"run",side_effect=RuntimeError("test")):
            r=e.run_all([128])[0]
        self.assertEqual(d.validate_row(r),e.case(128))
    def test_candidate_gate(self):
        a={"schema":test_report.SCHEMA,"kind":"simulation","hardware_access":False,"source_sha256":"a"*64,"suite":"test","scenarios":[{"scenario":"test","kind":"simulation","hardware_access":False,"passed":True}],"passed":1,"total":1}
        b=copy.deepcopy(a);b["source_sha256"]="b"*64
        self.assertTrue(d.candidate_compare(a,b)["candidate_passed"])
        b["scenarios"][0]["passed"]=False;b["passed"]=0
        self.assertFalse(d.candidate_compare(a,b)["candidate_passed"])
    def test_concurrent_selection(self):
        from concurrent.futures import ThreadPoolExecutor
        d.status(self.p)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=list(pool.map(lambda _:d.cycle(self.p,8),range(2)))
        self.assertFalse(set(a["seeds"])&set(b["seeds"]))
        self.assertEqual(d.status(self.p)["configurations"],16)
    def test_failure_replay_keeps_history(self):
        r=e.run(128);bad={**r,"passed":False,"checks":{**r["checks"],"protocol_rejection":False}}
        d.ingest(self.p,[bad],"a"*64)
        a=d.cycle(self.p,4)
        self.assertEqual(a["replayed_seeds"],[128])
        self.assertEqual(a["passed"],5)
        self.assertEqual(len(d.status(self.p)["failed_observations"]),1)
        b=d.cycle(self.p,4)
        self.assertEqual(b["replayed_seeds"],[])
