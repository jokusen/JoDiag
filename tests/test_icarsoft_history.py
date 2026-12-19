import tempfile
import unittest
from pathlib import Path
from jodiag import icarsoft_history as h

VIN="VF1ABCDEF12345678"
SAMPLE=f"""[APP_PARAM]
Brand=0x00
Function=0x01
Version=V00.00

[DIAG_PARAM]
DownID=0x00
VIN={VIN}
VIN_Select=1

[VEH_INFO]
Num=2
01_Title=Fahrgestellnummer
01_Value={VIN}
02_Title=Modell
02_Value=Synthetic

[DTC_REPORT]
SysNum=1
DtcCount=1
[01_SYSTEM]
Name=Synthetic ECU
Status=Test
DtcNum=1
01_Code=ab
01_Status=Unknown
01_Content=Test fixture
"""
def encoded(text,key=0x30):
    return bytes(x^key for x in text.encode("cp1252"))
class IcarsoftHistoryTests(unittest.TestCase):
    def test_synthetic_encoding_variants(self):
        for key in (0,0x30,0x32,0x34):
            r=h.decode(encoded(SAMPLE,key))
            self.assertEqual(r["vin"],VIN)
            self.assertEqual(r["systems"][0]["records"][0]["code_raw"],"ab")
            self.assertTrue(r["count_matches"])
            self.assertFalse(r["fault_memory_complete_verified"])
            self.assertEqual(r["vehicle_requests_sent"],0)
    def test_bad_sections_and_fields(self):
        for text in (SAMPLE.replace("DtcNum=1","DtcNum=2"),
                     SAMPLE.replace("DtcCount=1","DtcCount=-1"),
                     SAMPLE.replace("01_Value="+VIN,"01_Value=VF1ABCDEF12345679"),
                     SAMPLE+"\n[APP_PARAM]\n",
                     SAMPLE.replace("Num=2","Num=999")):
            with self.assertRaises(ValueError):h.decode(encoded(text))
    def test_mismatch_and_filename(self):
        r=h.decode(encoded(SAMPLE.replace("DtcCount=1","DtcCount=2")))
        self.assertFalse(r["count_matches"])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/("20261219120000_"+VIN+"_SYNTHETIC.log");p.write_bytes(encoded(SAMPLE))
            self.assertTrue(h.load(p)["filename_vin_consistent"])
            self.assertEqual(h.load(p)["report_local_time"],"2026-12-19T12:00:00")
            q=p.with_name(p.name.replace(VIN,"VF1ABCDEF12345679"));q.write_bytes(encoded(SAMPLE))
            with self.assertRaises(ValueError):h.load(q)
    def test_comparison(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=root/("20261212120000_"+VIN+"_SYNTHETIC.log");a.write_bytes(encoded(SAMPLE))
            b=root/("20261219120000_"+VIN+"_SYNTHETIC.log")
            b.write_bytes(encoded(SAMPLE.replace("01_Status=Unknown","01_Status=Stored")))
            r=h.compare(a,b)
            self.assertEqual(r["reported_in_both"],1)
            self.assertTrue(r["records"][0]["status_changed"])
            self.assertFalse(r["repair_verified"]);self.assertNotIn(VIN,str(r))
            with self.assertRaises(ValueError):h.compare(b,a)
            b.write_bytes(encoded(SAMPLE.replace("01_Code=ab","01_Code=cd")))
            r=h.compare(a,b)
            self.assertEqual(r["reported_only_earlier"],1)
            self.assertEqual(r["reported_only_later"],1)
            b.write_bytes(encoded(SAMPLE.replace("V00.00","V00.01")))
            with self.assertRaises(ValueError):h.compare(a,b)
