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
                "ATDPN":"5","ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.4V","2180":frame(identity_lab.payload(),ecu=0x7a),
                "2181":frame((b"\x61\x81"+VIN.encode()+v.crc(VIN.encode())).hex(),ecu=0x7a)}
            t=SimTransport(replies)
            r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t,delay=lambda _:None)
            self.assertEqual(r["vin"],VIN);self.assertEqual(r["vehicle_requests_sent"],4)
            self.assertEqual(t.commands[-1],"ATPC");self.assertFalse(r["database_compatibility_verified"])
            self.assertEqual(t.commands.count("ATFI"),1)
            stages=[e["stage"] for e in r["fallback_trace"]]
            self.assertLess(stages.index("pre_close"),stages.index("quiet_start"))
            self.assertLess(stages.index("quiet_complete"),stages.index("fast_init"))
            self.assertNotIn(VIN,str(r["fallback_trace"]))
            for change,expected in (({"ATFI":"BUS INIT: ERROR"},"init_not_confirmed"),({"ATDPN":"A5"},"protocol_not_fixed"),({"ATPC":"?"},"session_close_failed")):
                t=SimTransport({**replies,**change});waits=[]
                r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t,delay=waits.append)
                self.assertEqual(r["fallback_status"],expected)
                self.assertNotIn("2181",t.commands)
                self.assertIsNone(r["vin"])
                if expected=="init_not_confirmed":
                    self.assertEqual(sum(waits),5.5)
                    self.assertEqual(next(e["response"] for e in r["fallback_trace"] if e["stage"]=="fast_init"),"BUS INIT: ERROR")
            t=SimTransport(replies);waits=[]
            r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t,delay=waits.append,cancelled=lambda:len(waits)>=2)
            self.assertEqual(r["status"],"cancelled");self.assertNotIn("ATFI",t.commands)
            t=SimTransport(replies)
            r=v.fallback("SIM",0,standard,[{**row,"identifiers":["4","ABC","0025","7309"]}],confirmed=True,factory=lambda *a:t,delay=lambda _:None)
            self.assertEqual(r["fallback_status"],"identity_changed_or_unavailable");self.assertNotIn("2181",t.commands)
            with self.assertRaises(ValueError):v.fallback("SIM",0,standard,[row],factory=lambda *a:self.fail("opened"))
            self.assertEqual(v.fallback("SIM",0,{**standard,"ecus":[]},[row],confirmed=True,factory=lambda *a:self.fail("opened"))["fallback_status"],"no_enrolled_observed_ecu")
    def test_second_session_failure_blocks_partial_vin(self):
        with tempfile.TemporaryDirectory() as d:
            rows=[];transports=[]
            for target in ("7A","6E"):
                p=Path(d)/(target+".xml");p.write_text(XML.replace('Address="122"',f'Address="{int(target,16)}"'))
                rows.append({"source":str(p),"member":None,"project":"x65","target":target,
                             "definition_sha256":v.layout(p,None,"x65",target),"identifiers":["4","ABC","0025","7308"]})
                ecu=int(target,16)
                replies={**{c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1","ATFI","ATPC")},
                         "ATDPN":"5","ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.4V","2180":frame(identity_lab.payload(),ecu=ecu),
                         "2181":frame((b"\x61\x81"+VIN.encode()+v.crc(VIN.encode())).hex(),ecu=ecu)}
                if target=="6E":replies["ATFI"]="BUS INIT: ERROR"
                transports.append(SimTransport(replies))
            pending=iter(transports)
            r=v.fallback("SIM",0,{"status":"vin_unavailable","protocol_number":"5","ecus":["7A","6E"],"vehicle_requests_sent":2},
                         rows,confirmed=True,factory=lambda *a:next(pending),delay=lambda _:None)
            self.assertEqual(r["fallback_status"],"init_not_confirmed")
            self.assertIsNone(r["vin"]);self.assertEqual(r["vins"],[])
            self.assertEqual(r["vehicle_requests_sent"],4)
            self.assertTrue(all(t.closed for t in transports))
            self.assertNotIn("2181",transports[1].commands)
    def test_blank_and_non_ascii_vin(self):
        for field,status in ((bytes([255])*17,"vin_blank_or_erased"),(bytes(17),"vin_blank_or_erased"),
                             (b"\xff"+VIN[1:].encode(),"vin_invalid_encoding"),(b"I"+VIN[1:].encode(),"vin_invalid_characters")):
            r=v.parse(frame((b"\x61\x81"+field+v.crc(field)).hex(),ecu=0x7a),"7A")
            self.assertEqual(r["status"],status)
            self.assertNotIn("vin",r)
    def test_unusable_vin_allows_other_enrolled_ecu(self):
        with tempfile.TemporaryDirectory() as d:
            rows=[];transports=[]
            for target in ("7A","6E"):
                p=Path(d)/(target+".xml");p.write_text(XML.replace('Address="122"',f'Address="{int(target,16)}"'))
                rows.append({"source":str(p),"member":None,"project":"x65","target":target,
                             "definition_sha256":v.layout(p,None,"x65",target),"identifiers":["4","ABC","0025","7308"]})
                ecu=int(target,16);field=bytes([255])*17 if target=="7A" else VIN.encode()
                replies={**{c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1","ATFI","ATPC")},
                         "ATDPN":"5","ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.4V","2180":frame(identity_lab.payload(),ecu=ecu),
                         "2181":frame((b"\x61\x81"+field+v.crc(field)).hex(),ecu=ecu)}
                transports.append(SimTransport(replies))
            pending=iter(transports)
            r=v.fallback("SIM",0,{"status":"vin_unavailable","protocol_number":"5","ecus":["7A","6E"],"vehicle_requests_sent":2},
                         rows,confirmed=True,factory=lambda *a:next(pending),delay=lambda _:None)
            self.assertEqual(r["status"],"vin_read");self.assertEqual(r["vin"],VIN)
            self.assertEqual(r["fallback_results"][0]["status"],"vin_blank_or_erased")
            self.assertEqual(r["vins"][0]["ecu"],"6E")
            self.assertEqual(r["vehicle_requests_sent"],6)
            self.assertTrue(all(t.closed for t in transports))
    def test_abs_reference_scope_and_fresh_identity(self):
        import json
        from test_icarsoft_history import SAMPLE,encoded
        from test_icarsoft_vin_evidence import fixture
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"abs.xml"
            xml=XML.replace('Address="122"','Address="1"').replace("CRC_VIN","VIN_CRC")
            xml=xml.replace('<Received MinBytes="21">','<Received MinBytes="21"><ReplyBytes>6181</ReplyBytes>')
            import xml.etree.ElementTree as ET
            doc=ET.fromstring(xml)
            target=doc.find("Target");ids=target.find("AutoIdents")
            if ids is None:ids=ET.SubElement(target,"AutoIdents")
            for child in list(ids):ids.remove(child)
            ET.SubElement(ids,"AutoIdent",DiagVersion="4",Supplier="ABC",Soft="0025",Version="7308")
            p.write_text(ET.tostring(doc,encoding="unicode"))
            scn=root/"session.bin";scn.write_bytes(fixture())
            history=root/"history.log";history.write_bytes(encoded(SAMPLE))
            row=v.prepare_abs(p,None,"x65",["4","ABC","0025","7308"],scn,history)
            profile=root/"abs.json";profile.write_text(json.dumps({"schema":"jodiag.renault_abs_vin.v1","target":row}))
            self.assertEqual(v.load_abs(profile),[row])
            standard={"status":"vin_unavailable","protocol_number":"5","ecus":["7A","6E"],"vehicle_requests_sent":2}
            replies={**{c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH8101F1","ATFI","ATPC")},
                "ATDPN":"5","ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.4V","2180":frame(identity_lab.payload(),ecu=1),
                "2181":frame((b"\x61\x81"+VIN.encode()+v.crc(VIN.encode())).hex(),ecu=1)}
            t=SimTransport(replies)
            r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t,delay=lambda _:None)
            self.assertEqual(r["status"],"vin_read");self.assertTrue(r["reference_vin_matched"])
            self.assertEqual(r["vehicle_requests_sent"],4)
            self.assertEqual(r["fallback_results"][0]["ecu"],"01")
            t=SimTransport(replies)
            r=v.fallback("SIM",0,{**standard,"ecus":["7A"]},[row],confirmed=True,factory=lambda *a:t,delay=lambda _:None)
            self.assertEqual(r["fallback_status"],"clio_reference_scope_unconfirmed");self.assertEqual(t.commands,[])
            t=SimTransport({**replies,"2180":frame(identity_lab.payload().replace("7308","7309"),ecu=1)})
            r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t,delay=lambda _:None)
            self.assertEqual(r["fallback_status"],"identity_changed_or_unavailable");self.assertNotIn("2181",t.commands)
            other=b"VF1ABCDEF12345679"
            t=SimTransport({**replies,"2181":frame((b"\x61\x81"+other+v.crc(other)).hex(),ecu=1)})
            r=v.fallback("SIM",0,standard,[row],confirmed=True,factory=lambda *a:t,delay=lambda _:None)
            self.assertEqual(r["fallback_status"],"reference_vin_conflict");self.assertIsNone(r["vin"])
            scn.write_bytes(scn.read_bytes()+b"\x00")
            with self.assertRaises(ValueError):v.load_abs(profile)
