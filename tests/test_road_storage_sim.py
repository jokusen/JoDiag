import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from jodiag import road_storage_sim as s, recording_archive as a

class RoadStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"fahrt-20261223-170000-000000Z"

    def test_normal_segments_and_simulation_exclusion(self):
        with patch.object(s,"SEGMENT_ROWS",10):
            r=s.simulate(self.p,60)
            q=s.review(self.p)
            self.assertGreater(q["segments"],1)
            self.assertEqual(q["rows"],r["rows"])
            self.assertTrue(q["manifest_verified"])
            self.assertFalse(q["road_qualified"])
            self.assertFalse(q["hardware_access"])
            self.assertEqual(q["vehicle_requests_sent"],0)
            self.assertEqual(q["statuses"],{"ok":q["rows"]})
            with self.assertRaises(ValueError):a.pack(self.p.parent/"bad.zip",[self.p],confirmed=True)

    def test_pause_no_replay_burst(self):
        s.simulate(self.p,120,"host_pause")
        r=s.review(self.p)
        self.assertEqual(len(r["recorded_data_gaps"]),1)
        gap=r["recorded_data_gaps"][0]
        self.assertEqual(gap["end_s"]-gap["start_s"],15)
        self.assertGreater(max(c["max_interval_s"] for c in r["channels"]),15)

    def test_link_loss_stops(self):
        r=s.simulate(self.p,120,"link_loss")
        q=s.review(self.p)
        self.assertEqual(r["status"],"communication_stop")
        self.assertEqual(q["statuses"]["error"],1)
        self.assertLess(q["rows"],120)
        self.assertTrue(q["manifest_verified"])

    def test_completed_tamper(self):
        s.simulate(self.p,60)
        f=next(self.p.glob("measurements-*.jsonl"))
        f.write_bytes(f.read_bytes()+b" ")
        with self.assertRaises(ValueError):s.review(self.p)

    def test_incomplete_preserves_prefix(self):
        r=s.simulate(self.p,60)
        (self.p/"result.json").unlink()
        f=sorted(self.p.glob("measurements-*.jsonl"))[-1]
        with f.open("ab") as out:out.write(b'{"sequence":')
        before=f.read_bytes()
        q=s.review(self.p)
        self.assertEqual(q["status"],"incomplete")
        self.assertFalse(q["manifest_verified"])
        self.assertTrue(q["partial_tail"])
        self.assertEqual(q["rows"],r["rows"])
        self.assertEqual(f.read_bytes(),before)

    def test_bad_scope(self):
        for seconds,scenario in [(14401,"normal"),(60,"drive"),(True,"normal")]:
            with self.assertRaises(ValueError):s.simulate(self.p,seconds,scenario)
        self.assertFalse(self.p.exists())
