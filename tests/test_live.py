import json
from unittest.mock import patch
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from jodiag.live import Session, SETUP, parse_reply, replay_recording, main
from test_elm_probe import Fake

class LiveTests(unittest.TestCase):
    def fixture(self):
        f = Fake({**{c: b"OK\r>" for c in SETUP},
                  "0100": b"7E8 06 41 00 08 18 00 00\r>",
                  "010C": b"7E8 04 41 0C 0C 80\r>"})
        return f, Session(f)

    def test_setup_read(self):
        f, s = self.fixture()
        s.start()
        s.read("0100")
        self.assertIn("010C", s.supported)
        self.assertEqual(s.read("010C")["records"][0]["value"], 800)
        self.assertEqual(f.writes, [(c+"\r").encode() for c in (*SETUP,"0100","010C")])

    def test_no_write_or_unadvertised(self):
        f, s = self.fixture()
        s.start()
        s.read("0100")
        before = list(f.writes)
        for c in ("04","2EF19001","ATSH123","010C\r04","0142","0111",""):
            with self.assertRaises(ValueError):
                s.read(c)
        self.assertEqual(f.writes, before)

    def test_requires_setup_and_discovery(self):
        f, s = self.fixture()
        with self.assertRaises(RuntimeError): s.read("0100")
        s.start()
        with self.assertRaises(ValueError): s.read("010C")

    def test_bad_setup_stops(self):
        f, s = self.fixture()
        f.responses["ATTP6"] = b"?\r>"
        with self.assertRaises(OSError): s.start()
        with self.assertRaises(RuntimeError): s.read("0100")
        self.assertNotIn(b"0100\r", f.writes)

    def test_multiple_ecus(self):
        r = parse_reply("010C", "7E8 04 41 0C 0C 80\n7E9 04 41 0C 0F A0")
        self.assertEqual([x["value"] for x in r["records"]], [800, 1000])

    def test_reject_bad_frames(self):
        for raw in ("123 04 41 0C 00 00", "7E8 10 08 41 0C 00 00 00 00",
                    "7E8 04 41 0D 00 00", "7E8 04 41 0C 00 00\nNO DATA",
                    "7E8 04 41 0C 00 00\n7E8 04 41 0C 00 00", ""):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_reply("010C", raw)

    def test_no_data_stops(self):
        f,s = self.fixture()
        s.start(); s.read("0100")
        f.responses["010C"] = b"NO DATA\r>"
        self.assertEqual(s.read("010C")["status"], "NO DATA")
        with self.assertRaises(RuntimeError): s.read("010C")

    def test_error_recorded_and_stops(self):
        f,s = self.fixture()
        s.start(); s.read("0100")
        f.responses["010C"] = b"bad\r>"
        rows=[]
        with self.assertRaises(ValueError): s.read("010C", rows.append)
        self.assertEqual(rows[0]["raw"], "bad")
        self.assertEqual(rows[0]["status"], "error")
        with self.assertRaises(RuntimeError): s.read("010C")

    def test_replay(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"test.jsonl"
            p.write_text(json.dumps({"command":"010C","status":"ok","raw":"7E8 04 41 0C 0C 80"})+"\n", encoding="utf-8")
            self.assertEqual(replay_recording(p)[0]["records"][0]["value"],800)

    def test_negative_response_stops(self):
        f,s = self.fixture()
        s.start(); s.read("0100")
        f.responses["010C"] = b"7E8 03 7F 01 11\r>"
        self.assertEqual(s.read("010C")["status"], "negative_response")
        with self.assertRaises(RuntimeError): s.read("010C")

    def test_cli_requires_confirmation(self):
        with patch("sys.argv", ["live", "read", "--port", "FAKE", "--log", "test.jsonl"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                main()
            self.assertEqual(exc.exception.code, 2)

    def test_recording_refuses_write_service(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"test.jsonl"
            p.write_text(json.dumps({"command":"04","status":"ok","raw":"7E8 01 44"})+"\n", encoding="utf-8")
            with self.assertRaises(ValueError): replay_recording(p)
