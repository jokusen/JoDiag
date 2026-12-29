import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import kwp_profile_check as b, kwp_long_logger as l


class ProfileCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"batch"

    def test_demo_all_missing_profiles(self):
        result=b.demo(self.path)
        self.assertEqual(result["passed"],4)
        self.assertEqual(result["kind"],"simulation")
        self.assertEqual(b.analyze(self.path),result)
        self.assertEqual([x["profile"] for x in result["steps"]],["lambda","dynamik","warmlauf","custom"])
        self.assertFalse(result["road_qualified"])
        with self.assertRaises(FileExistsError):b.demo(self.path)

    def test_failure_stops_without_retry(self):
        calls=[]
        def run(p,s):
            calls.append(s["profile"])
            raise OSError("test")
        with patch.object(l,"demo",side_effect=lambda p,t,seconds,**kw:run(p,{"profile":kw["profile"]})):
            r=b.demo(self.path)
        self.assertEqual(calls,["lambda"])
        self.assertEqual(r["status"],"stopped")
        self.assertEqual(r["passed"],0)

    def test_cancel_before_any_session(self):
        with patch.object(l,"demo",side_effect=AssertionError("unexpected")):
            r=b.demo(self.path,cancelled=lambda:True)
        self.assertEqual(r["status"],"cancelled")
        self.assertEqual(r["steps"],[])

    def test_cancel_during_idle(self):
        original=l.demo
        done=[]
        def run(*a,**kw):
            r=original(*a,**kw)
            done.append(True)
            return r
        with patch.object(l,"demo",side_effect=run):
            r=b.demo(self.path,cancelled=lambda:bool(done))
        self.assertEqual(r["passed"],1)
        self.assertEqual(r["status"],"cancelled")

    def test_record_requires_confirmation(self):
        with patch.object(l,"capture",side_effect=AssertionError("unexpected")):
            with self.assertRaises(ValueError):b.capture("COM99",self.path)
        self.assertFalse(self.path.exists())

