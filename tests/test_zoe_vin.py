import unittest
from unittest.mock import patch
from jodiag import zoe_vin as z,renault_vin
from jodiag.simulator import SimTransport
from jodiag.virtual_scan import frames
VIN="VF1ABCDEF12345678"
def raw(p,addr="765"):
    return "\n".join(f["id"]+" "+f["data"] for f in frames(addr,p))
def replies(v=VIN):
    p=bytearray(26);p[:2]=b"\x61\x80";p[7]=4;p[8:11]=b"001";p[16:20]=bytes.fromhex("140E2300")
    return {**{c:"OK" for c in z.SETUP+("ATPC",)},"ATI":"ELM","STDI":"vLinker FS r2","VTVERS":"SIM","ATRV":"14.2V",
            "10C0":raw(b"\x50\xc0"),"2180":raw(bytes(p)),"2181":raw(b"\x61\x81"+v.encode()+renault_vin.crc(v.encode())),
            "1081":raw(b"\x50\x81")}
class ZoeTests(unittest.TestCase):
    def run_case(self,changes=None,vin=VIN):
        t=SimTransport({**replies(vin),**(changes or {})})
        with patch.object(z,"validate",return_value=VIN):
            r=z.identify("SIM",0,{},confirmed=True,factory=lambda *a:t)
        self.assertTrue(t.closed)
        self.assertEqual(t.commands[-1],"ATPC")
        return r,t
    def test_success(self):
        r,t=self.run_case()
        self.assertEqual(r["vin"],VIN);self.assertEqual(r["vehicle_requests_sent"],4)
        self.assertEqual([x for x in t.commands if x in ("10C0","2180","2181","1081")],["10C0","2180","2181","1081"])
    def test_wrong_vin(self):
        r,t=self.run_case(vin="VF1ABCDEF12345679")
        self.assertEqual(r["status"],"reference_vin_conflict");self.assertIsNone(r["vin"])
    def test_bad_source(self):
        r,t=self.run_case({"2180":replies()["2180"].replace("765","763")})
        self.assertEqual(r["status"],"communication_error");self.assertNotIn("2181",t.commands)
    def test_close_failure(self):
        r,t=self.run_case({"1081":"NO DATA"})
        self.assertEqual(r["status"],"session_close_failed");self.assertIsNone(r["vin"])
    def test_crc(self):
        with self.assertRaises(ValueError):z.vin(b"\x61\x81"+VIN.encode()+b"\x00\x00")
