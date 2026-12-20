import json,tempfile,unittest
from pathlib import Path
from jodiag import obd_extended as e,obd_more as m,obd_more_lab as lab
from jodiag.simulator import SimTransport
from jodiag.kwp_lab import frame

class MoreTests(unittest.TestCase):
    def test_six_protocols(self):
        self.assertTrue(all(x["passed"] for x in lab.run_all()))
    def test_info_formats(self):
        self.assertEqual(m.info(4,b"\x01"+b"CAL123".ljust(16,b"\0"),True)["calibration_ids"],["CAL123"])
        self.assertEqual(m.info(6,bytes.fromhex("02 11223344 AABBCCDD"),True)["cvn"],["11223344","AABBCCDD"])
        self.assertEqual(m.info(10,b"\x01"+b"ECM".ljust(20,b"\0"),True)["ecu_names"],["ECM"])
        self.assertEqual(m.info(8,bytes.fromhex("02 0001 0002"),True)["counters_raw"],[1,2])
        for raw in (b"\x02"+b"X"*17,b"\x01"+b"I"*17):
            with self.assertRaises(ValueError):m.info(2,raw,True)
    def test_monitor_formats(self):
        v=bytes.fromhex("81 24 00 64 00 32 00 C8 01 82 FE 00 00 00 00 FF FF")
        r=m.monitor(1,v,True)["tests"]
        self.assertTrue(r[0]["within_limits"]);self.assertNotIn("within_limits",r[1])
        self.assertEqual(m.monitor(1,bytes.fromhex("81 0064 0032"),False)["limit_type"],"minimum")
        with self.assertRaises(ValueError):m.monitor(1,v[:-1],True)
        with self.assertRaises(ValueError):m.monitor(1,v[:8]+bytes.fromhex("02 82 FE 0000 0000 FFFF"),True)
    def test_guard_and_replay(self):
        for cmd in ("04","08","050003","090F"):
            with self.assertRaises(ValueError):e.command(cmd)
        with self.assertRaises(ValueError):e.parse("6","050001","7E8 07 45 00 01 80 00 00 00")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"r.jsonl";t=SimTransport(lab.fixture("6"))
            result=e.capture("SIM",0,p,"6",advanced=True,confirmed=True,factory=lambda *a:t,kind="simulation",delay=lambda _:None)
            with self.assertRaises(ValueError):e.replay(p)
            rows=[json.loads(line) for line in p.read_text().splitlines()];rows[0]["kind"]="recorded"
            p.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            self.assertEqual(e.replay(p)["advanced_status"],result["advanced_status"])
            rows[0]["advanced"]=False;p.write_text("\n".join(json.dumps(r) for r in rows)+"\n")
            with self.assertRaises(ValueError):e.replay(p)
    def test_bad_legacy_sequence(self):
        raw=frame("49 02 02 00 00 00 54",ecu=0x7a)
        with self.assertRaises(ValueError):e.parse("5","0902",raw)
    def test_legacy_count_and_oxygen(self):
        fixture=lab.fixture("5")
        fixture["0901"]=frame("49 01 04",ecu=0x7a)
        with self.assertRaises(ValueError):e.inventory("5",fixture.__getitem__,advanced=True)
        self.assertEqual(m.oxygen(5,1,bytes.fromhex("64 00 FF"))["value"],0.4)
        self.assertEqual(m.oxygen(1,1,bytes.fromhex("64 00 FF"))["value"],0.5)
        self.assertNotIn("value",m.oxygen(0x81,1,b"\x01"))
