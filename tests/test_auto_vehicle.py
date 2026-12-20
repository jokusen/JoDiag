import unittest
from jodiag import auto_vehicle as a
from jodiag.simulator import SimTransport
from jodiag.kwp_lab import frame

VIN="VF1ABCDEF12345678"
def can_vin(vin=VIN,ecu="7E8"):
    b=b"\x49\x02\x01"+vin.encode()
    return "\n".join(ecu+" "+x.hex(" ").upper() for x in (b"\x10\x14"+b[:6],b"\x21"+b[6:13],b"\x22"+b[13:]))
def kwp_vin(vin=VIN,ecu=0x7a):
    data=bytes(3)+vin.encode()
    return "\n".join(frame((b"\x49\x02"+bytes([i+1])+data[4*i:4*i+4]).hex(),ecu=ecu) for i in range(5))
def replies(protocol="6",vin=None,voltage="12.4V"):
    return {**{c:"OK" for c in a.SETUP+("ATPC",)},"ATI":"ELM327 v2.3","STDI":"SIM","VTVERS":"SIM","ATRV":voltage,
            "0100":"SEARCHING...\n7E8 06 41 00 08 18 00 00" if protocol=="6" else "BUS INIT: OK\n"+frame("41 00 08 18 00 00",ecu=0x7a),
            "ATDPN":"A"+protocol,"0902":vin if vin is not None else can_vin() if protocol=="6" else kwp_vin()}
class AutoTests(unittest.TestCase):
    def test_can_kwp_and_match(self):
        for p in ("5","6"):
            t=SimTransport(replies(p));r=a.identify("SIM",0,confirmed=True,factory=lambda *args:t)
            self.assertEqual(r["vin"],VIN);self.assertEqual(r["vehicle_requests_sent"],2)
            self.assertEqual(t.commands[-1],"ATPC");self.assertTrue(t.closed)
            self.assertTrue(r["standard_obd_responders"]);self.assertIn("0C",r["standard_obd_responders"][0]["advertised_pids_01_20"])
            self.assertEqual(a.match_vehicle(r,[{"id":"demo","vin":VIN}])["status"],"local_match")
    def test_conflict_and_missing(self):
        r=a.parse_vin(can_vin()+"\n"+can_vin("VF1ABCDEF12345679","7E9"),"6")
        self.assertEqual(r["status"],"vin_conflict");self.assertIsNone(r["vin"])
        self.assertEqual(a.parse_vin("NO DATA","5")["status"],"vin_unavailable")
        for raw,p in ((kwp_vin().rsplit("\n",1)[0],"5"),(can_vin().rsplit("\n",1)[0],"6"),(can_vin("VF1ABCDEFGHIJKLMN"),"6")):
            with self.assertRaises(ValueError):a.parse_vin(raw,p)
    def test_gate_and_no_retry(self):
        t=SimTransport(replies(voltage="11.7V"))
        r=a.identify("SIM",0,confirmed=True,factory=lambda *args:t)
        self.assertEqual(r["vehicle_requests_sent"],0);self.assertNotIn("0100",t.commands)
        t=SimTransport(replies(vin="NO DATA"));r=a.identify("SIM",0,confirmed=True,factory=lambda *args:t)
        self.assertEqual(r["status"],"vin_unavailable");self.assertEqual(t.commands.count("0902"),1)
        with self.assertRaises(ValueError):a.identify("SIM",0,factory=lambda *args:self.fail("opened"))
    def test_links_and_port_choice(self):
        import tempfile
        from pathlib import Path
        from jodiag import vin_links
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"links.json"
            with self.assertRaises(ValueError):vin_links.link(VIN,"demo",p=p)
            m=vin_links.link(VIN,"demo",confirmed=True,p=p)
            self.assertEqual(vin_links.load(p),m)
            self.assertEqual(a.match_vehicle({"status":"vin_read","vin":VIN},[{"id":"demo"}],m)["status"],"local_match")
            with self.assertRaises(ValueError):vin_links.link(VIN,"other",confirmed=True,p=p)
        self.assertEqual(a.preferred_port([{"port":"COM12","preferred":True}]),"COM12")
        self.assertIsNone(a.preferred_port([{"port":"COM12","preferred":True},{"port":"COM13","preferred":True}]))
    def test_can_29bit(self):
        for p in ("7","9"):
            raw=can_vin(ecu="18DAF110")
            self.assertEqual(a.parse_vin(raw,p)["vin"],VIN)
            self.assertEqual(a.parse_vin(raw.replace("18DAF110","18 DA F1 10"),p)["vin"],VIN)
    def test_unexpected_vin_source(self):
        t=SimTransport(replies(vin=can_vin(ecu="7E9")))
        r=a.identify("SIM",0,confirmed=True,factory=lambda *args:t)
        self.assertEqual(r["status"],"unexpected_vin_source")
        self.assertNotIn("vin",r)
    def test_gui_identity_read_no_hardware(self):
        import tkinter as tk
        from unittest.mock import patch
        from jodiag.auto_vehicle_gui import AutoDialog
        import time,gc
        gc.collect()
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        results=[]
        with patch("jodiag.auto_vehicle.ports",return_value=[{"port":"SIM","preferred":True}]),patch("jodiag.auto_vehicle.identify",return_value={"status":"vin_unavailable"}) as run:
            d=AutoDialog(root,results.append)
            run.assert_not_called()
            self.assertEqual(d.port.get(),"SIM")
            d.start()
            end=time.monotonic()+3
            while not results and time.monotonic()<end:
                root.update();time.sleep(.01)
            self.assertEqual(results,[{"status":"vin_unavailable"}])
            self.assertTrue(run.call_args.kwargs["confirmed"])
        del d
        gc.collect()
