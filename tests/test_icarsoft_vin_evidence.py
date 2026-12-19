import unittest
from jodiag import icarsoft_vin_evidence as e,renault_vin

VIN="VF1ABCDEF12345678"
def fixture(*,source=1,key=0x72,wrong_crc=False,wrong_checksum=False,request=True,duplicate=False):
    a=bytes((0x82,source,0xf1,0x21,0x81))
    a+=bytes((sum(a)&255,))
    b=bytes((0x95,0xf1,source,0x61,0x81))+VIN.encode()+renault_vin.crc(VIN.encode())
    if wrong_crc:b=b[:-1]+bytes([b[-1]^1])
    b+=bytes(((sum(b)+(1 if wrong_checksum else 0))&255,))
    enc=lambda data:bytes(x^key for x in data)
    header=b"Brand:RENAULT\nFunction:SCN\n"
    return header.ljust(256,b"\x00")+(enc(a)*(2 if duplicate else 1) if request else b"")+b"\x00"*16+enc(b)
class VinEvidenceTests(unittest.TestCase):
    def test_exact_vin_and_frames(self):
        for key in (0,0x72,0xff):
            r=e.inspect(fixture(key=key),VIN)
            self.assertEqual(r["candidate_count"],1)
            self.assertEqual(r["candidates"][0]["ecu"],"01")
            self.assertTrue(r["candidates"][0]["vin_crc_verified"])
            self.assertNotIn(VIN,str(r))
            self.assertFalse(r["vehicle_identity_verified"])
    def test_reject_incomplete_or_unpaired(self):
        for opts in ({"wrong_crc":True},{"wrong_checksum":True},{"request":False},{"duplicate":True}):
            self.assertEqual(e.inspect(fixture(**opts),VIN)["candidate_count"],0)
        self.assertEqual(e.inspect(fixture()[:-1],VIN)["candidate_count"],0)
        self.assertEqual(e.inspect(fixture(),"VF1ABCDEF12345679")["candidate_count"],0)
    def test_wrong_format(self):
        with self.assertRaises(ValueError):e.inspect(b"arbitrary data"*50,VIN)
        with self.assertRaises(ValueError):e.inspect(fixture(),"invalid")
    def test_payload_without_kwp_frame(self):
        key=0x72
        enc=lambda data:bytes(x^key for x in data)
        header=b"Brand:RENAULT\nFunction:SCN\n".ljust(256,b"\x00")
        prefix=header+enc(b"\x21\x81")+b"\x00"*16
        data=b"\x61\x81"+VIN.encode()+renault_vin.crc(VIN.encode())
        r=e.inspect(prefix+enc(data),VIN)
        self.assertEqual(r["candidate_count"],0)
        self.assertEqual(r["payload_candidate_count"],1)
        self.assertFalse(r["payload_candidates"][0]["transport_and_source_verified"])
        self.assertNotIn(VIN,str(r))
        self.assertEqual(e.inspect(prefix+enc(data[:-1]+bytes([data[-1]^1])),VIN)["payload_candidate_count"],0)
        self.assertEqual(e.inspect(header+enc(data),VIN)["payload_candidate_count"],0)
