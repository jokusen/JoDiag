import tempfile
import unittest
from pathlib import Path
from jodiag.live_run import capture, adapter_check
from jodiag.live import SETUP, replay_recording, parse_reply, Session
from jodiag.telemetry import obd_series
from test_elm_probe import Fake

class Transport(Fake):
    closed = False
    def __enter__(self): return self
    def __exit__(self, *exc): self.closed = True

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"recording.jsonl"
        self.t = Transport({**{c:b"OK\r>" for c in SETUP},
            "0100":b"7E8 06 41 00 08 18 00 00\r>", "010C":b"7E8 04 41 0C 0C 80\r>"})
        self.opens = 0

    def factory(self, port, baud):
        self.opens += 1
        return self.t

    def run_capture(self, commands=("010C",), **kwargs):
        return capture("TEST",115200,self.path,commands,**{
            "confirmed":True,"factory":self.factory,"delay":lambda s:None,**kwargs})

    def test_capture_time_axis(self):
        self.assertEqual(self.run_capture(samples=3),"ok")
        rows=replay_recording(self.path)
        self.assertEqual(len(rows),4)
        series=obd_series(rows)[0]
        self.assertEqual(series.axis,"Zeit seit Sitzungsbeginn [s]")
        self.assertEqual([v for t,v in series.points],[800]*3)
        self.assertTrue(self.t.closed)

    def test_cancel_before_open(self):
        self.assertEqual(self.run_capture(cancelled=lambda:True),"cancelled")
        self.assertEqual(self.opens,0)
        self.assertFalse(self.path.exists())

    def test_cancel_during_setup(self):
        self.assertEqual(self.run_capture(cancelled=lambda:len(self.t.writes)>=2),"cancelled")
        self.assertEqual(len(self.t.writes),2)
        self.assertTrue(self.t.closed)

    def test_cancel_after_discovery(self):
        self.assertEqual(self.run_capture(cancelled=lambda:b"0100\r" in self.t.writes),"cancelled")
        self.assertNotIn(b"010C\r",self.t.writes)
        self.assertEqual(len(replay_recording(self.path)),1)

    def test_cancel_during_delay(self):
        stopped=[]
        self.assertEqual(self.run_capture(cancelled=lambda:bool(stopped),delay=lambda s:stopped.append(True)),"cancelled")
        self.assertNotIn(b"010C\r",self.t.writes)

    def test_invalid_before_open(self):
        for opts in ({"confirmed":False},{"samples":21},{"samples":True}):
            with self.assertRaises(ValueError): self.run_capture(**opts)
        with self.assertRaises(ValueError): self.run_capture(commands=("04",))
        self.assertEqual(self.opens,0)
        self.assertFalse(self.path.exists())

    def test_no_overwrite(self):
        self.path.write_text("existing")
        with self.assertRaises(FileExistsError): self.run_capture()
        self.assertEqual(self.path.read_text(),"existing")
        self.assertEqual(self.opens,0)

    def test_unsupported_pid(self):
        self.assertEqual(self.run_capture(commands=("0111",)),"unsupported_pid")
        self.assertNotIn(b"0111\r",self.t.writes)

    def test_searching_no_data(self):
        self.assertEqual(parse_reply("0100","SEARCHING...\nNO DATA")["status"],"NO DATA")

    def test_record_failure_stops_session(self):
        s=Session(self.t);s.start()
        def fail(row): raise OSError("disk full")
        with self.assertRaises(OSError): s.read("0100",fail)
        with self.assertRaises(RuntimeError): s.read("010C")

    def test_reject_invalid_timing(self):
        for times in ((2,1),(1,None),(1,float("nan"))):
            with self.assertRaises(ValueError):
                obd_series([{"records":[],"elapsed_s":t} for t in times])
    def test_dtc_opt_in_once(self):
        self.t.responses["03"]=b"7E8 04 43 01 01 33\r>"
        self.assertEqual(self.run_capture(samples=3,read_dtc=True),"ok")
        self.assertEqual(self.t.writes.count(b"03\r"),1)
        self.assertEqual(replay_recording(self.path)[1]["records"][0]["codes"],["P0133"])
    def test_multiframe_dtc_preserves_error(self):
        self.t.responses["03"]=b"7E8 10 08 43 03 01 33 02 00\r>"
        with self.assertRaises(ValueError):self.run_capture(read_dtc=True)
        self.assertNotIn(b"010C\r",self.t.writes)
        self.assertEqual(replay_recording(self.path)[-1]["records"][0]["status"],"error")

    def test_multiframe_dtc_opt_in(self):
        self.t.responses["ATCFC1"]=b"OK\r>"
        self.t.responses["03"]=b"7E8 10 08 43 03 01 33 03 00\r7E9 02 43 00\r7E8 21 05 62\r>"
        self.assertEqual(self.run_capture(read_dtc=True,multiframe=True),"ok")
        rows=replay_recording(self.path)
        self.assertTrue(rows[1]["multiframe"])
        self.assertEqual({r["ecu"]:r["codes"] for r in rows[1]["records"]},
                         {"7E8":["P0133","P0300","P0562"],"7E9":[]})
        self.assertEqual(self.t.writes[-4:],[b"ATCFC1\r",b"03\r",b"ATCFC0\r",b"010C\r"])

    def test_multiframe_incomplete_stops(self):
        self.t.responses["ATCFC1"]=b"OK\r>"
        self.t.responses["03"]=b"7E8 10 08 43 03 01 33 03 00\r>"
        with self.assertRaises(ValueError):self.run_capture(read_dtc=True,multiframe=True)
        self.assertNotIn(b"010C\r",self.t.writes)
        self.assertEqual(replay_recording(self.path)[-1]["records"][0]["status"],"error")
        self.assertTrue(self.t.closed)

    def test_multiframe_requires_dtc(self):
        with self.assertRaises(ValueError):self.run_capture(multiframe=True)
        self.assertEqual(self.t.writes,[])
        self.assertFalse(self.path.exists())

    def test_multiframe_rejected_adapter_stops(self):
        self.t.responses["ATCFC1"]=b"?\r>"
        with self.assertRaises(OSError):self.run_capture(read_dtc=True,multiframe=True)
        self.assertNotIn(b"03\r",self.t.writes)
        self.assertNotIn(b"010C\r",self.t.writes)

    def test_multiframe_reset_failure_stops(self):
        self.t.responses["ATCFC1"]=b"OK\r>"
        self.t.responses["03"]=b"7E8 02 43 00\r>"
        original=self.t.write
        def write(data):
            if data==b"ATCFC0\r" and b"03\r" in self.t.writes:
                self.t.responses["ATCFC0"]=b"?\r>"
            return original(data)
        self.t.write=write
        with self.assertRaises(OSError):self.run_capture(read_dtc=True,multiframe=True)
        self.assertNotIn(b"010C\r",self.t.writes)
        row=replay_recording(self.path)[-1]
        self.assertEqual(row["records"][0]["status"],"error")
        self.assertIn("43 00",row["raw"])
