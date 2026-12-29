import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import drive_logger as d, can_stream


class Adapter:
    def __init__(self, *, reject=None, monitor=b"120 01 02\r321 03\r456 00 01\r>", identity="ELM test"):
        self.sent = []
        self.pending = b""
        self.reject = reject
        self.monitor = monitor
        self.identity = identity
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True

    def reset_input_buffer(self):
        self.pending = b""

    def write(self, data):
        self.sent.append(data)
        if data == b"ATMA\r":
            self.pending = self.monitor
        elif data == b" ":
            self.pending = b"STOPPED\r>"
        else:
            cmd = data.decode().strip()
            answer = "?" if cmd == self.reject else self.identity if cmd in d.IDENTITY else "6" if cmd == "ATDPN" else "OK"
            self.pending = answer.encode() + b"\r>"
        return len(data)

    def read(self, size):
        out, self.pending = self.pending[:size], self.pending[size:]
        return out


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_capture(self, adapter, **kw):
        return d.capture("COM99", 115200, self.root/"run", stationary_confirmed=True,
                         fresh_idle_confirmed=True, factory=lambda *_: adapter, kind="simulation", **kw)

    def test_demo_and_readback(self):
        p = self.root/"demo"
        with patch.object(d, "open_serial", side_effect=AssertionError("hardware")):
            d.demo(p, frames=12)
        result = d.analyze(p)
        self.assertEqual((result["kind"], result["frames"], result["distinct_ids"]), ("simulation", 12, 3))
        self.assertEqual(len(can_stream.load(p/"can-0001.log", kind="simulation")["frames"]), 12)

    def test_segment_rotation(self):
        p = self.root/"demo"
        with patch.object(d, "SEGMENT_FRAMES", 3):
            d.demo(p, frames=7)
            report = d.analyze(p)
            self.assertEqual([x["frames"] for x in report["segments"]], [3,3,1])

    def test_exact_passive_commands(self):
        a = Adapter()
        result = self.run_capture(a)
        self.assertEqual(a.sent, [x.encode()+b"\r" for x in d.IDENTITY+d.SETUP+("ATDPN","ATMA")])
        self.assertTrue(a.closed)
        self.assertEqual(result["status"], "adapter_stopped")
        self.assertTrue(result["stop_confirmed"])
        self.assertEqual(d.analyze(self.root/"run")["frames"], 3)

    def test_rejected_silent_mode_never_monitors(self):
        a = Adapter(reject="ATCSM1")
        self.assertEqual(self.run_capture(a)["status"], "setup_failed")
        self.assertNotIn(b"ATMA\r", a.sent)

    def test_loss_stops_no_retry(self):
        a = Adapter(monitor=b"120 01\rBUFFER FULL\r>")
        r = self.run_capture(a)
        self.assertEqual(r["status"], "adapter_status_or_format")
        self.assertEqual(r["frames"], 1)
        self.assertEqual(a.sent.count(b"ATMA\r"), 1)
        self.assertIn("unparsed_or_adapter_status", (self.root/"run"/"events.jsonl").read_text())

    def test_bounded_stop(self):
        a = Adapter(monitor=b"120 01\r321 02\r")
        r = self.run_capture(a, max_frames=1)
        self.assertEqual(r["status"], "frame_limit")
        self.assertTrue(r["stop_confirmed"])
        self.assertEqual(a.sent[-1], b" ")

    def test_drive_gate_and_identity(self):
        a = Adapter()
        with self.assertRaises(ValueError):
            self.run_capture(a, mode="drive")
        self.assertEqual(a.sent, [])
        q = self.root/"q.json"
        q.write_text(json.dumps({"schema":"jodiag.listen_only.operator.v1","port":"COM99","baud":115200,
                    "identity":dict.fromkeys(d.IDENTITY,"different"),"protocol":"6",
                    "independent_no_tx_observed":True,"evidence":"Synthetic independent test fixture only"}))
        self.assertEqual(self.run_capture(a, mode="drive", qualification=q)["status"], "setup_failed")
        self.assertNotIn(b"ATMA\r", a.sent)

    def test_confirmations_and_bound(self):
        with self.assertRaises(ValueError):
            d.capture("COM99",115200,self.root/"run",factory=lambda *_: self.fail())
        with self.assertRaises(ValueError):
            self.run_capture(Adapter(),seconds=31)

    def test_no_overwrite_and_invalid_frame(self):
        p=self.root/"demo"
        d.demo(p,frames=1)
        with self.assertRaises(FileExistsError):
            d.demo(p,frames=1)
        self.assertIsNone(d.frame(b"FFF 00"))
        self.assertIsNone(d.frame(b"123 00 0"))
        self.assertEqual(d.frame(b"123 00 01"), ("123","0001"))
        with (p/"can-0001.log").open("ab") as f:
            f.write(b"bad")
        with self.assertRaises(ValueError):
            d.analyze(p)

    def test_pre_cancel(self):
        a = Adapter()
        self.assertEqual(self.run_capture(a,cancelled=lambda:True)["status"], "cancelled_before_start")
        self.assertFalse(a.sent)
        self.assertFalse((self.root/"run").exists())
