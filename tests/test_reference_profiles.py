import copy
import unittest
import xml.etree.ElementTree as ET
from jodiag import reference_lab,reference_profiles,renault_kwp_id
from jodiag.kwp_lab import frame

class ReferenceTests(unittest.TestCase):
    def test_scenarios(self):
        r=reference_lab.run_all()
        self.assertEqual(len(r),8)
        self.assertTrue(all(x["passed"] for x in r),r)
    def test_scope_and_provenance(self):
        rows,p,s=reference_lab.fixture()
        for kind,sc in (("recorded",s),("simulation",{**s,"Version":"0003"})):
            with self.assertRaises(ValueError):reference_profiles.evaluate(rows,p,sc,kind=kind,conditions_confirmed=True)
    def test_invalid_profiles(self):
        _,p,_=reference_lab.fixture()
        for key,value in (("lower",1),("max_gap_s",0),("min_samples",True)):
            q=copy.deepcopy(p);q["rules"][0][key]=value
            with self.assertRaises(ValueError):reference_profiles.validate(q)
    def test_match_exact_and_ambiguous(self):
        payload=bytearray(26);payload[:2]=bytes.fromhex("6180");payload[7]=4;payload[8:11]=b"ABC";payload[16:20]=bytes.fromhex("00257308")
        raw=frame(payload.hex(),ecu=0x7a)
        root=ET.fromstring('<EcuList><Function Name="Injection"><Target href="a.xml"><Projects><x65/></Projects><AutoIdents><AutoIdent DiagVersion="4" Supplier="ABC" Soft="0025" Version="7308"/></AutoIdents></Target></Function></EcuList>')
        r=renault_kwp_id.match_index(raw,"7A",root,"Injection","x65")
        self.assertEqual(r["match_status"],"single_exact_file")
        self.assertFalse(r["identity_verified"])
        self.assertEqual(renault_kwp_id.match_index(raw,"7A",root,"Injection","other")["match_status"],"unconfirmed")
        other=copy.deepcopy(root[0][0]);other.set("href","b.xml");root[0].append(other)
        self.assertEqual(renault_kwp_id.match_index(raw,"7A",root,"Injection","x65")["match_status"],"ambiguous")
