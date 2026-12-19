import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
import json
from jodiag import can_stream,signal_profiles,evidence_bundle,measure_csv

LOG="""(10.000) can0 123#0064
(10.010) can0 7E8#1009621234006400
(10.020) can1 7E8#03621234
(10.030) can0 7E9#03620102
(10.040) can0 7E8#21010203
(10.050) can0 123#FFFF
(10.060) can0 123#01
"""
def profile():
    base={"unit":"V","offset":0,"bit_offset":0,"bits":16,"endian":"big","signed":False,"factor":.1,"offset_value":0,"invalid_raw":[65535]}
    return {"schema":"jodiag.signals.v1","kind":"simulation","manufacturer":"Synthetic","variant":"Synthetic","revision":"1","source":"Synthetic only","bus":"can0",
            "signals":[{**base,"name":"Passive","id":"123","prefix":None},{**base,"name":"Response","id":"7E8","prefix":"621234","offset":3}]}
class UniversalTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.p=self.root/"can.log";self.p.write_text(LOG)
    def test_interleaved_and_signal_decode(self):
        s=can_stream.load(self.p,kind="simulation")
        self.assertEqual(can_stream.inventory(s)["frame_count"],7)
        r=can_stream.responses(s,"can0",["7E8","7E9"])
        self.assertEqual(len(r["responses"]),2);self.assertEqual(r["issues"],[])
        x,m=signal_profiles.decode(profile(),s,scope_confirmed=True,reassembled=r)
        self.assertEqual([v for _,v in x[0].points],[10,None,None])
        self.assertEqual(x[1].points[0][1],10)
        self.assertFalse(m["identity_verified"])
    def test_incomplete_and_timeout(self):
        s=can_stream.load(self.p,kind="simulation")
        r=can_stream.responses(s,"can0",["7E8"],max_gap_s=.01)
        self.assertEqual(r["responses"],[])
        self.assertEqual([x["reason"] for x in r["issues"]],["interframe_timeout","orphan_consecutive_frame"])
    def test_bad_input_and_provenance(self):
        s=can_stream.load(self.p,kind="recorded")
        with self.assertRaises(ValueError):signal_profiles.decode(profile(),s,scope_confirmed=True)
        for log in ("(1) can0 800#00","(1) can0 123##100","(2) can0 123#00\n(1) can0 123#00"):
            self.p.write_text(log)
            with self.assertRaises(ValueError):can_stream.load(self.p,kind="recorded")
    def test_evidence_integrity_and_tamper(self):
        a=self.root/"report.json";a.write_text("{}")
        p=self.root/"evidence.zip"
        r=evidence_bundle.create(p,[a,self.p],confirmed=True)
        self.assertEqual(r["files_verified"],2);self.assertFalse(r["external_backup_verified"])
        with self.assertRaises(FileExistsError):evidence_bundle.create(p,[a],confirmed=True)
        q=self.root/"tamper.zip"
        with zipfile.ZipFile(p) as src,zipfile.ZipFile(q,"w") as dst:
            for n in src.namelist():dst.writestr(n,b"[]" if n=="evidence/report.json" else src.read(n))
        with self.assertRaises(ValueError):evidence_bundle.verify(q)
    def test_csv_explicit_units(self):
        p=self.root/"measure.csv";p.write_text("ms;voltage\n0;1.2\n10;\n20;1.3\n")
        d=measure_csv.convert(p,source="Synthetic",kind="simulation",calibration_status="not_applicable",time_column="ms",time_factor=.001,channels={"voltage":"V"},delimiter=";")
        self.assertEqual(d["samples"][1],{"time_s":.01,"voltage":None})
        self.assertEqual(d["samples"][2]["time_s"],.02)
    def test_qualitylab_streams(self):
        from jodiag.stream_lab import run_all
        self.assertTrue(all(x["passed"] for x in run_all()))
