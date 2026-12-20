import json,tempfile,unittest
from pathlib import Path
from jodiag import obd_extended as e,obd_status as s,obd_extended_lab as lab
from jodiag.simulator import SimTransport
from jodiag.kwp_lab import frame

from jodiag.obd_status_lab import fixture

class StatusTests(unittest.TestCase):
    def test_six_protocols(self):
        for proto in "456789":
            with self.subTest(proto=proto),tempfile.TemporaryDirectory() as d:
                t=SimTransport(fixture(proto));p=Path(d)/"a.jsonl"
                result=e.capture("SIM",0,p,proto,confirmed=True,health=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
                rows=next(iter(result["emissions_status"].values()))
                self.assertEqual(rows["03"]["codes"],["P0171"])
                self.assertEqual(rows["07"]["codes"],["P0301"])
                self.assertEqual(rows["0101"]["dtc_count"],1)
                self.assertEqual(rows["0141"]["monitors"][0]["status"],"incomplete")
                self.assertEqual(rows["0141"]["monitors"][1]["enabled"],False)
                self.assertEqual(rows["0A"]["status"],"not_applicable_protocol" if proto in "45" else "ok")
                self.assertEqual("0A" in t.commands,proto not in "45")
                self.assertEqual(t.commands[-1],"ATPC")
                with self.assertRaises(ValueError):e.replay(p)
                data=[json.loads(line) for line in p.read_text().splitlines()];data[0]["kind"]="recorded"
                p.write_text("\n".join(json.dumps(r) for r in data)+"\n")
                self.assertEqual(e.replay(p)["emissions_status"],result["emissions_status"])
    def test_diesel_and_unknown_baseline(self):
        r=s.monitor(1,bytes.fromhex("00 0F 4B 42"))
        m={x["monitor"]:x for x in r["monitors"]}
        self.assertEqual(r["ignition"],"compression")
        self.assertEqual(m["C6"]["label"],"Partikelfilter")
        self.assertEqual(m["C6"]["status"],"incomplete")
        self.assertEqual(m["C0"]["status"],"complete")
        self.assertNotIn("C2",m)
        c=s.monitor(0x41,bytes.fromhex("00 0C 08 08"))
        self.assertEqual(s.correlate_cycle(c,{"status":"not_observed"})["monitors"][0]["status"],"support_unknown")
    def test_empty_invalid_multiframe(self):
        self.assertEqual(e.parse("6","07","7E8 02 47 00")["records"][0]["codes"],[])
        self.assertEqual(e.parse("5","07",frame("47 00 00 00 00 00 00",ecu=0x7a))["records"][0]["codes"],[])
        r=e.parse("6","0A","7E8 10 08 4A 03 01 71 03 01\n7E8 21 C1 23")
        self.assertEqual(r["records"][0]["codes"],["P0171","P0301","U0123"])
        for proto,cmd,raw in (("6","07","7E8 04 47 02 03 01"),("6","07","7E8 04 43 01 03 01"),("5","0A",frame("4A 00",ecu=0x7a)),("6","0101","7E8 05 41 01 00 00 00")):
            with self.assertRaises(ValueError):e.parse(proto,cmd,raw)
        with self.assertRaises(ValueError):e.command("04")
    def test_missing_and_negative_not_empty(self):
        q={"0100":"7E8 06 41 00 80 00 00 00\n7E9 06 41 00 00 00 00 00",
           "03":"7E8 02 43 00","07":"NO DATA","0A":"7E8 03 7F 0A 11","0101":"7E8 06 41 01 00 07 00 00"}
        r=e.inventory("6",q.__getitem__,health=True)["emissions_status"]
        self.assertEqual(r["7E8"]["07"]["status"],"not_observed")
        self.assertEqual(r["7E8"]["0A"]["status"],"negative_response")
        self.assertEqual(r["7E9"]["03"]["status"],"not_observed")
        self.assertEqual(r["7E9"]["0101"]["status"],"not_advertised")
        q["07"]="7EA 02 47 00"
        with self.assertRaises(ValueError):e.inventory("6",q.__getitem__,health=True)
        q["07"]="7E8 03 7F 07 78"
        with self.assertRaises(ValueError):e.inventory("6",q.__getitem__,health=True)
