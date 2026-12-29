import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import kwp_long_logger as l, recording_archive as a
from jodiag.kwp_lab import frame
from jodiag.simulator import SimTransport
import test_kwp_long_logger as base

class MotionTrialTests(unittest.TestCase):
    def setUp(self):
        self.fixture=base.PreparationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tmp.cleanup)
        self.p=self.fixture.p
        self.ready=[]
    def run_trial(self,speeds,voltage="14.2V",failure=None):
        replies=self.fixture.replies
        tick=self.fixture.t
        seq=iter(speeds)
        class Transport(SimTransport):
            def write(self,data):
                cmd=data.decode("ascii").removesuffix("\r")
                if cmd=="010D":
                    self.replies[cmd]=frame("41 0D "+f"{next(seq,0):02X}",0x7A)
                if cmd=="ATRV" and cmd in self.commands:self.replies[cmd]=voltage
                if cmd==failure:self.replies[cmd]=None
                return super().write(data)
        t=Transport(replies)
        def sleep(n):tick[0]+=n
        r=l.capture("SIM","7A",self.p,confirmed=True,seconds=60,kind="simulation",
                    factory=lambda *_:t,clock=lambda:tick[0],sleep=sleep,
                    profile=l.PREP_PROFILE,motion_trial=True,trial_confirmed=True,
                    ready=lambda:self.ready.append(len(t.commands)))
        self.assertTrue(t.closed)
        self.assertEqual(t.commands[-1],"ATPC")
        self.assertFalse(l.analyze(self.p)[0]["road_qualified"])
        return r,t
    def test_motion_demo(self):
        r=l.demo(self.p,"7A",60,profile=l.PREP_PROFILE,motion_trial=True)
        self.assertTrue(r["movement_observed"])
        self.assertEqual(r["status"],"duration_limit")
        self.assertLessEqual(r["requests"],80)
        self.assertGreaterEqual(r["voltage_checks"],4)
        q,_=l.analyze(self.p)
        self.assertEqual(q["test_scope"],l.TRIAL_SCOPE)
        self.assertEqual(a.review_session(self.p)["test_scope"],l.TRIAL_SCOPE)
        with self.assertRaises(ValueError):a._members(self.p)
    def test_initial_speed_nonzero(self):
        r,t=self.run_trial([1])
        self.assertEqual(r["status"],"motion_detected")
        self.assertFalse(r["movement_observed"])
        self.assertEqual(self.ready,[])
        self.assertNotIn("010C",t.commands)
    def test_observed_speed_limit(self):
        r,t=self.run_trial([0,5,16])
        self.assertEqual(r["status"],"trial_speed_limit")
        self.assertTrue(r["movement_observed"])
        self.assertEqual(len(self.ready),1)
        self.assertEqual(t.commands[-2:],["010D","ATPC"])
    def test_voltage_stop(self):
        r,t=self.run_trial([0,5,5],voltage="10.9V")
        self.assertEqual(r["status"],"adapter_voltage_out_of_range")
        self.assertEqual(t.commands[-2:],["ATRV","ATPC"])
    def test_link_stop(self):
        r,t=self.run_trial([0,5],failure="010C")
        self.assertEqual(r["status"],"communication_stop")
        self.assertEqual(t.commands[-2:],["010C","ATPC"])
    def test_confirmation_and_scope(self):
        for opts in ({},{"trial_confirmed":True,"segmented":True},{"trial_confirmed":True,"target":"6E"},
                     {"trial_confirmed":True,"seconds":61},{"trial_confirmed":True,"profile":"gesamt"}):
            kw={"target":"7A","seconds":60,"profile":l.PREP_PROFILE}
            kw.update(opts)
            target=kw.pop("target")
            with self.assertRaises(ValueError):
                l.capture("SIM",target,self.p,confirmed=True,kind="simulation",motion_trial=True,
                          factory=lambda *_:self.fail("Unexpected transport access"),**kw)
        self.assertFalse(self.p.exists())
