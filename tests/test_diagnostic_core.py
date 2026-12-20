import unittest
from unittest.mock import patch
from jodiag import diagnostic_core as c,recorded_replay,virtual_scan
from jodiag.kwp_lab import frame
from test_icarsoft_scn import HEADER,tx,kwp,can,record

class CoreTests(unittest.TestCase):
    def test_kwp_and_can(self):
        r=c.review("kwp","01","01",b"\x21\x80",frame("61 80 01",1))
        self.assertEqual(r["payload"],b"\x61\x80\x01")
        for q,a in (("712","71A"),("18DA10F1","18DAF110")):
            r=c.review("can",q,a,b"\x22\xf1\x87",virtual_scan.frames(a,b"\x62\xf1\x87"+bytes(range(20))))
            self.assertEqual(r["status"],"positive_response")
            self.assertFalse(r["ecu_revision_verified"])
    def test_errors(self):
        q=b"\x22\x12\x34"
        for raw,status in ((virtual_scan.frames("711",b"\x62\x12\x34\x00"),"source_mismatch"),
            (virtual_scan.frames("712",b"\x62\x12\x35\x00"),"response_mismatch"),
            (virtual_scan.frames("712",b"\x62\x12\x34"),"truncated_payload"),
            (virtual_scan.frames("712",b"\x62\x12\x34"+bytes(20))[:-1],"invalid_frame"),
            (virtual_scan.frames("712",b"\x62\x12\x34\x00")*2,"ambiguous_response")):
            with self.assertRaises(c.ResponseError) as e:c.review("can","710","712",q,raw)
            self.assertEqual(e.exception.status,status)
        for nrc,expected in ((0x22,"negative_response"),(0x78,"response_pending")):
            r=c.review("can","710","712",q,virtual_scan.frames("712",bytes([0x7f,0x22,nrc])))
            self.assertEqual(r["status"],expected);self.assertIsNone(r["payload"])
        for request in (b"\x2e\x12\x34\x00",b"\x14\xff\xff\xff",b"\x10\x03",b"\x31\x01\x12\x34"):
            with self.assertRaises(ValueError):c.selector(request)
    def test_historical_read_only(self):
        # Config record matching the observed tester envelope shape.
        cfg=record(1,0x38,bytes.fromhex("0E 00 01 00 00 07 10 00 00 07 12 00 00 00"))
        raw=HEADER+cfg+tx(2,0x51,can(0,0x710,b"\x22\x12\x34"))+tx(3,0x52,can(8,0x712,b"\x62\x12\x34\x01"))+tx(4,0x51,kwp(1,0xf1,b"\x21\x80"))+tx(5,0x52,kwp(0xf1,1,b"\x61\x80\x01"))+tx(6,0x51,kwp(1,0xf1,b"\x3b\x01\x00"))+tx(7,0x52,kwp(0xf1,1,b"\x7b\x01"))
        with patch("socket.create_connection",side_effect=AssertionError("network forbidden")):
            r=recorded_replay.review(raw)
        self.assertEqual(r["read_transactions"],2)
        self.assertEqual(r["counts"],{"positive_response":2})
        self.assertEqual(r["vehicle_requests_sent"],0)
        self.assertNotIn("3B01",str(r))
    def test_assembled_needs_pair(self):
        with self.assertRaises(c.ResponseError):c.tester_payload("710","712",b"\x22\x12\x34",b"\x62\x12\x34\x01",configured_pair_matches=False)
