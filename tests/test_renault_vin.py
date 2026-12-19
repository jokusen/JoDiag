import tempfile
import unittest
from pathlib import Path
from jodiag import renault_vin as v,renault_read_lab,identity_lab,kwp_live
from jodiag.kwp_lab import frame
from jodiag.simulator import SimTransport
from jodiag.auto_vehicle import valid_vin

VIN="VF1ABCDEF12345678"
XML=renault_read_lab.XML.replace("</Datas>",'<Data Name="VIN"><Bytes count="17" ascii="1"/></Data><Data Name="CRC_VIN"><Bytes count="2"/></Data></Datas>').replace("</Requests>",'<Request Name="VIN read"><Sent><SentBytes>2181</SentBytes></Sent><Received MinBytes="21"><DataItem Name="VIN" FirstByte="3"/><DataItem Name="CRC_VIN" FirstByte="20"/></Received></Request></Requests>')
class VinTests(unittest.TestCase):
    def test_crc_and_frame(self):
        self.assertEqual(v.crc(b"123456789"),bytes.fromhex("6E90"))
        b=b"\x61\x81"+VIN.encode()+v.crc(VIN.encode())
        self.assertEqual(v.parse(frame(b.hex(),ecu=0x7a),"7A")["vin"],VIN)
        with self.assertRaises(ValueError):v.parse(frame((b[:-1]+bytes([b[-1]^1])).hex(),ecu=0x7a),"7A")
        with self.assertRaises(ValueError):v.parse(frame(b.hex(),ecu=0x6e),"7A")
    def test_gated_session(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ecu.xml";p.write_text(XML)
            h=v.layout(p,None,"x65","7A")
            row={"source":str(p),"member":None,"project":"x65","target":"7A","definition_sha256":h,"identifiers":["4","ABC","0025","7308"]}
            standard={"status":"vin_unavailable","protocol_number":"5","ecus":["7A"],"vehicle_requests_sent":2}
            replies={**{c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATFI","ATPC")},
                "ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.4V","2180":frame(identity_lab.payload(),ecu=0x7a),
                "2181":frame((b"\x61\x81"+VIN.encode()+v.crc(VIN.encode())).hex(),ecu=0x7a)}
            t=SimTransport(replies)
            r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t)
            self.assertEqual(r["vin"],VIN);self.assertEqual(r["vehicle_requests_sent"],4)
            self.assertEqual(t.commands[-1],"ATPC");self.assertFalse(r["database_compatibility_verified"])
            t=SimTransport(replies)
            r=v.fallback("SIM",0,standard,[{**row,"identifiers":["4","ABC","0025","7309"]}],confirmed=True,factory=lambda *a:t)
            self.assertEqual(r["fallback_status"],"identity_changed_or_unavailable");self.assertNotIn("2181",t.commands)
            with self.assertRaises(ValueError):v.fallback("SIM",0,standard,[row],factory=lambda *a:self.fail("opened"))
            self.assertEqual(v.fallback("SIM",0,{**standard,"ecus":[]},[row],confirmed=True,factory=lambda *a:self.fail("opened"))["fallback_status"],"no_enrolled_observed_ecu")
