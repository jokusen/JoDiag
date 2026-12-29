"""Synthetic fixture-only coverage; no hardware and no external transfers."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from jodiag import kwp_long_logger as l, recording_archive as a, recording_sync as sync

class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.p=self.root/"fahrt-20261223-170000-000000Z"

    def test_roundtrip_and_legacy_comparison(self):
        r=l.demo(self.p,"7A",120,segmented=True)
        other=self.root/"legacy"
        l.demo(other,"7A",120)
        actual,files=l.read_measurements(self.p)
        old,_=l.read_measurements(other)
        self.assertGreater(len(files),1)
        self.assertEqual(len(actual),r["requests"])
        def values(rows):
            return [(x["command"],x["status"],x["raw"],x["elapsed_s"]) for x in rows]
        self.assertEqual(values(actual),values(old))
        self.assertEqual(l.analyze(self.p)[0]["channels"],l.analyze(other)[0]["channels"])
        with self.assertRaises(ValueError):a.pack(self.root/"demo.zip",[self.p],confirmed=True)

    def test_corruption_and_missing_segment(self):
        l.demo(self.p,"7A",120,segmented=True)
        _,files=l.read_measurements(self.p)
        content=files[0].read_bytes()
        files[0].write_bytes(content+b"\n")
        with self.assertRaises(ValueError):l.analyze(self.p)
        files[0].write_bytes(content)
        files[0].unlink()
        with self.assertRaises(ValueError):l.analyze(self.p)

    def test_mixed_and_missing_manifest(self):
        l.demo(self.p,"7A",60,segmented=True)
        f=self.p/"measurements.jsonl";f.touch()
        with self.assertRaises(ValueError):l.analyze(self.p)
        f.unlink()
        r=self.p/"result.json"
        data=json.loads(r.read_text());data.pop("measurement_segments")
        r.write_text(json.dumps(data))
        with self.assertRaises(ValueError):l.analyze(self.p)

    def test_archive_transport_contract_fixture(self):
        # Exercise the recorded-format path using a test-only metadata fixture
        # inside a disposable directory. Never use as real evidence.
        l.demo(self.p,"7A",120,segmented=True)
        head=self.p/"session.json"
        data=json.loads(head.read_text());data["kind"]="recorded"
        head.write_text(json.dumps(data))
        files=a._members(self.p)
        key=sync.source_key(self.p)
        z=self.root/"fixture.zip";dest=self.root/"import";dest.mkdir()
        a.pack(z,[self.p],confirmed=True)
        out,r=a.import_archive(z,dest)
        self.assertEqual(r["files"],len(files))
        self.assertEqual(key,sync.source_key(out/self.p.name))
        self.assertEqual(a.review_directory(out)["requests"],l.analyze(self.p)[0]["requests"])
        self.assertTrue(a.import_archive(z,dest)[1]["already_present"])
        for f in files:
            self.assertEqual(f.read_bytes(),(out/self.p.name/f.name).read_bytes())

    def test_motion_guard_unchanged(self):
        from test_kwp_long_logger import LongTests,frame
        fixture=LongTests()
        fixture.setUp()
        try:
            fixture.replies["010D"]=frame("41 0D 01",0x7A)
            r=fixture.capture(segmented=True)
            self.assertEqual(r["status"],"motion_detected")
            self.assertEqual(fixture.a.commands[-2:],["010D","ATPC"])
            self.assertFalse(l.analyze(fixture.p)[0]["road_qualified"])
        finally:fixture.tmp.cleanup()
