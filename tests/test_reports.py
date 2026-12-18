import tempfile
import unittest
from pathlib import Path
from jodiag.dtc_info import explain,summarize
from jodiag.reports import build,save
from jodiag.telemetry import layout
from jodiag.telemetry import Series
from jodiag.live import SETUP,Session,parse_reply,replay_recording
from test_live_run import Transport

VEHICLE={"id":"demo","name":"Demo","kind":"car","confidence":"unconfirmed"}
ROWS=[{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":["P0133","P1999"]},
                              {"ecu":"7E9","status":"ok","codes":[]},
                              {"status":"NO DATA"}]},
      {"command":"010C","records":[{"ecu":"7E8","status":"ok","label":"rpm","unit":"rpm","value":800}]},
      {"command":"010C","records":[{"status":"NO DATA"}]}]
class ReportsTests(unittest.TestCase):
    def test_known_unknown(self):
        self.assertTrue(explain("P0133")["known"])
        self.assertFalse(explain("P1999")["known"])
        with self.assertRaises(ValueError):explain("PZ000")
    def test_missing_is_not_empty_codes(self):
        r=summarize(ROWS)
        self.assertEqual(r[1]["codes"],[])
        self.assertIsNone(r[2]["codes"])
        self.assertEqual(summarize(ROWS[1:]),[])
    def test_report_and_exclusive_save(self):
        r=build(VEHICLE,ROWS,"can_import")
        self.assertEqual(r["vehicle"]["id"],"demo")
        self.assertEqual(r["measurements"][0]["missing"],1)
        self.assertEqual(r["measurements"][0]["mean"],800)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";save(p,r)
            with self.assertRaises(FileExistsError):save(p,r)
    def test_invalid_vehicle_or_source(self):
        with self.assertRaises(ValueError):build({**VEHICLE,"id":"../x"},ROWS,"can_import")
        with self.assertRaises(ValueError):build(VEHICLE,ROWS,"unknown")
    def test_chart_alignment(self):
        a=Series("a","V","s",((0,1),(2,None),(3,2)))
        b=Series("b","rpm","s",((1,800),(4,900)))
        domain,runs=layout([a,b])
        self.assertEqual(domain,(0,4))
        self.assertEqual(len(runs[0]),2)
        with self.assertRaises(ValueError):layout([a,Series("c","V","index",((0,1),))])
    def test_dtc_single_frame_only(self):
        self.assertEqual(parse_reply("03","7E8 04 43 01 01 33")["records"][0]["codes"],["P0133"])
        with self.assertRaises(ValueError):parse_reply("03","7E8 10 08 43 03 01 33 02 00")
    def test_dtc_once_and_discovery(self):
        t=Transport({**{c:b"OK\r>" for c in SETUP},"0100":b"7E8 06 41 00 08 18 00 00\r>","03":b"7E8 02 43 00\r>"})
        s=Session(t);s.start()
        with self.assertRaises(ValueError):s.read("03")
        s.read("0100");s.read("03")
        with self.assertRaises(ValueError):s.read("03")
        self.assertEqual(t.writes.count(b"03\r"),1)
    def test_report_preserves_unknown_and_scope(self):
        r=build(VEHICLE,ROWS,"can_import")
        self.assertFalse(r["dtc_observations"][0]["codes"][1]["known"])
        self.assertIn("not a full ECU scan",r["scope"])
        self.assertEqual(r["transactions"],ROWS)
    def test_chart_rejects_excess_channels(self):
        a=Series("a","V","s",((0,1),))
        with self.assertRaises(ValueError):layout([a]*5)

    def test_multiframe_reject_bad_sequence_and_duplicate_ecu(self):
        for raw in ("7E8 10 08 43 03 01 33 03 00\n7E8 22 05 62",
                    "7E8 10 08 43 03 01 33 03 00\n7E8 21 05 62\n7E8 02 43 00"):
            with self.assertRaises(ValueError):parse_reply("03",raw,multiframe=True)
        with self.assertRaises(ValueError):
            parse_reply("010C","7E8 10 08 41 0C 00 00 00 00",multiframe=True)
