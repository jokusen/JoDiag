import json
from pathlib import Path
import tempfile
import unittest
from jodiag import recording_archive as a,kwp_long_logger as l,kwp_lab

class ArchiveTests(unittest.TestCase):
    def test_roundtrip_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"clio-stand-20261223-123456-000000Z.jsonl"
            row={"protocol":"kwp_fast","command":"010C","raw":kwp_lab.frame("41 0C 0C 80"),"status":"ok","elapsed_s":0.0}
            p.write_text(json.dumps(row)+"\n")
            z=root/"archive.zip";dest=root/"dest";dest.mkdir()
            with self.assertRaises(ValueError):a.pack(z,[p])
            a.pack(z,[p],confirmed=True)
            out,r=a.import_archive(z,dest)
            self.assertEqual((out/p.name).read_bytes(),p.read_bytes())
            self.assertFalse(r["already_present"])
            self.assertTrue(a.import_archive(z,dest)[1]["already_present"])
            self.assertEqual(a.review_directory(out)["requests"],1)
            (out/p.name).write_text("tampered")
            with self.assertRaises(ValueError):a.import_archive(z,dest)

    def test_simulation_excluded(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"fahrt-20261223-123456-000000Z"
            l.demo(p,"7A",10)
            with self.assertRaises(ValueError):a.pack(root/"bad.zip",[p],confirmed=True)

    def test_paths(self):
        for name in ("../result.json","fahrt-20261223-123456-000000Z/../result.json","/etc/passwd","fahrt-20261223-123456-000000Z/result.json/extra"):
            self.assertFalse(a._safe_relative(name))
