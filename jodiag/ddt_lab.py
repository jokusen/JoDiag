"""Synthetic DDT payload checks; not vehicle measurements."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import ddt_offline,ddt_fault_response,ddt_terms

XML="""<Root><Target Name="Synthetic"><Datas>
<Data Name="Angle papillon"><Bits count="12"><Scaled Unit="deg" Step=".5"/></Bits></Data>
<Data Name="State"><Bits count="2"><List><Item Value="1" Text="Example"/></List></Bits></Data>
<Data Name="FirstDTC"><Bits count="16"><List><Item Value="4097" Text="Synthetic fault"/></List></Bits></Data>
<Data Name="Status DTC"><Bits><List><Item Value="65" Text="Synthetic stored"/></List></Bits></Data>
<Data Name="NDTC"><Bits><Scaled/></Bits></Data>
</Datas><Requests Endian="Big">
<Request Name="Read"><Sent><SentBytes>21A0</SentBytes></Sent><Received MinBytes="5">
<DataItem Name="Angle papillon" FirstByte="3" BitOffset="2"/><DataItem Name="State" FirstByte="5" BitOffset="3"/>
</Received></Request>
<Request Name="ReadDTC"><Sent><SentBytes>17FF00</SentBytes></Sent><Received MinBytes="2"><ShiftBytesCount>3</ShiftBytesCount>
<DataItem Name="NDTC" FirstByte="2"/><DataItem Name="FirstDTC" FirstByte="3"/><DataItem Name="Status DTC" FirstByte="5"/>
</Received></Request></Requests></Target></Root>"""
def run(name):
    with TemporaryDirectory() as d:
        p=Path(d)/"synthetic.xml";p.write_text(XML)
        c=ddt_offline.catalog(p);actual="ok";expected="ok"
        try:
            if name in ("packed","enum_unknown","truncated"):
                raw={"packed":"61 A0 04 00 08","enum_unknown":"61 A0 04 00 18","truncated":"61 A0 04"}[name]
                if name=="truncated":expected="ValueError"
                r=ddt_terms.review(ddt_offline.decode(c,raw,kind="simulation"))
                if name=="packed" and not (r["values"][0]["value"]==128 and r["values"][1]["meaning"]=="Example" and r["knowledge"][0]["id"]=="throttle"):actual="wrong_value"
                if name=="enum_unknown" and r["values"][1]["status"]!="unknown":actual="wrong_enum"
            else:
                raw={"dtc_partial":"57 02 10 01 41","dtc_empty":"57 00","dtc_malformed":"57 01 10 01","dtc_excess":"57 00 10 01 41"}[name]
                if name in ("dtc_malformed","dtc_excess"):expected="ValueError"
                r=ddt_fault_response.decode(p,None,raw,kind="simulation")
                if r["fault_memory_complete_verified"]:actual="false_completion"
                if name=="dtc_partial" and not (r["decoded_count"]==1 and not r["count_matches"] and r["records"][0]["status_definition"]["meaning"]=="Synthetic stored"):actual="wrong_partial"
                if name=="dtc_empty" and r["decoded_count"]!=0:actual="wrong_count"
        except ValueError:actual="ValueError"
    return {"scenario":"ddt_"+name,"kind":"simulation","hardware_access":False,"passed":actual==expected,"expected":expected,"actual":actual}
def run_all():
    return [run(n) for n in ("packed","enum_unknown","truncated","dtc_partial","dtc_empty","dtc_malformed","dtc_excess")]
