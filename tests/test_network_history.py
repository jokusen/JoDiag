import asyncio
import contextlib
import io
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from jodiag.elm_probe import COMMANDS
from jodiag.network import ble_probe, tcp_probe, ble_settings, main
from jodiag.tcp_transport import validate_endpoint,TcpTransport
from jodiag.live import SETUP,replay_recording
from jodiag.live_run import capture
from jodiag.history import list_reports,compare
from jodiag.reports import build,save
from jodiag.rdks_archive import warning_category,analyze

RESPONSES={"ATI":"ELM327 v2.3","STDI":"?","VTVERS":"?","ATRV":"12.4V"}
ADDRESS="00:11:22:33:44:55"
TX="0000fff1-0000-1000-8000-00805f9b34fb"
RX="0000fff2-0000-1000-8000-00805f9b34fb"

class FakeBle:
    def __init__(self,address,timeout):
        self.commands=[];self.closed=False;self.stopped=False
    async def __aenter__(self):return self
    async def __aexit__(self,*exc):self.closed=True
    async def start_notify(self,rx,cb):self.cb=cb
    async def stop_notify(self,rx):self.stopped=True
    async def write_gatt_char(self,tx,data,response):
        self.commands.append(data)
        command=data.decode().strip()
        self.cb(None,bytearray(RESPONSES[command].encode()+b"\r"))
        self.cb(None,bytearray(b">"))

class NetworkTests(unittest.TestCase):
    def server(self,responses):
        listener=socket.socket()
        listener.bind(("127.0.0.1",0));listener.listen(1);listener.settimeout(4)
        endpoint=listener.getsockname()
        commands=[];errors=[]
        def work():
            try:
                with listener:
                    conn,_=listener.accept()
                    with conn:
                        conn.settimeout(4)
                        with conn.makefile("rb") as f:
                            data=bytearray()
                            while True:
                                b=f.read(1)
                                if not b:break
                                if b!=b"\r":data.extend(b);continue
                                command=data.decode();data.clear();commands.append(command)
                                conn.sendall(responses[command].encode()+b"\r")
                                conn.sendall(b">")
            except Exception as exc:errors.append(str(exc))
        t=threading.Thread(target=work,daemon=True);t.start()
        self.addCleanup(t.join,5)
        return endpoint,commands,errors,t

    def test_tcp_probe_loopback(self):
        endpoint,commands,errors,t=self.server(RESPONSES)
        self.assertEqual(tcp_probe(*endpoint)["voltage_v"],12.4)
        t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual(commands,list(COMMANDS));self.assertEqual(errors,[])

    def test_tcp_capture_loopback(self):
        endpoint,commands,errors,t=self.server({**{c:"OK" for c in SETUP},"0100":"7E8 06 41 00 08 18 00 00","010C":"7E8 04 41 0C 0C 80"})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.jsonl"
            self.assertEqual(capture(*endpoint,p,("010C",),confirmed=True,factory=TcpTransport,delay=lambda s:None),"ok")
            self.assertEqual(replay_recording(p)[-1]["records"][0]["value"],800)
        t.join(5)
        self.assertEqual(commands,[*SETUP,"0100","010C"]);self.assertEqual(errors,[])

    def test_tcp_reject_public_and_bad_port(self):
        for host,port in (("example.com",1),("8.8.8.8",1),("224.0.0.1",1),("192.168.0.1",0),("192.168.0.1",True)):
            with self.assertRaises(ValueError):validate_endpoint(host,port)

    def test_ble_adapter_only(self):
        f=FakeBle(ADDRESS,10)
        r=asyncio.run(ble_probe(ADDRESS,TX,RX,client_factory=lambda *a,**k:f))
        self.assertEqual(r["voltage_v"],12.4)
        self.assertEqual(f.commands,[(c+"\r").encode() for c in COMMANDS])
        self.assertTrue(f.closed and f.stopped)

    def test_ble_trailing_data(self):
        class Bad(FakeBle):
            async def write_gatt_char(self,tx,data,response):
                self.cb(None,bytearray(b"ELM>garbage"))
        f=Bad(ADDRESS,10)
        with self.assertRaises(ValueError):
            asyncio.run(ble_probe(ADDRESS,TX,RX,client_factory=lambda *a,**k:f))
        self.assertTrue(f.closed and f.stopped)

    def test_ble_bad_address_or_uuid(self):
        for address,tx,rx in (("not-address",TX,RX),(ADDRESS,"bad",RX)):
            with self.assertRaises(ValueError):ble_settings(address,tx,rx)

    def test_cli_no_confirmation(self):
        with patch("sys.argv",["network","tcp-probe","--host","127.0.0.1","--port","1"]),patch("jodiag.network.tcp_probe") as probe:
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):main()
            probe.assert_not_called()

class HistoryTests(unittest.TestCase):
    def report(self, date, codes, source="can_import", ecu="7E8",status="ok"):
        v={"id":"demo","name":"Demo","kind":"car","confidence":"unconfirmed"}
        row={"ecu":ecu,"status":status}
        if codes is not None:row["codes"]=codes
        r=build(v,[{"command":"03","records":[row]}],source)
        r["created_utc"]=date
        return r
    def test_compare_observed(self):
        a=self.report("2026-01-01T00:00:00+00:00",["P0133","P0300"])
        b=self.report("2026-01-02T00:00:00+00:00",["P0300","P0562"])
        r=compare(a,b)["compared_ecus"][0]
        self.assertEqual(r["both"],["P0300"])
        self.assertEqual(r["only_before"],["P0133"])
        self.assertEqual(r["only_after"],["P0562"])
    def test_no_response_not_repair(self):
        a=self.report("2026-01-01T00:00:00+00:00",["P0133"])
        b=self.report("2026-01-02T00:00:00+00:00",None,status="NO DATA")
        r=compare(a,b)
        self.assertEqual(r["compared_ecus"],[])
        self.assertEqual(r["not_comparable"],["7E8"])
    def test_history_private_files(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"demo";p.mkdir()
            save(p/"a.json",self.report("2026-01-01T00:00:00+00:00",[]))
            save(p/"b.json",self.report("2026-01-02T00:00:00+00:00",[]))
            (p/"bad.json").write_text("{}")
            r=list_reports(d,"demo")
            self.assertEqual([x["file"] for x in r["reports"]],["b.json","a.json"])
            self.assertEqual(r["invalid_files"],["bad.json"])
            with self.assertRaises(ValueError):list_reports(d,"../demo")
    def test_compare_incompatible(self):
        a=self.report("2026-01-01T00:00:00+00:00",[])
        b=self.report("2026-01-02T00:00:00+00:00",[],source="kwp_import")
        with self.assertRaises(ValueError):compare(a,b)
    def test_warning_categories(self):
        rows=[{"observed_at":"2026-01-01T00:00:00+00:00","kind":"collector_warning","data":{"error":e}}
              for e in ("TimeoutError: timed out","No route to host","Network is unreachable","Connection refused","private detail")]
        r,_=analyze(rows)
        self.assertEqual(r["collector_warning_categories"],{"timeout":1,"no_route":1,"network_unreachable":1,"connection_refused":1,"other":1})
        self.assertNotIn("private detail",json.dumps(r))
