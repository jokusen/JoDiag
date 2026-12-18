import unittest,tempfile,json
from pathlib import Path
from jodiag.obd_replay import decode,import_log
from jodiag.identify import report
from jodiag.database import load
class ReplayTests(unittest.TestCase):
    def test_kwp_two_ecus(self):
        rows=decode("010C","84 F1 7A 41 0C 00 00 3C\r84 F1 6E 41 0C 00 00 30\r>")
        self.assertEqual([(r["ecu"],r["value"]) for r in rows],[("7A",0),("6E",0)])
    def test_temperature(self):
        self.assertEqual(decode("0105","83 F1 7A 41 05 39 6D")[0]["value"],17)
    def test_negative(self):
        self.assertEqual(decode("0142","83 F1 7A 7F 01 12 80")[0]["nrc"],"12")
    def test_dtc_empty(self):
        self.assertEqual(decode("03","87 F1 7A 43 00 00 00 00 00 00 35")[0]["codes"],[])
    def test_dtc_nonzero(self):
        b=bytes.fromhex("83 F1 7A 43 01 33")
        self.assertEqual(decode("03",(b+bytes([sum(b)&255])).hex(" "))[0]["codes"],["P0133"])
    def test_bad_checksum(self):
        with self.assertRaises(ValueError):decode("0105","83 F1 7A 41 05 39 00")
    def test_wrong_pid(self):
        with self.assertRaises(ValueError):decode("010D","83 F1 7A 41 05 39 6D")
    def test_write_rejected(self):
        for cmd in ("04","2E1234","10C0","010C\r04"):
            with self.assertRaises(ValueError):decode(cmd,"NO DATA")
    def test_log(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log.json";p.write_text(json.dumps([{"command":"0105","response":"83 F1 7A 41 05 39 6D"}]))
            self.assertEqual(import_log(p)[0]["records"][0]["value"],17)
    def test_dtd_utf16(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"index.xml";p.write_bytes('<!DOCTYPE ecus [<!ENTITY x "test">]><ecus>&x;</ecus>'.encode("utf-16"))
            with self.assertRaises(ValueError):load(p)
    def test_batch_project_match(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"index.xml"
            p.write_text('<EcuList><Function Name="Example"><Target href="fixture.xml"><Projects><demo/></Projects><AutoIdents><AutoIdent DiagVersion="1" Supplier="ABC" Soft="0001" Version="0002"/></AutoIdents></Target></Function></EcuList>')
            rows=[["Example","1","ABC","0001","0002"],["Example","1","ABC","0001","0003"]]
            r=report([p],rows,"demo");self.assertEqual(r["exact_groups"],1)
            self.assertFalse(r["results"][0]["write_compatibility_verified"])
            self.assertEqual(report([p],rows,"other")["exact_groups"],0)
