"""Disposable synthetic archive-contract fixtures only; no vehicle or SSH."""
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from jodiag import kwp_long_logger as l, recording_archive as a, recording_sync as s

class LongSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        for n in ("drive-recordings","sync-outbox","sync-receipts","recording-imports","recording-reviews"):
            (self.root/n).mkdir(mode=0o700)
    def fixture(self,index,seconds=60):
        p=self.root/"drive-recordings"/f"fahrt-20261223-19000{index}-000000Z"
        l.demo(p,"7A",seconds,profile=l.PREP_PROFILE,segmented=True,endurance=True)
        # Existing archive tests use a recorded-format fixture ONLY in a disposable
        # directory to exercise the receiver contract. Not real evidence.
        h=p/"session.json"
        data=json.loads(h.read_text());data["kind"]="recorded"
        h.write_text(json.dumps(data))
        return p
    def test_bad_cache_does_not_block_next(self):
        p,q=self.fixture(1),self.fixture(2)
        bad=self.root/"sync-outbox"/(s.source_key(p)+".zip")
        bad.write_bytes(b"bad zip")
        def sent(path,config):
            return {"files":len(a._members(q))}
        with patch.object(s,"send",side_effect=sent) as sender:
            r=s.tick(self.root,{})
        self.assertEqual(r["sent"],1)
        self.assertEqual(r["local_package_errors"],1)
        self.assertEqual(sender.call_count,1)
        self.assertEqual(bad.read_bytes(),b"bad zip")
        self.assertFalse((self.root/"sync-receipts"/(s.source_key(p)+".json")).exists())
    def test_wrong_cached_source(self):
        p,q=self.fixture(1),self.fixture(2)
        bad=self.root/"sync-outbox"/(s.source_key(p)+".zip")
        a.pack(bad,[q],confirmed=True)
        with self.assertRaises(ValueError):s._check_package(bad,s.source_key(p),p.name)
    def test_retry_after_transport_failure(self):
        p=self.fixture(1)
        with patch.object(s,"send",side_effect=OSError("offline")):
            r=s.tick(self.root,{})
        self.assertTrue(r["transfer_stopped"])
        self.assertEqual(r["sent"],0)
        self.assertFalse(list((self.root/"sync-receipts").iterdir()))
        bundle=next((self.root/"sync-outbox").glob("*.zip"))
        before=bundle.read_bytes()
        with patch.object(s,"send",return_value={"files":len(a._members(p))}):
            self.assertEqual(s.tick(self.root,{})["sent"],1)
        self.assertEqual(bundle.read_bytes(),before)
    def test_hour_receiver_roundtrip(self):
        if os.name!="posix":self.skipTest("POSIX receiver")
        p=self.fixture(1,3600)
        key=s.source_key(p)
        originals={f.name:f.read_bytes() for f in a._members(p)}
        def local_receiver(path,config):
            return s.receive(io.BytesIO(path.read_bytes()),self.root)
        with patch.object(s,"send",side_effect=local_receiver):
            self.assertEqual(s.tick(self.root,{})["sent"],1)
            self.assertEqual(s.tick(self.root,{})["already_confirmed"],1)
        receipt=json.loads((self.root/"sync-receipts"/(key+".json")).read_text())
        imported=self.root/"recording-imports"/receipt["sha256"]/p.name
        self.assertEqual(originals,{f.name:f.read_bytes() for f in a._members(imported)})
        self.assertGreater(receipt["requests"],800)
        self.assertFalse(receipt["road_qualified"])
        bundle=next((self.root/"sync-outbox").glob("*.zip"))
        print("HOUR_ARCHIVE",receipt["requests"],receipt["files"],bundle.stat().st_size,sum(map(len,originals.values())))
