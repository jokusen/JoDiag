import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from jodiag import kwp_live,kwp_lab
from jodiag.live import replay_recording
from jodiag.simulator import SimTransport

class KwpTests(unittest.TestCase):
    def test_scenarios(self):
        rows=kwp_lab.run_all()
        self.assertEqual(len(rows),7)
        self.assertTrue(all(r["passed"] for r in rows),rows)
    def test_protocol_and_commands_explicit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log.jsonl"
            for protocol,commands,confirmed in (("auto",(),True),("fast",("04",),True),("fast",(),False)):
                with self.assertRaises(ValueError):
                    kwp_live.capture("SIM",0,p,protocol,commands,confirmed=confirmed,factory=lambda *a:self.fail("Unexpected adapter open"))
            self.assertFalse(p.exists())
    def test_status_not_mixed(self):
        for raw in ("BUS INIT: ...OK","NO DATA\n"+kwp_lab.frame("41 00 08 18 00 00"),"BUS INIT: random"):
            with self.assertRaises(ValueError):kwp_live.parse_reply("0100",raw)
    def test_checksum_and_address(self):
        good=kwp_lab.frame("41 0C 0C 80")
        self.assertEqual(kwp_live.parse_reply("010C",good)["records"][0]["value"],800)
        for raw in (good[:-2]+"00",good.replace("F1","F2",1),kwp_lab.frame("41 05 50")):
            with self.assertRaises(ValueError):kwp_live.parse_reply("010C",raw)
    def test_replay_and_protocol_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log.jsonl"
            row={"command":"0100","protocol":"kwp_fast","status":"ok","raw":kwp_lab.frame("41 00 08 18 00 00")}
            p.write_text(json.dumps(row)+"\n")
            self.assertEqual(replay_recording(p)[0]["records"][0]["status"],"ok")
            p.write_text(json.dumps(row)+"\n"+json.dumps({**row,"protocol":"kwp_slow"})+"\n")
            with self.assertRaises(ValueError):replay_recording(p)
    def test_cleanup_failure_not_success(self):
        replies={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00")}
        replies.update({"0100":kwp_lab.frame("41 00 08 18 00 00"),"ATPC":"?"})
        t=SimTransport(replies)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(OSError,"close failed"):
                kwp_live.capture("SIM",0,Path(d)/"log.jsonl","fast",confirmed=True,factory=lambda *a:t)
        self.assertTrue(t.closed)
        self.assertEqual(t.commands[-1],"ATPC")
