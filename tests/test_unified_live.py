import tempfile,unittest
from pathlib import Path
from jodiag import unified_live as u,virtual_scan,live,fault_reasoning
from jodiag.simulator import SimTransport
from jodiag.kwp_lab import frame

from jodiag.unified_lab import replies,run_all
class UnifiedTests(unittest.TestCase):
    def test_six_protocols(self):
        with tempfile.TemporaryDirectory() as d:
            for proto in "456789":
                t=SimTransport(replies(proto));p=Path(d)/(proto+".jsonl")
                r=u.capture("SIM",0,p,proto,("010C",),confirmed=True,read_dtc=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
                self.assertEqual(r,"ok");self.assertEqual(t.commands[-1],"ATPC");self.assertTrue(t.closed)
                with self.assertRaises(ValueError):u.replay(p)
    def test_guards(self):
        with tempfile.TemporaryDirectory() as d:
            for i,(override,expected) in enumerate((({"ATRV":"11.0V"},"voltage_unconfirmed"),({"ATDPN":"8"},"protocol_mismatch"),({"0100":"NO DATA"},"NO DATA"),({"010C":"7E9 04 41 0C 0C 80"},"unexpected_source"))):
                t=SimTransport({**replies("6"),**override})
                r=u.capture("SIM",0,Path(d)/(str(i)+".jsonl"),"6",("010C",),confirmed=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
                self.assertEqual(r,expected);self.assertEqual(t.commands[-1],"ATPC")
                if expected!="unexpected_source":self.assertNotIn("010C",t.commands)
            with self.assertRaises(ValueError):u.capture("SIM",0,Path(d)/"write.jsonl","6",("04",),confirmed=True)
    def test_reasoning(self):
        rows=[{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":["P0171"]}]}]
        r=fault_reasoning.review(rows)
        self.assertEqual(r["findings"][0]["code"],"P0171")
        self.assertTrue(all(x["state"]=="unconfirmed" for x in r["findings"][0]["candidate_causes"]))
        self.assertEqual(r["causal_conclusions"],0)
        self.assertTrue(all(x["passed"] for x in run_all()))
    def test_recorded_parser_roundtrip_fixture(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"synthetic.jsonl";t=SimTransport(replies("9"))
            u.capture("SIM",0,p,"9",("010C",),confirmed=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            # Deliberately test parser with recorded schema fixture only in a temp dir.
            rows=[json.loads(line) for line in p.read_text().splitlines()];rows[0]["kind"]="recorded"
            p.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            self.assertEqual(u.replay(p)[-1]["records"][0]["value"],800)
            self.assertEqual(live.replay_recording(p)[-1]["records"][0]["value"],800)
            rows=[r for r in rows if r.get("event")!="protocol_check"]
            p.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            with self.assertRaises(ValueError):u.replay(p)
