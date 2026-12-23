from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import ddt_offline as d, ddt_terms

XML="""<Root><Target Name="Synthetic"><Datas>
<Data Name="Raw bit"><Bits count="1"><Scaled/></Bits></Data>
<Data Name="Raw count"><Bits count="8"><Scaled Step="5"/></Bits></Data>
<Data Name="Raw bytes"><Bytes count="2" ascii="1"/></Data>
<Data Name="Beyond"><Bytes count="2"/></Data>
<Data Name="Signed enum"><Bits count="8" signed="1"><List><Item Value="1" Text="One"/></List></Bits></Data>
<Data Name="RPM"><Bits count="16"><Scaled Unit="rpm" Step=".25"/></Bits></Data>
</Datas><Requests Endian="Big">
<Request Name="Read"><Sent><SentBytes>21A0</SentBytes></Sent><Received MinBytes="8">
<DataItem Name="Raw bit" FirstByte="3" BitOffset="1"/>
<DataItem Name="Raw count" FirstByte="4"/>
<DataItem Name="Raw bytes" FirstByte="5"/>
<DataItem Name="Beyond" FirstByte="8"/>
<DataItem Name="Signed enum" FirstByte="4"/>
<DataItem Name="RPM" FirstByte="7"/>
</Received></Request>
</Requests></Target></Root>"""

class RawFields(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"test.xml";self.p.write_text(XML)
    def test_opt_in_and_types(self):
        legacy=d.catalog(self.p)
        self.assertEqual(len(legacy["requests"][0]["fields"]),1)
        extended=d.catalog(self.p,include_raw=True)
        self.assertEqual(len(extended["requests"][0]["fields"]),4)
        self.assertEqual(extended["skipped"]["unsupported_field"],2)
        r=d.decode(extended,"61 A0 40 02 FF 41 0C 80",kind="simulation")
        self.assertEqual([x["raw"] for x in r["values"]],[1,2,"FF41",3200])
        self.assertEqual(r["values"][-1]["value"],800)
        for v in r["values"][:3]:
            self.assertIsNone(v["unit"])
            self.assertNotIn("value",v)
        with self.assertRaises(ValueError):d.decode(extended,"61 A0 40 02 FF 41 0C 80",kind="recorded")
    def test_malformed_layouts(self):
        self.p.write_text(XML.replace('FirstByte="5"','FirstByte="5" BitOffset="1"'))
        c=d.catalog(self.p,include_raw=True)
        self.assertEqual(len(c["requests"][0]["fields"]),3)
        with self.assertRaises(ValueError):d.decode(c,"61 A0 40 02 FF 41",kind="simulation")
    def test_glossary(self):
        self.assertEqual(ddt_terms.annotate("État régulation ralenti")["german"],"Status Leerlaufregelung")
        self.assertIsNone(ddt_terms.annotate("reserve A0 22")["german"])
