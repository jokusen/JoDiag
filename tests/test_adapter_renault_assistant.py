import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from jodiag import canze_catalog,renault_decode,adapter_lab
from jodiag.assistant import plan

class RenaultDecodeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/"catalog.csv"
        self.q=Path(self.temp.name)/"payloads.json"
        self.p.write_text(
            ",130,0,7,0.5,10,1,V,,,02,Unsigned\n"
            ",130,8,15,2,0,0,A,,,102,Signed\n"
            ",130,16,23,1,0,0,V,,,02,Unavailable\n"
            ",130,24,31,1,0,0,V,,,02,Short\n"
            ",130,0,7,1,0,0,V,,,20,Other variant\n"
            ",7BB,24,39,0.1,0,1,V,220123,620123,02,Read\n"
            ",7BB,0,7,1,0,0,V,140000,540000,02,Not read\n")
        self.catalog=canze_catalog.load(self.p,"Q210")
    def data(self):
        return {"schema":"jodiag.renault.payloads.v1","variant":"Q210","kind":"simulation","source":"synthetic",
                "samples":[{"time_s":0,"id":"130","kind":"passive","payload":"14 FE FF"},
                           {"time_s":1,"id":"7BB","kind":"reassembled_read_response","payload":"62 01 23 00 64"},
                           {"time_s":2,"id":"7BB","kind":"reassembled_read_response","payload":"62 01 24 00 64"}]}
    def read(self,data):
        self.q.write_text(json.dumps(data));return renault_decode.load_payloads(self.q,"Q210")
    def test_numeric_signed_unsigned_and_missing(self):
        r=renault_decode.decode(self.catalog,self.read(self.data()))
        f=r["samples"][0]["fields"]
        self.assertEqual([(x["value"],x["status"]) for x in f],[(5.0,"ok"),(-4.0,"ok"),(None,"unavailable"),(None,"short_payload")])
        self.assertEqual(r["samples"][1]["fields"][0]["value"],10)
        self.assertEqual(r["unmatched_samples"],1)
        self.assertTrue(all(s.label.startswith("SIMULATION / ") for s in renault_decode.series(r)))
    def test_scope_and_invalid_payloads(self):
        for key,value in (("id","FFF"),("payload","ABC"),("time_s",True),("kind","request")):
            d=self.data();d["samples"][0][key]=value
            with self.assertRaises(ValueError):self.read(d)
        d=self.data();d["variant"]="R240"
        with self.assertRaises(ValueError):self.read(d)
    def test_no_passive_treatment_of_response(self):
        d=self.data();d["samples"][1]["kind"]="passive"
        r=renault_decode.decode(self.catalog,self.read(d))
        self.assertEqual(r["samples"][1]["fields"],[])
    def test_ambiguous_definition_excluded(self):
        self.p.write_text(self.p.read_text()+",130,0,7,1,0,0,V,,,02,Duplicate\n")
        r=renault_decode.decode(canze_catalog.load(self.p,"Q210"),self.read(self.data()))
        self.assertFalse(any(f["sid"]=="130.0" for f in r["samples"][0]["fields"]))

class AdapterAssistantTests(unittest.TestCase):
    def test_adapter_profiles(self):
        with patch("socket.create_connection",side_effect=AssertionError("network forbidden")):
            r=adapter_lab.run_all()
        self.assertEqual(len(r),6)
        self.assertTrue(all(x["passed"] and not x["hardware_access"] for x in r))
        self.assertTrue(all(set(x["commands"])<={"ATI","STDI","VTVERS","ATRV"} for x in r))
    def test_assistant_unknown_and_communication(self):
        rows=[{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":["P0133","P1999"]}]},
              {"command":"010C","records":[{"status":"NO DATA"}]}]
        p=plan(rows)
        self.assertEqual([x["step"] for x in p["checks"]],["Kommunikation prüfen","P0133","P1999"])
        self.assertIn("Herstellerdefinition",p["checks"][-1]["action"])
    def test_assistant_no_dtc_is_not_clear(self):
        r=plan([{"command":"0100","records":[{"status":"ok","supported":[]}]}])
        self.assertEqual(r["checks"][0]["step"],"Fehlercode-Abfrage fehlt")
