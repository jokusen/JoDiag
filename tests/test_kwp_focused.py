import tempfile
from pathlib import Path
import unittest
from jodiag import kwp_live,kwp_lab,lambda_review,renault_kwp_id
from jodiag.simulator import SimTransport
from jodiag.assistant import plan

class FocusedTests(unittest.TestCase):
    def test_explicit_target_and_pacing(self):
        commands=kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATPC")
        t=SimTransport({**{c:"OK" for c in commands},"0100":kwp_lab.frame("41 00 00 00 10 00",ecu=0x7a),
            "0114":kwp_lab.frame("41 14 50 80",ecu=0x7a)})
        pauses=[]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log.jsonl"
            r=kwp_live.capture("SIM",0,p,"fast",("0114",),3,confirmed=True,target="7A",focused=True,
                               factory=lambda *a:t,delay=pauses.append)
            self.assertEqual(r,"ok")
            self.assertEqual(pauses,[.1]*3)
            self.assertEqual(len(kwp_live.replay(p)),4)
        self.assertIn("ATSH817AF1",t.commands)
        self.assertEqual(t.commands[-1],"ATPC")
        self.assertTrue(t.closed)
    def test_target_rejects_wrong_sender_and_unsafe_options(self):
        with self.assertRaises(ValueError):
            kwp_live.target_reply("0100",kwp_lab.frame("41 00 00 00 10 00",ecu=0x6e),"7A")
        for options in ({"target":"33"},{"target":"7A;04"},{"focused":True},{"target":"7A","focused":True,"read_dtc":True}):
            with self.assertRaises(ValueError):
                kwp_live.capture("SIM",0,Path("unused.jsonl"),"fast",("0114",),confirmed=True,**options)
    def test_id_decode(self):
        d=bytearray(26);d[:2]=bytes.fromhex("6180");d[7]=4;d[8:11]=b"ABC";d[16:20]=bytes.fromhex("00257308")
        r=renault_kwp_id.decode(kwp_lab.frame(d.hex(),ecu=0x7a),"7A")
        self.assertEqual((r["diagnostic_version"],r["supplier_hex"],r["software"],r["version"]),("4","414243","0025","7308"))
        self.assertFalse(r["identity_verified"])
        with self.assertRaises(ValueError):renault_kwp_id.decode(kwp_lab.frame("6180",ecu=0x7a),"7A")
    def test_lambda_roles_and_sparse_samples(self):
        from jodiag.obd_replay import decode
        rows=[]
        for i,(p,v) in enumerate((("14","20"),("15","4E"),("14","A0"),("15","4E"))):
            rows.append({"command":"01"+p,"elapsed_s":i*3,"records":decode("01"+p,kwp_lab.frame("41 "+p+" "+v+" 80",ecu=0x7a))})
        r=lambda_review.review(rows,"7A",roles_confirmed=True)
        self.assertEqual(r["channels"]["2"]["span_v"],0)
        self.assertEqual(r["channels"]["1"]["max_gap_s"],6)
        self.assertEqual(r["assessment"],"descriptive_only")
        self.assertNotIn("role",lambda_review.review(rows,"7A")["channels"]["1"])
    def test_expected_negative_is_not_communication_error(self):
        r=plan([{"command":"0100","records":[{"ecu":"6E","status":"ok","supported":["0C"]}]},
                {"command":"0114","records":[{"ecu":"6E","status":"negative_response","nrc":"12"}]}])
        self.assertIn("Nicht unterstützte Abfrage",[c["step"] for c in r["checks"]])
        self.assertNotIn("Kommunikation prüfen",[c["step"] for c in r["checks"]])
