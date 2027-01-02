"""Synthetic offline receipt evidence. No transport or device access."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jodiag import kwp_long_logger as logger, recording_archive as archive, recording_sync as sync


class ReceiptMarkerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for name in ("drive-recordings","sync-outbox","sync-receipts"):
            (self.root/name).mkdir(mode=0o700)
        transport=patch.object(sync,"send",side_effect=self.local_receipt)
        self.sender=transport.start()
        self.addCleanup(transport.stop)
        self.p=self.fixture(1)

    def fixture(self,index):
        p=self.root/"drive-recordings"/f"fahrt-20261223-19000{index}-000000Z"
        logger.demo(p,"7A",60,profile=logger.PREP_PROFILE,segmented=True,endurance=True)
        header=p/"session.json"
        data=json.loads(header.read_text())
        data["kind"]="recorded"
        header.write_text(json.dumps(data))
        return p

    def marker(self,p):
        return self.root/"sync-receipts"/(sync.source_key(p)+".json")

    def bundle(self,p):
        return self.root/"sync-outbox"/(sync.source_key(p)+".zip")

    def local_receipt(self,path,config):
        raw=path.read_bytes()
        groups,files=sync._package_groups(raw)
        return {"schema":sync.SCHEMA,"sha256":sync.sha(raw),"files":files,
                "sessions":len(groups),"requests":10,"already_present":False,
                "road_qualified":False}

    def assert_unclear(self,confirmed=0):
        self.sender.reset_mock()
        result=sync.tick(self.root,{})
        self.assertEqual(result["already_confirmed"],confirmed)
        self.assertEqual(result["receipt_marker_errors"],1)
        self.assertEqual(result["deferred"],1)
        self.assertEqual(result["sent"],0)
        self.sender.assert_not_called()

    def test_bad_marker_bytes_preserved_without_retry(self):
        marker=self.marker(self.p)
        for raw in (b"",b"{",b"{}",b"null",b"[]",b"\xff",b'{"schema":1,"schema":2}',
                    b"x"*(sync.MAX_MARKER+1)):
            with self.subTest(size=len(raw)):
                marker.write_bytes(raw)
                self.assert_unclear()
                self.assertEqual(marker.read_bytes(),raw)
        self.assertFalse(self.bundle(self.p).exists())

    def test_valid_single_then_corrupt_fields(self):
        self.assertEqual(sync.tick(self.root,{})["sent"],1)
        marker=self.marker(self.p)
        record=json.loads(marker.read_text())
        self.assertEqual(record["source_key"],sync.source_key(self.p))
        self.assertEqual(record["archive_sha256"],sync.sha(self.bundle(self.p).read_bytes()))
        self.assertEqual(sync.tick(self.root,{})["already_confirmed"],1)
        self.sender.assert_called_once()
        for field,value in (("source_key","0"*64),("archive_sha256","1"*64),
                            ("sha256","2"*64),("files",record["files"]+1),
                            ("sessions",True),("requests",-1),("road_qualified",True),
                            ("already_present",1),("mode","unknown"),("schema","foreign")):
            with self.subTest(field=field):
                raw=json.dumps({**record,field:value}).encode()
                marker.write_bytes(raw)
                self.assert_unclear()
                self.assertEqual(marker.read_bytes(),raw)

    def test_foreign_marker_and_wrong_archive(self):
        q=self.fixture(2)
        self.assertEqual(sync.tick(self.root,{})["sent"],2)
        marker=self.marker(self.p)
        original=marker.read_bytes()
        marker.write_bytes(self.marker(q).read_bytes())
        self.assert_unclear(1)
        marker.write_bytes(original)
        self.bundle(self.p).write_bytes(self.bundle(q).read_bytes())
        self.assert_unclear(1)
        self.assertEqual(marker.read_bytes(),original)

    def test_legacy_requires_exact_verified_archive(self):
        bundle=self.bundle(self.p)
        archive.pack(bundle,[self.p],confirmed=True)
        marker=self.marker(self.p)
        marker.write_text(json.dumps(self.local_receipt(bundle,{})))
        original=marker.read_bytes()
        self.assertEqual(sync.tick(self.root,{})["already_confirmed"],1)
        self.sender.assert_not_called()
        bundle.rename(self.root/"saved.zip")
        self.assert_unclear()
        self.assertEqual(marker.read_bytes(),original)
        bundle.write_bytes(b"not a zip")
        self.assert_unclear()
        self.assertEqual(bundle.read_bytes(),b"not a zip")

    @unittest.skipUnless(os.name=="posix","POSIX links")
    def test_linked_markers_and_directory_are_preserved(self):
        sync.tick(self.root,{})
        marker=self.marker(self.p)
        target=self.root/"saved.json"
        marker.rename(target)
        original=target.read_bytes()
        marker.symlink_to(target)
        self.assert_unclear()
        self.assertTrue(marker.is_symlink())
        self.assertEqual(target.read_bytes(),original)
        marker.unlink()
        marker.symlink_to(self.root/"missing")
        self.assert_unclear()
        self.assertTrue(marker.is_symlink())
        marker.unlink()
        os.link(target,marker)
        self.assert_unclear()
        self.assertEqual(target.read_bytes(),original)
        marker.unlink()
        marker.mkdir()
        self.assert_unclear()
        self.assertTrue(marker.is_dir())

    def test_unclear_marker_does_not_block_another_source(self):
        marker=self.marker(self.p)
        marker.write_bytes(b"bad")
        q=self.fixture(2)
        result=sync.tick(self.root,{})
        self.assertEqual(result["receipt_marker_errors"],1)
        self.assertEqual(result["sent"],1)
        self.sender.assert_called_once_with(self.bundle(q),{})
        self.assertEqual(marker.read_bytes(),b"bad")

    def test_multi_seed_binds_each_source_and_total_count(self):
        q=self.fixture(2)
        source=self.root/"seed.zip"
        archive.pack(source,[self.p,q],confirmed=True)
        receipt=sync.seed(source,self.root,{})
        self.assertEqual(receipt["files"],len(archive._members(self.p))+len(archive._members(q)))
        first=self.marker(self.p)
        second=self.marker(q)
        record=json.loads(first.read_text())
        self.assertEqual(record["mode"],"seed")
        self.assertNotEqual(record["source_key"],json.loads(second.read_text())["source_key"])
        self.assertEqual(sync.tick(self.root,{})["already_confirmed"],2)
        self.assertEqual(sync.seed(source,self.root,{}),receipt)
        self.sender.assert_called_once()
        original=first.read_bytes()
        first.write_bytes(second.read_bytes())
        self.assert_unclear(1)
        first.write_text(json.dumps({**record,"files":len(archive._members(self.p))}))
        self.assert_unclear(1)
        first.write_text(json.dumps(receipt))
        self.assert_unclear(1)
        first.write_bytes(original)
        cached=self.root/"sync-outbox"/("seed-"+receipt["sha256"]+".zip")
        cached.write_bytes(b"damaged")
        result=sync.tick(self.root,{})
        self.assertEqual(result["receipt_marker_errors"],2)
        self.assertEqual(result["already_confirmed"],0)
        self.sender.assert_not_called()
        self.assertEqual(first.read_bytes(),original)

    def test_seed_refuses_ambiguous_marker_before_transfer(self):
        source=self.root/"seed.zip"
        archive.pack(source,[self.p],confirmed=True)
        marker=self.marker(self.p)
        marker.write_bytes(b"{}")
        with self.assertRaises(ValueError):sync.seed(source,self.root,{})
        self.sender.assert_not_called()
        self.assertEqual(marker.read_bytes(),b"{}")

    def test_wire_receipt_validation(self):
        receipt={"schema":sync.SCHEMA,"sha256":"a"*64,"files":1,"sessions":1,
                 "requests":0,"already_present":False,"road_qualified":False}
        for field,value in (("sha256","bad"),("files",True),("sessions",0),
                            ("requests",False),("already_present","yes")):
            with self.subTest(field=field),self.assertRaises(ValueError):
                sync._verify_receipt({**receipt,field:value},receipt["sha256"])
