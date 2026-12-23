import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import kwp_long_logger as l, recording_recovery as r, recording_archive as a

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"fahrt-20261223-190000-000000Z"
        self.result=l.demo(self.p,"7A",1200,profile=l.PREP_PROFILE,segmented=True,endurance=True)
        self.files=sorted(self.p.glob("measurements-*.jsonl"))
        self.assertGreater(len(self.files),1)
    def test_tail_read_only(self):
        (self.p/"result.json").unlink()
        f=self.files[-1]
        f.write_bytes(f.read_bytes()+b'{"unfinished":')
        e=self.p/"events.jsonl"
        e.write_bytes(e.read_bytes()+b'{"event":')
        original={x.name:x.read_bytes() for x in self.p.iterdir()}
        report,series=r.review(self.p)
        self.assertEqual(report["requests"],self.result["requests"])
        self.assertTrue(series)
        self.assertIsNone(report["result"])
        self.assertFalse(report["road_qualified"])
        self.assertEqual(report["recovery"]["omitted_tail_bytes"],{f.name:14,e.name:9})
        self.assertFalse(report["recovery"]["manifest_verified"])
        self.assertIsNone(report["recovery"]["close_confirmed"])
        self.assertEqual(original,{x.name:x.read_bytes() for x in self.p.iterdir()})
        with self.assertRaises(ValueError):a._members(self.p)
    def test_no_recover_completed(self):
        with self.assertRaises(ValueError):r.review(self.p)
    def test_no_middle_corruption(self):
        (self.p/"result.json").unlink()
        self.files[0].write_bytes(self.files[0].read_bytes()+b'{"unfinished":')
        with self.assertRaises(ValueError):r.review(self.p)
    def test_no_skip_bad_complete_line(self):
        (self.p/"result.json").unlink()
        self.files[-1].write_bytes(self.files[-1].read_bytes()+b'invalid\n')
        with self.assertRaises(ValueError):r.review(self.p)
    def test_missing_segment_rejected(self):
        (self.p/"result.json").unlink()
        self.files[0].unlink()
        with self.assertRaises(ValueError):r.review(self.p)
    def test_empty_new_segment(self):
        (self.p/"result.json").unlink()
        # Emulate a crash during creation of the next segment, following a full one.
        self.files[-1].write_bytes(b"")
        report,_=r.review(self.p)
        self.assertEqual(report["requests"],(len(self.files)-1)*l.REHEARSAL_SEGMENT_ROWS)
