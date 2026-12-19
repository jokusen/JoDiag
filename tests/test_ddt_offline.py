import tempfile
import unittest
from pathlib import Path
from jodiag import ddt_offline,project_inventory

XML="""<Root><Target Name="Synthetic"><Datas>
<Data Name="RPM"><Bits count="16"><Scaled Unit="rpm" Step=".25"/></Bits></Data>
<Data Name="Temp"><Bits signed="1"><Scaled Unit="C" Offset="-10" DivideBy="2"/></Bits></Data>
<Data Name="FirstDTC"><Bits count="16"><List><Item Value="4097" Text="Synthetic fault"/></List></Bits></Data>
</Datas><Requests>
<Request Name="Read"><Sent><SentBytes>21A0</SentBytes></Sent><Received MinBytes="5">
<DataItem Name="RPM" FirstByte="3" Endian="Big"/><DataItem Name="Temp" FirstByte="5" Endian="Little"/>
</Received></Request>
<Request Name="Write"><Sent><SentBytes>3BA0</SentBytes></Sent><Received MinBytes="5"/></Request>
</Requests></Target></Root>"""
class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/"synthetic.xml";self.p.write_text(XML)
    def test_numeric(self):
        c=ddt_offline.catalog(self.p)
        self.assertEqual(len(c["requests"]),1)
        r=ddt_offline.decode(c,"61 A0 0C 80 FE",kind="simulation")
        self.assertEqual([x["value"] for x in r["values"]],[800,-6])
        self.assertFalse(r["identity_verified"])
        for x in ("61 A0 0C","61 A1 0C 80 FE","7B A0 0C 80 FE"):
            with self.assertRaises(ValueError):ddt_offline.decode(c,x,kind="simulation")
    def test_dtc_lookup(self):
        r=ddt_offline.dtc_lookup(self.p,None,"FirstDTC",4097)
        self.assertEqual(r["meaning"],"Synthetic fault")
        self.assertEqual(ddt_offline.dtc_lookup(self.p,None,"FirstDTC",123)["status"],"unknown")
        self.assertFalse(r["identity_verified"])
    def test_non_aligned_big_supported(self):
        self.p.write_text(XML.replace('FirstByte="3"','FirstByte="3" BitOffset="1"'))
        c=ddt_offline.catalog(self.p)
        self.assertEqual([x["name"] for x in c["requests"][0]["fields"]],["RPM","Temp"])
        self.assertEqual(ddt_offline.decode(c,"61 A0 06 40 00",kind="simulation")["values"][0]["value"],800)
    def test_project_inventory(self):
        self.p.write_text('<EcuList><Function Name="Synthetic" Address="122"><Target href="a.xml"><Projects><x65/></Projects><Protocol>KWP</Protocol></Target><Target href="b.xml"><Projects><x99/></Projects></Target></Function></EcuList>')
        r=project_inventory.build([self.p],"x65",[{"address":"7A"},{"address":"6E"}])
        self.assertEqual(r["groups"][0]["candidate_count"],1)
        self.assertTrue(r["groups"][0]["address_observed"])
        self.assertEqual(r["observed_without_index_address"],["6E"])
    def test_inherited_endian_and_ambiguous_request(self):
        self.p.write_text(XML.replace("<Requests>",'<Requests Endian="Big">').replace(' Endian="Big"/>','/>'))
        c=ddt_offline.catalog(self.p)
        self.assertEqual(ddt_offline.decode(c,"61 A0 0C 80 FE",kind="simulation")["values"][0]["value"],800)
        s=XML.replace("</Requests>",'<Request Name="Duplicate"><Sent><SentBytes>21A0</SentBytes></Sent><Received MinBytes="5"/></Request></Requests>')
        self.p.write_text(s)
        c=ddt_offline.catalog(self.p)
        self.assertEqual(c["requests"],[])
        self.assertEqual(c["ambiguous_prefixes"],["61A0"])
