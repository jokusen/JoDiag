import unittest,tempfile,json
from pathlib import Path
from jodiag import obd_extended as e,obd_extended_lab as lab
from jodiag.simulator import SimTransport
class ExtendedTests(unittest.TestCase):
    def test_six_protocols(self):
        self.assertTrue(all(x["passed"] for x in lab.run_all()))
    def test_multi_ecu_bitmap(self):
        r=e.inventory("6",{"0100":"7E8 06 41 00 00 00 00 01\n7E9 06 41 00 08 00 00 00","0120":"7E8 06 41 20 00 02 00 00"}.__getitem__)
        self.assertEqual(r["ecus"][0]["advertised_live_pids"],["20","2F"])
        self.assertEqual(r["ecus"][1]["advertised_live_pids"],["05"])
        r=e.inventory("6",{"0100":"7E8 06 41 00 00 00 00 01","0120":"NO DATA"}.__getitem__)
        self.assertEqual(len(r["coverage_warnings"]),1)
    def test_reject_bad_frames_and_selectors(self):
        for cmd,raw in (("020200","7E8 05 42 02 01 01 71"),("0120","7E8 05 41 20 00 00 00"),("0146","7E8 03 41 45 3C")):
            with self.assertRaises(ValueError):e.parse("6",cmd,raw)
        with self.assertRaises(ValueError):e.command("04")
        with self.assertRaises(ValueError):e.inventory("6",{"0100":"7E8 06 41 00 00 00 00 01","0120":"7E9 06 41 20 00 00 00 00"}.__getitem__)
        self.assertEqual(e.parse("6","020200","7E8 05 42 02 00 00 00")["records"][0]["freeze_dtc"],None)
    def test_formula_values(self):
        for pid,raw,value in (("0110","7E8 04 41 10 01 F4",5),("0146","7E8 03 41 46 3C",20),("015E","7E8 04 41 5E 00 64",5)):
            self.assertEqual(e.parse("6",pid,raw)["records"][0]["value"],value)
    def test_replay_and_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.jsonl";t=SimTransport(lab.fixture("6"))
            with self.assertRaises(ValueError):e.capture("SIM",0,p,"6",factory=lambda *a:self.fail("opened"))
            e.capture("SIM",0,p,"6",confirmed=True,freeze=True,selected=(0x10,),factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            with self.assertRaises(ValueError):e.replay(p)
            rows=[json.loads(line) for line in p.read_text().splitlines()];rows[0]["kind"]="recorded"
            p.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            self.assertEqual(e.replay(p)["ecus"][0]["freeze_dtc"],"P0171")
            rows[-1]["confirmed"]=False;p.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            with self.assertRaises(ValueError):e.replay(p)
