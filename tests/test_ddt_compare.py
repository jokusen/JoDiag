import tempfile
import unittest
from pathlib import Path
from jodiag import ddt_compare,renault_read_lab,multi_ecu_lab

class CompareTests(unittest.TestCase):
    def test_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a.xml";b=Path(d)/"b.xml"
            a.write_text('<EcuList><Function Name="Synthetic"><Target href="a.xml"><Projects><x65/></Projects><AutoIdents><AutoIdent DiagVersion="4" Supplier="ABC" Soft="0025" Version="7308"/></AutoIdents></Target></Function></EcuList>')
            b.write_bytes(a.read_bytes())
            r=ddt_compare.indexes([a,b],"x65","Synthetic",["4","ABC","0025","7308"])
            self.assertEqual(r["distinct_index_contents"],1)
            self.assertEqual(r["sources"][1]["duplicate_of"],"a.xml")
            self.assertTrue(r["exact_match_found"]);self.assertFalse(r["compatibility_verified"])
    def test_semantics(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a.xml";b=Path(d)/"b.xml"
            a.write_text(renault_read_lab.XML);b.write_text(renault_read_lab.XML.replace('Step=".5"','Step=".25"'))
            r=ddt_compare.compare_definitions((a,None),(b,None))
            self.assertFalse(r["byte_identical"]);self.assertFalse(r["live_authorized"])
            self.assertEqual(r["requests"][0]["status"],"different")
            self.assertEqual(ddt_compare.compare_definitions((a,None),(a,None))["requests"][0]["status"],"supported_subset_equal")
    def test_multi_ecu(self):
        r=multi_ecu_lab.run_all()
        self.assertTrue(all(x["passed"] for x in r),r)
    def test_inventory_deduplicates(self):
        from jodiag.project_inventory import build
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a.xml";b=Path(d)/"b.xml"
            a.write_text('<EcuList><Function Name="Synthetic" Address="122"><Target href="a.xml"><Projects><x65/></Projects></Target></Function></EcuList>')
            b.write_bytes(a.read_bytes())
            r=build([a,b],"x65")
            self.assertEqual(r["groups"][0]["candidate_count"],1)
            self.assertEqual(r["distinct_index_contents"],1)
