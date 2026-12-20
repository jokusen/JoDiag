import unittest
from unittest.mock import patch
from jodiag import clio_scan as s,renault_kwp_id
from jodiag.simulator import SimTransport
from jodiag.kwp_lab import frame

def identity(target,supplier=b"037"):
    b=bytearray(26);b[:2]=b"\x61\x80";b[7]=24;b[8:11]=supplier;b[16:20]=bytes.fromhex("8EFE1100")
    return frame(b.hex(),ecu=int(target,16))

class ScanTests(unittest.TestCase):
    def test_supplier_preserved(self):
        r=renault_kwp_id.decode(identity("26",b"\x0021"),"26")
        with patch.object(s.database,"compare",return_value=[]) as compare:
            out=s.compare_identity("db",None,{"target":"26","group":"UCH"},r)
        self.assertEqual(out["supplier_hex"],"003231")
        self.assertEqual(out["database_status"],"supplier_encoding_unconfirmed")
        self.assertFalse(out["automatic_reads_authorized"])
        self.assertEqual(compare.call_args.args[2][1],"<UNCONFIRMED>")
    def scan(self,*,ref=True,bad_target=None,voltage="12.4V"):
        plans=[{"target":a,"group":g,"member":m or "abs.xml","sha256":"a"*64} for a,g,m in s.TARGETS]
        profile={"source":"db","identifiers":["24","037","8EFE","1100"]}
        transports=[]
        for row in plans[1:]:
            a=row["target"]
            d={c:"OK" for c in ("ATPC",)+s.kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+a+"F1")}
            d.update(ATI="ELM",STDI="SIM",VTVERS="SIM",ATRV=voltage,ATDPN="5",ATFI="BUS INIT: OK")
            d["2180"]=identity("01" if a==bad_target else a)
            transports.append(SimTransport(d))
        it=iter(transports)
        standard={"status":"vin_unavailable","protocol_number":"5","ecus":["6E","7A"],"vehicle_requests_sent":2}
        fallback={**standard,"status":"vin_read" if ref else "vin_unavailable","reference_vin_matched":ref,"vehicle_requests_sent":4}
        with patch.object(s,"prepare",return_value=plans),patch.object(s.database,"load",return_value=None),patch.object(s.auto_vehicle,"identify",return_value=standard),patch.object(s.renault_vin,"fallback",return_value=fallback),patch.object(s.renault_ident_live,"definition",return_value={"sha256":"a"*64}),patch.object(s,"compare_identity",return_value={"database_status":"revision_unconfirmed"}):
            r=s.run("SIM",0,profile,confirmed=True,factory=lambda *a:next(it),delay=lambda _:None)
        return r,transports
    def test_six_targets(self):
        r,t=self.scan()
        self.assertEqual(r["identified_count"],6)
        self.assertEqual(r["vehicle_requests_sent"],9)
        self.assertEqual(r["scan_status"],"completed_known_targets")
        self.assertTrue(all(x.closed and x.commands.count("2180")==1 for x in t))
        self.assertFalse(r["full_vehicle_scan_verified"])
    def test_reference_gate(self):
        r,t=self.scan(ref=False)
        self.assertEqual(r["scan_status"],"reference_identity_unconfirmed")
        self.assertTrue(all(not x.commands for x in t))
    def test_wrong_source_stops(self):
        r,t=self.scan(bad_target="6E")
        self.assertEqual(r["scan_status"],"stopped_communication_error")
        self.assertEqual(r["identified_count"],2)
        self.assertTrue(t[1].closed)
        self.assertTrue(all(not x.commands for x in t[2:]))
    def test_voltage_stops(self):
        r,t=self.scan(voltage="11.7V")
        self.assertEqual(r["scan_status"],"stopped_voltage_unconfirmed")
        self.assertNotIn("2180",t[0].commands)
