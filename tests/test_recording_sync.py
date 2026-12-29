import io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import recording_sync as s, recording_archive as a, kwp_lab
class SyncTests(unittest.TestCase):
    def test_receipt_must_match(self):
        r={"schema":s.SCHEMA,"sha256":"a"*64,"files":1,"sessions":1,"requests":1,"road_qualified":False}
        self.assertEqual(s._verify_receipt(r,"a"*64),r)
        with self.assertRaises(ValueError):s._verify_receipt(r,"b"*64)
    def test_receive_roundtrip(self):
        import os
        if os.name!="posix":self.skipTest("POSIX server")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ("recording-imports","recording-reviews"):(root/name).mkdir(mode=0o700)
            p=root/"clio-stand-20261223-123456-000000Z.jsonl"
            p.write_text(json.dumps({"protocol":"kwp_fast","command":"010C","raw":kwp_lab.frame("41 0C 0C 80"),"status":"ok","elapsed_s":0.0})+"\n")
            z=root/"test.zip"
            a.pack(z,[p],confirmed=True)
            data=z.read_bytes()
            r=s.receive(io.BytesIO(data),root)
            self.assertEqual(r["requests"],1)
            self.assertFalse(r["already_present"])
            self.assertTrue(s.receive(io.BytesIO(data),root)["already_present"])
            with self.assertRaises(ValueError):s.receive(io.BytesIO(b""),root)
    def test_seed_exact_sources(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for n in ("drive-recordings","sync-receipts"):(root/n).mkdir()
            p=root/"drive-recordings"/"clio-stand-20261223-123456-000000Z.jsonl"
            p.write_text(json.dumps({"protocol":"kwp_fast","command":"010C","raw":kwp_lab.frame("41 0C 0C 80"),"status":"ok","elapsed_s":0.0})+"\n")
            z=root/"test.zip";a.pack(z,[p],confirmed=True)
            r={"files":1,"sha256":s.sha(z.read_bytes())}
            with patch.object(s,"send",return_value=r):
                self.assertEqual(s.seed(z,root,{}),r)
            self.assertTrue((root/"sync-receipts"/(s.source_key(p)+".json")).is_file())
            p.write_text("changed")
            with self.assertRaises(ValueError):s.seed(z,root,{})
