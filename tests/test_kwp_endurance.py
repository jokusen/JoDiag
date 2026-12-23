import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import kwp_long_logger as l, recording_archive as a
from jodiag.kwp_lab import frame
from jodiag.simulator import SimTransport
import test_kwp_long_logger as base

class EnduranceTests(unittest.TestCase):
    def setUp(self):
        self.f=base.PreparationTests()
        self.f.setUp()
        self.addCleanup(self.f.tmp.cleanup)
        self.p=self.f.p
    def test_hour(self):
        r=l.demo(self.p,"7A",3600,profile=l.PREP_PROFILE,segmented=True,endurance=True)
        q,_=l.analyze(self.p)
        self.assertEqual(r["status"],"duration_limit")
        self.assertEqual(r["measurement_window_s"],3600)
        self.assertTrue(r["close_confirmed"])
        self.assertGreater(r["requests"],800)
        self.assertGreater(len(r["measurement_segments"]),1)
        self.assertEqual(q["test_scope"],l.ENDURANCE_SCOPE)
        self.assertTrue(json.loads((self.p/"session.json").read_text())["stationary_only"])
        self.assertEqual(next(c for c in q["channels"] if c["unit"]=="km/h")["max"],0)
    def test_motion_still_stops(self):
        self.f.replies["010D"]=frame("41 0D 01",0x7A)
        r=self.f.capture(endurance=True,segmented=True)
        self.assertEqual(r["status"],"motion_detected")
        self.assertTrue(r["close_confirmed"])
        self.assertNotIn("010C",self.f.a.commands)
        l.analyze(self.p)
    def test_voltage_still_stops(self):
        r=self.f.capture(voltage="10.9V",endurance=True,segmented=True)
        self.assertEqual(r["status"],"adapter_voltage_out_of_range")
        l.analyze(self.p)
    def test_scope(self):
        for opts in ({"motion_trial":True,"trial_confirmed":True},{"segmented":False},{"seconds":3601},{"profile":"gesamt"},{"target":"6E"}):
            kw=dict(target="7A",seconds=1200,profile=l.PREP_PROFILE,segmented=True,confirmed=True)
            kw.update(opts)
            target=kw.pop("target")
            with self.assertRaises(ValueError):
                l.capture("SIM",target,self.p,kind="simulation",factory=lambda *_:self.fail("Unexpected IO"),endurance=True,**kw)
        self.assertFalse(self.p.exists())
