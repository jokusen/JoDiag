import tempfile
from pathlib import Path
import unittest
from jodiag import obd_replay,can_replay,ddt_address
from jodiag.kwp_lab import frame
from jodiag.telemetry import obd_series
from jodiag.assistant import plan

class ExtendedTests(unittest.TestCase):
    def test_numeric_new_pids_both_protocols(self):
        for pid,payload,expected in (("04","FF",100),("06","90",12.5),("07","70",-12.5),("0E","80",0),("14","64 FF",.5),("15","C8 80",1)):
            cmd="01"+pid;data="41 "+pid+" "+payload
            kwp=obd_replay.decode(cmd,frame(data))[0]
            can=can_replay.decode(cmd,[{"id":"7E8","data":f"{len(bytes.fromhex(data)):02X} "+data}])[0]
            self.assertEqual(kwp["value"],expected);self.assertEqual(can["value"],expected)
            if pid=="14":self.assertIsNone(kwp["sensor_trim_pct"])
            if pid=="15":self.assertEqual(kwp["sensor_trim_pct"],0)
    def test_sensor_trim_missing(self):
        rows=[{"command":"0114","records":obd_replay.decode("0114",frame("41 14 64 FF"))},
              {"command":"0114","records":obd_replay.decode("0114",frame("41 14 32 90"))}]
        s=obd_series(rows)
        self.assertEqual([v for _,v in s[0].points],[.5,.25])
        self.assertEqual([v for _,v in s[1].points],[None,12.5])
    def test_address_candidates_and_no_identity_claim(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"synthetic.xml"
            p.write_text('<xml><Target Name="Synthetic"><Projects><x65/></Projects><Function Name="Synthetic ECU" Address="122"/><K><KWP><FastInit/></KWP></K></Target></xml>')
            definition=ddt_address.load(p)
            t={"protocol":"kwp_fast","command":"0100","records":[{"ecu":"7A","status":"ok"},{"ecu":"6E","status":"ok"}]}
            r=ddt_address.match([t],[definition],"x65")
            self.assertEqual(r["results"][0]["candidates"],[])
            self.assertEqual(r["results"][1]["candidates"],[definition])
            self.assertFalse(r["results"][1]["identity_verified"])
            self.assertEqual(ddt_address.match([t],[definition],"other")["results"][1]["candidates"],[])
            p.write_text('<!DOCTYPE xml><xml/>')
            with self.assertRaises(ValueError):ddt_address.load(p)
    def test_assistant_no_false_all_clear(self):
        r=plan([{"command":"03","records":[{"ecu":"7A","status":"ok","codes":[]}]}])
        self.assertIn("Begrenzte",r["checks"][0]["step"])
    def test_missing_trim_report_and_print(self):
        from jodiag.reports import build
        from jodiag.print_report import save_html
        rows=[{"command":"0114","records":obd_replay.decode("0114",frame("41 14 64 FF"))}]
        report=build({"id":"demo","name":"Demo","kind":"car","confidence":"unconfirmed"},rows,"kwp_import")
        self.assertIsNone(report["measurements"][1]["mean"])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.html";save_html(p,report)
            self.assertTrue(p.is_file())
