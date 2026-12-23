import json
import tempfile
import unittest
from pathlib import Path
from jodiag import kwp_long_logger as l, kwp_live
from jodiag.kwp_lab import frame
from jodiag.simulator import SimTransport


class LongTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"test"
        self.t=[0.]
        self.replies={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATPC")}
        self.replies.update({"ATI":"ELM327 v2.3","STDI":"vLinker FS r2",
                             "VTVERS":"MIC3322 V2.3.04","ATRV":"14.2V"})
        pids={"010C":"41 0C 0C 80","010D":"41 0D 00","0105":"41 05 5A"}
        mask=sum(1<<(32-int(c[2:],16)) for c in pids)
        self.replies.update({k:frame(v,0x7A) for k,v in pids.items()})
        self.replies["0100"]=frame("41 00 "+mask.to_bytes(4,"big").hex(),0x7A)

    def capture(self,**kw):
        self.a=SimTransport(self.replies)
        def sleep(n):self.t[0]+=n
        return l.capture("SIM","7A",self.p,confirmed=True,seconds=20,kind="simulation",
                         factory=lambda *_:self.a,clock=lambda:self.t[0],sleep=sleep,**kw)

    def test_schedule_and_scope(self):
        r=self.capture()
        self.assertEqual(r["status"],"duration_limit")
        self.assertTrue(r["close_confirmed"])
        self.assertEqual(self.a.commands[-1],"ATPC")
        reads=[c for c in self.a.commands if c.startswith("01")]
        self.assertEqual(reads[:2],["0100","010D"])
        self.assertEqual(set(reads),{"0100","010C","010D","0105"})
        self.assertGreater(reads.count("010C"),reads.count("0105"))
        rows=kwp_live.replay(self.p/"measurements.jsonl")
        self.assertTrue(all(b["elapsed_s"]-a["elapsed_s"]>=.3-1e-8 for a,b in zip(rows,rows[1:])))
        result,_=l.analyze(self.p)
        self.assertEqual(result["requests"],len(reads))
        self.assertEqual(result["kind"],"simulation")

    def test_motion_stops(self):
        self.replies["010D"]=frame("41 0D 01",0x7A)
        self.assertEqual(self.capture()["status"],"motion_detected")
        self.assertNotIn("010C",self.a.commands)

    def test_other_ecu_stops(self):
        self.replies["010D"]=frame("41 0D 00",0x6E)
        self.assertEqual(self.capture()["status"],"communication_stop")
        self.assertEqual(self.a.commands.count("010D"),1)

    def test_unsupported_disables_only_one(self):
        self.replies["0105"]=frame("7F 01 12",0x7A)
        r=self.capture()
        self.assertEqual(r["status"],"duration_limit")
        self.assertEqual(r["disabled"],{"0105":"12"})
        self.assertEqual(self.a.commands.count("0105"),1)
        self.assertGreater(self.a.commands.count("010C"),1)

    def test_no_data_no_retry(self):
        self.replies["010C"]="NO DATA"
        r=self.capture()
        self.assertEqual(r["status"],"communication_stop")
        self.assertEqual(self.a.commands.count("010C"),1)

    def test_close_failure(self):
        self.replies["ATPC"]="?"
        self.assertEqual(self.capture()["status"],"session_close_unconfirmed")

    def test_voltage_gate(self):
        self.replies["ATRV"]="10.5V"
        self.assertEqual(self.capture()["status"],"adapter_or_voltage_unqualified")
        self.assertNotIn("0100",self.a.commands)

    def test_missing_speed(self):
        self.replies["0100"]=frame("41 00 08 10 00 00",0x7A)
        self.assertEqual(self.capture()["status"],"stationary_speed_unavailable")
        self.assertNotIn("010C",self.a.commands)

    def test_confirmation_and_provenance(self):
        with self.assertRaises(ValueError):
            l.capture("SIM","7A",self.p,factory=lambda *_:self.fail())
        with self.assertRaises(ValueError):
            l.capture("SIM","7A",self.p,confirmed=True,factory=lambda *_:self.fail())
        self.assertFalse(self.p.exists())

    def test_demo(self):
        l.demo(self.p,"6E",12)
        report,series=l.analyze(self.p)
        self.assertEqual(report["kind"],"simulation")
        self.assertEqual(report["target"],"6E")
        self.assertGreater(len(series),0)
