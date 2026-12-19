import unittest
from jodiag import ddt_lab,ddt_offline,ddt_terms,ecu_inspection
class ExtendedTests(unittest.TestCase):
    def test_scenarios(self):
        r=ddt_lab.run_all()
        self.assertEqual(len(r),7)
        self.assertTrue(all(x["passed"] for x in r),r)
    def test_layout_vectors(self):
        for raw,bits,bit,endian,signed,result in [
            (b"\x80",1,0,"big",False,1),(b"\x80",1,7,"little",False,1),
            (b"\x12\x34",16,0,"little",False,0x3412),
            (b"\xf0",4,0,"big",True,-1)]:
            f={"first_byte":1,"bytes":len(raw),"bits":bits,"bit_offset":bit,"endian":endian,"signed":signed}
            self.assertEqual(ddt_offline.extract(raw,f),result)
    def test_glossary_unknown(self):
        self.assertEqual(ddt_terms.annotate("Régime moteur A1")["german"],"Motordrehzahl")
        self.assertIsNone(ddt_terms.annotate("unrecognized string")["german"])
    def test_review_queue_no_execution(self):
        g={"group":"ABS","address":"01","address_observed":False,"candidate_count":1,"candidates":[{"protocol":"KWP2000 FastInit MonoPoint"}]}
        r=ecu_inspection.plan({"project":"x65","groups":[g]})
        self.assertEqual(r["vehicle_requests_sent"],0)
        self.assertEqual(r["review_queue"][0]["state"],"installation_unconfirmed")
        self.assertFalse(r["review_queue"][0]["automatic_execution"])
