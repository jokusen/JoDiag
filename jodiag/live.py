"""Experimental ELM classic CAN Mode 01 and one-shot Mode 03 reads; no ECU write services."""
import argparse
import json
import re
import time
from pathlib import Path

from .elm_probe import _exchange
from .can_replay import decode
from .obd_replay import PIDS, STATE_PIDS

# Fixed 11-bit ISO 15765-4, 500 kbit/s; no automatic protocol scan.
# Adapter settings are session setup, not vehicle coding. Memory disabled.
SETUP = ("ATD", "ATE0", "ATL0", "ATS1", "ATH1", "ATD0", "ATM0",
         "ATTP6", "ATCAF1", "ATCFC0", "ATSH7DF", "ATR1")
READS = frozenset(f"01{p:02X}" for p in (0, 1, *PIDS, *STATE_PIDS) if p <= 0x20)
ONE_SHOT = frozenset({"03"})
ALLOWED = READS | ONE_SHOT
STATUS = {"NO DATA", "UNABLE TO CONNECT", "STOPPED", "BUS ERROR", "CAN ERROR",
          "ERROR", "?", "BUFFER FULL", "BUS INIT: ERROR"}

def parse_reply(command, reply, *, multiframe=False):
    if command not in ALLOWED:
        raise ValueError("Request not permitted")
    lines = [line.strip().upper() for line in reply.splitlines() if line.strip()]
    if lines and lines[0] == "SEARCHING...":
        lines.pop(0)
    frames = []
    for line in lines:
        if line in STATUS:
            if frames or len(lines) != 1:
                raise ValueError("Mixed adapter status and response")
            return {"status": line, "frames": [], "records": []}
        if not re.fullmatch(r"7E[89A-F] (?:[0-9A-F]{2} ){0,7}[0-9A-F]{2}", line):
            raise ValueError("Unexpected CAN response format or identifier")
        ident, data = line.split(" ", 1)
        kind = int(data[:2], 16) >> 4
        if kind != 0 and not (multiframe and command == "03" and kind in (1, 2)):
            raise ValueError("Only single-frame live responses are supported unless Mode 03 multiframe is enabled")
        frames.append({"id": ident, "data": data})
    if not frames:
        raise ValueError("Empty CAN response")
    records = decode(command, frames)
    if len({r["ecu"] for r in records}) != len(records):
        raise ValueError("Repeated completed ECU response")
    status = "ok" if any(r["status"] == "ok" for r in records) else "negative_response"
    return {"status": status, "frames": frames, "records": records}

class Session:
    def __init__(self, transport, *, multiframe=False):
        if type(multiframe) is not bool:raise ValueError("Invalid multiframe option")
        self.multiframe = multiframe
        self.transport = transport
        self.ready = False
        self.supported = set()
        self.started = False
        self.discovered = False
        self.dtc_requested = False
        self.origin = time.monotonic()

    def start(self, cancelled=lambda: False):
        if self.started:
            raise RuntimeError("Use a new session")
        self.started = True
        for command in SETUP:
            if cancelled():
                return False
            if _exchange(self.transport, command) != "OK":
                raise OSError("Adapter rejected " + command)
        self.ready = True
        return True

    def read(self, command, record=lambda row: None):
        if not self.ready:
            raise RuntimeError("Session not ready")
        if command not in ALLOWED or (command in READS and command != "0100" and command not in self.supported):
            raise ValueError("Request not allowed or PID not advertised")
        if command == "03":
            if not self.discovered or self.dtc_requested:
                raise ValueError("DTC read requires discovery and is limited to once")
            self.dtc_requested = True
        row = {"command": command, "multiframe": self.multiframe and command == "03", "time_unix_s": time.time(),
               "elapsed_s": time.monotonic() - self.origin}
        try:
            # Enable adapter-managed ISO-TP flow control only for the explicit DTC read.
            if row["multiframe"] and _exchange(self.transport,"ATCFC1") != "OK":
                raise OSError("Adapter rejected flow control")
            row["raw"] = _exchange(self.transport, command)
            if row["multiframe"] and _exchange(self.transport,"ATCFC0") != "OK":
                raise OSError("Adapter rejected flow-control reset")
            row.update(parse_reply(command, row["raw"],multiframe=row["multiframe"]))
            if command == "0100":
                self.discovered = row["status"] == "ok"
                self.supported = {"01" + pid for r in row["records"]
                                  for pid in r.get("supported", [])} & READS
            if row["status"] != "ok":
                self.ready = False
        except Exception as exc:
            self.ready = False
            row.update(status="error", error=str(exc))
            record(row)
            raise
        try:
            record(row)
        except Exception:
            self.ready = False
            raise
        return row

def list_ports():
    from serial.tools import list_ports as serial_ports
    return [{"port": p.device, "description": p.description}
            for p in sorted(serial_ports.comports())]

def replay_recording(path):
    p = Path(path)
    if p.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Recording too large")
    result = []
    with p.open(encoding="utf-8") as stream:
        for i, line in enumerate(stream):
            if i >= 10000:
                raise ValueError("Too many transactions")
            row = json.loads(line)
            if i==0 and row.get("schema")=="jodiag.unified_live.v1":
                from .unified_live import replay
                return replay(p)
            if i==0 and row.get("protocol") in ("kwp_fast","kwp_slow"):
                from .kwp_live import replay
                return replay(p)
            if "protocol" in row:raise ValueError("Mixed or unknown recording protocol")
            command = row["command"]
            if command not in ALLOWED:
                raise ValueError("Unsupported recording command")
            if row["status"] in {"ok", "negative_response"}:
                mf = row.get("multiframe",False)
                if type(mf) is not bool:raise ValueError("Invalid recording flow-control mode")
                parsed = parse_reply(command, row["raw"],multiframe=mf)
                if parsed["status"] != row["status"]:
                    raise ValueError("Recording status mismatch")
                result.append({"command": command, "records": parsed["records"]})
            else:
                result.append({"command": command, "records": [{"status": row["status"]}]})
            for key in ("elapsed_s", "time_unix_s", "raw", "error", "multiframe"):
                if key in row:
                    result[-1][key] = row[key]
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("ports", help="List serial ports without opening them")
    run = sub.add_parser("read")
    run.add_argument("--port", required=True)
    run.add_argument("--baud", type=int, choices=(38400, 115200, 500000), default=115200)
    run.add_argument("--pid", choices=sorted(READS - {"0100"}), action="append", default=[])
    run.add_argument("--dtc", action="store_true", help="One stored-code request")
    run.add_argument("--multiframe-dtc",action="store_true",help="Experimental adapter-managed flow control; requires --dtc")
    run.add_argument("--samples", type=int, choices=range(1, 21), default=1)
    run.add_argument("--log", type=Path, required=True, help="New local JSONL file")
    run.add_argument("--confirm-stationary-read", action="store_true")
    a = p.parse_args()
    if a.action == "ports":
        print(json.dumps(list_ports(), indent=2))
        return
    if not a.confirm_stationary_read:
        p.error("Explicit stationary-vehicle confirmation required")
    if a.log.suffix.lower() != ".jsonl":
        p.error("Use a .jsonl recording file")
    from .live_run import capture
    result = capture(a.port, a.baud, a.log, a.pid, a.samples,
                     confirmed=True, read_dtc=a.dtc, multiframe=a.multiframe_dtc, notify=lambda row: print(json.dumps(row, ensure_ascii=False)))
    if result != "ok":
        print("Capture ended: " + result)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
