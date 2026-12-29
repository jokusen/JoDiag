import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from jodiag import adapter_discovery as a,kwp_long_logger as l

def usb(port,vid,pid,serial=None):
    return SimpleNamespace(device=port,vid=vid,pid=pid,serial_number=serial,description="test")

class DiscoveryTests(unittest.TestCase):
    def test_select_known_candidate_without_probe(self):
        rows=a.inventory([usb("COM6",None,None),usb("COM12",0x0403,0x6015,"A"),
                          usb("COM13",0x0403,0x6001,"B")])
        r=a.select(rows)
        self.assertEqual(r["port"],"COM12")
        self.assertFalse(r["adapter_identity_verified"])
        self.assertEqual(r["vehicle_requests_sent"],0)

    def test_ambiguity_and_reassigned_port(self):
        rows=a.inventory([usb("COM12",0x0403,0x6015,"A"),usb("COM18",0x0403,0x6015,"B")])
        self.assertIsNone(a.select(rows)["port"])
        self.assertEqual(a.select(rows,"B")["port"],"COM18")
        self.assertIsNone(a.select(rows,"C")["port"])
        self.assertIsNone(a.select(a.inventory([]))["port"])

    def test_connection_states(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"demo"
            l.demo(p,"7A",12,profile=l.PREP_PROFILE)
            events=list(map(json.loads,(p/"events.jsonl").read_text().splitlines()))
            self.assertEqual([x["state"] for x in events if x["event"]=="connection_state"],
                ["opening","adapter_check","setup","discovery","recording","closing","finished"])
            self.assertFalse(l.analyze(p)[0]["road_qualified"])
