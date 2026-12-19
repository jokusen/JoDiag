import tempfile
import unittest
from pathlib import Path
from jodiag import j1939,can_stream,diagnostic_payload,guided
class ProtocolTests(unittest.TestCase):
    def stream(self,lines):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"can.log";p.write_text("\n".join(lines))
            return can_stream.load(p,kind="simulation")
    def test_j1939(self):
        s=self.stream(["(1) can0 0CF00400#FFFFFF0019FFFFFF","(2) can0 18FECA00#00FF6E03050AFFFF","(3) can0 0CF00400#FFFFFFFFFFFFFFFF"])
        channels,r=j1939.analyze(s,"can0")
        self.assertEqual([v for _,v in channels[0].points],[800,None])
        self.assertEqual(r["dm1"][0]["records"][0]["spn"],878)
        self.assertEqual(r["dm1"][0]["records"][0]["fmi"],5)
        self.assertFalse(r["identity_verified"])
        self.assertEqual(j1939.header("18ECFF00")["pgn"],60416)
    def test_bam(self):
        s=self.stream(["(1) can0 18ECFF00#200A0002FFCAFE00","(1.1) can0 18EBFF00#0100FF6E03050A6F","(1.2) can0 18EBFF00#02000301FFFFFFFF"])
        _,r=j1939.analyze(s,"can0")
        self.assertEqual(len(r["dm1"][0]["records"]),2)
        self.assertEqual(r["issues"],[])
        s["frames"][-1]["data"]="03 00 03 01 FF FF FF FF"
        _,r=j1939.analyze(s,"can0");self.assertFalse(r["dm1"]);self.assertEqual(r["issues"][0]["reason"],"bam_sequence_or_length")
    def test_uds(self):
        r=diagnostic_payload.decode("uds","19 02 FF","59 02 0C 12 34 56 04")
        self.assertTrue(r["records"][0]["status_bits"]["pending"])
        self.assertIsNone(r["records"][0]["status_bits"]["test_failed"])
        self.assertFalse(r["fault_memory_complete_verified"])
        self.assertEqual(diagnostic_payload.decode("uds","22 12 34","62 12 34 AB")["value_hex"],"AB")
        self.assertEqual(diagnostic_payload.decode("kwp","21 80","7F 21 12")["nrc"],"12")
        for q,r in (("19 02 FF","59 02 FF 12"),("2E 12 34","6E 12 34"),("22 12 34","62 12 35 AB")):
            with self.assertRaises(ValueError):diagnostic_payload.decode("uds",q,r)
    def test_guided(self):
        r=guided.build([{"command":"0100","records":[{"ecu":"7A","status":"ok","supported":["03","05"]}]}])
        self.assertEqual(r["steps"][0]["parameters"],["0103","0105"])
        self.assertEqual(r["vehicle_requests_sent"],0)
    def test_qualitylab(self):
        from jodiag.protocol_lab import run_all
        rows=run_all()
        self.assertEqual(len(rows),8)
        self.assertTrue(all(r["passed"] for r in rows),rows)
    def test_legacy_dm1_not_decoded(self):
        r=j1939.dm1(bytes.fromhex("00 FF 6E 03 05 8A FF FF"))
        self.assertIsNone(r["records"][0]["spn"])
        self.assertIsNone(r["records"][0]["fmi"])
    def test_empty_dm1(self):
        r=j1939.dm1(bytes.fromhex("00 FF 00 00 00 00 FF FF"))
        self.assertEqual(r["records"],[])
        self.assertTrue(r["zero_dtc_marker"])
        self.assertFalse(r["fault_memory_complete_verified"])
    def test_local_knowledge_scope(self):
        from jodiag import local_knowledge
        scope={"manufacturer":"Synthetic","variant":"A","ecu":"B","revision":"1"}
        d={"schema":"jodiag.knowledge.v1","kind":"simulation","scope":scope,"cards":[{"id":"demo","title":"Synthetic check","expected":"Synthetic only","conditions":["Test fixture"],"checks":["Inspect sample"],"source":"Synthetic"}]}
        self.assertEqual(len(local_knowledge.select(d,scope,kind="simulation")["cards"]),1)
        self.assertEqual(local_knowledge.select(d,{**scope,"revision":"2"},kind="simulation")["cards"],[])
        with self.assertRaises(ValueError):local_knowledge.select(d,scope,kind="recorded")
    def test_j1939_extended_signals(self):
        s=self.stream(["(1) can0 18FEEE00#7DFFFFFFFFFFFFFF","(2) can0 18FEEF00#FFFFFF50FFFFFFFF","(3) can0 18FEF700#FFFFFFFFF000FFFF",
                       "(4) can0 18FEFC00#FF64FFFFFFFFFFFF","(5) can0 18FEE500#64000000FFFFFFFF","(6) can0 0CF00300#FFFF50FFFFFFFFFF",
                       "(7) can0 18FEEE00#FEFFFFFFFFFFFFFF","(8) can0 18FEEE01#64FFFFFFFFFFFFFF"])
        channels,r=j1939.analyze(s,"can0")
        found={x.label.split(" SPN ")[-1]+"/"+x.label[3:5]:[v for _,v in x.points] for x in channels}
        self.assertEqual(found["110/00"],[85,None])
        self.assertEqual(found["110/01"],[60])
        self.assertEqual(found["100/00"],[320])
        self.assertEqual(found["168/00"],[12])
        self.assertEqual(found["96/00"],[40])
        self.assertEqual(found["247/00"],[5])
        self.assertEqual(found["92/00"],[80])
        self.assertEqual(r["issues"],[])
