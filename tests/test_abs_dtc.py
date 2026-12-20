import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from jodiag import ddt_fault_response as d,ddt_lab,ddt_terms

def fixture():
    fields=d.LAYOUTS["triplet_split_status"]
    defs=''.join(f'<Data Name="{n}"><Bits count="{bits}"><List><Item Value="0" Text="Zero"/><Item Value="1" Text="One"/><Item Value="7" Text="Seven"/></List></Bits></Data>'
                 for n,(_,_,bits) in fields.items() if n not in ("NDTC","FirstDTC"))
    items=''.join(f'<DataItem Name="{n}" FirstByte="{pos}" BitOffset="{off}"/>' for n,(pos,off,_) in fields.items())
    return ddt_lab.XML.replace('</Datas>',defs+'</Datas>').replace('<DataItem Name="NDTC" FirstByte="2"/><DataItem Name="FirstDTC" FirstByte="3"/><DataItem Name="Status DTC" FirstByte="5"/>',items)

class ABSTests(unittest.TestCase):
    def test_split_layout(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"test.xml";p.write_text(fixture(),encoding="utf-8")
            r=d.decode(p,None,"57 03 10 01 67 10 01 A7",kind="simulation")
            self.assertEqual(r["status_layout"],"triplet_split_status")
            self.assertFalse(r["count_matches"])
            self.assertFalse(r["fault_memory_complete_verified"])
            a,b=[x["status_definition"] for x in r["records"]]
            self.assertEqual((a["type"]["raw_code"],a["historical"]["raw_code"],a["current"]["raw_code"]),(0,1,1))
            self.assertEqual((b["type"]["raw_code"],b["historical"]["raw_code"],b["current"]["raw_code"]),(1,0,1))
            self.assertEqual(a["selected_fault"]["field"],"Standard Fault")
            self.assertEqual(b["selected_fault"]["field"],"Specific Fault")
            self.assertEqual(b["selected_fault"]["raw_code"],7)
            self.assertEqual(d.decode(p,None,"57 00",kind="simulation")["decoded_count"],0)
            for raw in ("57 00 10 01 67","57 01 10 01"):
                with self.assertRaises(ValueError):d.decode(p,None,raw,kind="simulation")
            p.write_text(fixture().replace('Name="Current Failure" FirstByte="5" BitOffset="2"','Name="Current Failure" FirstByte="5" BitOffset="1"'),encoding="utf-8")
            with self.assertRaises(ValueError):d.decode(p,None,"57 00",kind="simulation")
    def test_terms(self):
        self.assertEqual(ddt_terms.annotate("Vitesse ARD")["german"],"Radgeschwindigkeit hinten rechts")
        self.assertEqual(ddt_terms.annotate("Etat fonction REF")["topic"],"abs")
