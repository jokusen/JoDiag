import unittest
from jodiag import icarsoft_scn as s,renault_vin

VIN="VF1ABCDEF12345678"
HEADER=b"Brand:RENAULT\nFunction:SCN\nSN:SECRET-SYNTHETIC\n".ljust(256,b"\0")
def record(seq,kind,content,tick=None):
    body=seq.to_bytes(2,"big")+(seq if tick is None else tick).to_bytes(4,"big")+bytes([kind])+content
    return s.transform(len(body).to_bytes(2,"big")+body)
def tx(seq,kind,data):
    if data is None:inner=b"\0\0"
    else:inner=b"\1\0"+(len(data)+2).to_bytes(2,"little")+data
    return record(seq,kind,bytes([0x1d if kind==0x51 else 0x1e])+len(inner).to_bytes(2,"big")+inner)
def kwp(target,source,payload):
    b=bytes([0x80+len(payload),target,source])+payload
    return b+bytes([sum(b)&255])
def can(direction,ident,payload,assembled=False):
    data=(bytes([0x10|(len(payload)>>8),len(payload)&255])+payload+b"\0"*3
          if assembled else (bytes([len(payload)])+payload).ljust(8,b"\0"))
    return bytes([direction])+ident.to_bytes(4,"little")+data
class SCNTests(unittest.TestCase):
    def test_kwp_vin(self):
        p=b"\x61\x81"+VIN.encode()+renault_vin.crc(VIN.encode())
        raw=HEADER+tx(1,0x51,kwp(1,0xf1,b"\x21\x81"))+tx(2,0x52,kwp(0xf1,1,p))
        r=s.inspect(raw,VIN);t=r["transactions"][0]
        self.assertEqual(r["record_count"],2);self.assertEqual(t["status"],"positive_response")
        self.assertTrue(t["frame_checksums_valid"]);self.assertTrue(t["vin_crc_verified"])
        self.assertTrue(t["vin_matches_reference"]);self.assertNotIn(VIN,str(r))
        self.assertNotIn("SECRET-SYNTHETIC",str(r));self.assertEqual(r["vehicle_requests_sent"],0)
    def test_can_assembled_and_empty(self):
        p=b"\x61\x81"+VIN.encode()+renault_vin.crc(VIN.encode())
        q=can(0,0x752,b"\x21\x81")
        raw=HEADER+tx(1,0x51,q)+tx(2,0x52,can(8,0x772,p,True))+tx(3,0x51,q)+tx(4,0x52,None)
        r=s.inspect(raw,VIN);a,b=r["transactions"]
        self.assertEqual(a["transport_candidate"],"can_record_candidate");self.assertEqual(a["response_address"],"772")
        self.assertEqual(a["response_payload_form"],"tester_assembled");self.assertTrue(a["vin_crc_verified"])
        self.assertEqual(b["status"],"no_embedded_response");self.assertFalse(r["full_bus_capture_verified"])
    def test_invalid_framing_and_sequence(self):
        a=tx(1,0x51,kwp(1,0xf1,b"\x21\x81"))
        for raw in (HEADER+a[:-1],HEADER+tx(2,0x51,kwp(1,0xf1,b"\x21\x81")),HEADER+a+b"\0"):
            with self.assertRaises(ValueError):s.inspect(raw)
    def test_mismatch_and_unclassified(self):
        q=kwp(1,0xf1,b"\x21\x81")
        raw=HEADER+tx(1,0x51,q)+tx(2,0x52,kwp(0xf1,2,b"\x61\x81"))+tx(3,0x51,q)+tx(4,0x52,kwp(0xf1,1,b"\x7f\x21\x12"))+tx(5,0x51,q)+tx(6,0x52,b"\x00")
        r=s.inspect(raw)
        self.assertEqual([x["status"] for x in r["transactions"]],["source_mismatch","negative_response","unclassified_embedded_data"])
        self.assertEqual(r["transactions"][1]["nrc"],"12")
    def test_key_and_unknown_records(self):
        self.assertEqual(s.transform(s.transform(bytes(range(256)))),bytes(range(256)))
        raw=HEADER+b"".join(record(i,0x61,b"\x00\x72") for i in range(1,116))
        r=s.inspect(raw);self.assertEqual(r["record_count"],115);self.assertEqual(r["transaction_count"],0)
        self.assertEqual(r["record_type_counts"],{"61":115})
