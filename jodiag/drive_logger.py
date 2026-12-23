"""Bounded passive classic-CAN monitor. No OBD requests, scans or ECU writes.

Adapter AT acknowledgements are NOT proof of physical listen-only operation.
Bench mode requires a fresh idle adapter and stationary setup; drive mode
requires a separately documented, independently measured silent adapter.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import time
from datetime import datetime, timezone

from . import can_stream, elm_probe
from .live_run import open_serial, BAUDS

# Fixed protocol, no autodetection, no flow control or arbitrary requests.
SETUP = ("ATCSM1", "ATPC", "ATE0", "ATL0", "ATS1", "ATH1", "ATD0",
         "ATM0", "ATTP6", "ATCAF0", "ATCFC0", "ATCSM1", "ATCM000", "ATCF000")
IDENTITY = ("ATI", "STDI", "VTVERS")
SEGMENT_FRAMES = 50000  # compatible with existing can_stream.load limits
MAX_FRAMES = 2000000
MAX_SECONDS = 3600
MAX_LINE = 256
RESERVE = 128 * 1024**2
FRAME = re.compile(rb"([0-9A-Fa-f]{3})((?: [0-9A-Fa-f]{2}){0,8})")
SCHEMA = "jodiag.passive_drive.v1"
DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "private" / "drive-recordings"


def frame(line):
    m = FRAME.fullmatch(line.strip())
    if not m:
        return None
    ident = m[1].decode("ascii").upper()
    if not can_stream.valid_id(ident):
        return None
    return ident, bytes.fromhex(m[2].decode("ascii")).hex().upper()


def read_qualification(path, port, baud):
    p = Path(path)
    if p.stat().st_size > 8192:
        raise ValueError("Qualification file too large")
    v = json.loads(p.read_text(encoding="utf-8"))
    required = {"schema", "port", "baud", "identity", "protocol",
                "independent_no_tx_observed", "evidence"}
    if (type(v) is not dict or set(v) != required
            or v["schema"] != "jodiag.listen_only.operator.v1"
            or v["port"] != port or type(v["baud"]) is not int or v["baud"] != baud
            or v["protocol"] != "6" or v["independent_no_tx_observed"] is not True
            or type(v["identity"]) is not dict or set(v["identity"]) != set(IDENTITY)
            or any(type(x) is not str or not 1 <= len(x) <= 256 for x in v["identity"].values())
            or type(v["evidence"]) is not str or not 20 <= len(v["evidence"].strip()) <= 1024):
        raise ValueError("Exact adapter and independent silent-mode evidence required")
    # Local operator attestation, not cryptographic or electrical verification.
    return v


def _json_file(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


class Recording:
    def __init__(self, path, kind, mode, *, clock=time.monotonic, wall=time.time):
        self.path = Path(path)
        self.clock = clock
        self.origin = clock()
        self.epoch = wall()
        self.count = 0
        self.ids = Counter()
        self.segment = None
        self.segments = 0
        self.last_sync = self.origin
        self.events = self.path / "events.jsonl"
        self.path.mkdir(mode=0o700, parents=False, exist_ok=False)
        _json_file(self.path / "session.json", {
            "schema": SCHEMA, "kind": kind, "mode": mode,
            "created_utc": datetime.fromtimestamp(self.epoch, timezone.utc).isoformat(),
            "clock": "host receipt time anchored to UTC; not hardware timestamps",
            "protocol": "classic CAN 11-bit 500 kbit/s",
            "complete_bus_capture_guaranteed": False, "vehicle_requests_sent": 0})
        self.log = self.events.open("x", encoding="utf-8")
        self.closed = False

    def event(self, event, **values):
        self.log.write(json.dumps({"event": event, "elapsed_s": round(self.clock()-self.origin, 6),
                                   **values}, ensure_ascii=False, allow_nan=False)+"\n")
        self.log.flush()

    def add(self, ident, data):
        if self.count % SEGMENT_FRAMES == 0:
            if self.segment is not None:
                self.segment.flush()
                os.fsync(self.segment.fileno())
                self.segment.close()
                self.segment = None
            self.segments += 1
            self.segment = (self.path / f"can-{self.segments:04d}.log").open("x", encoding="ascii", newline="\n")
        stamp = self.epoch + self.clock()-self.origin
        self.segment.write(f"({stamp:.6f}) can0 {ident}#{data}\n")
        self.count += 1
        self.ids[ident] += 1
        if self.clock()-self.last_sync >= 1:
            self.sync()
            self.last_sync = self.clock()
            if shutil.disk_usage(self.path).free < RESERVE:
                raise OSError("Disk reserve reached")

    def sync(self):
        for f in (self.log, self.segment):
            if f is not None and not f.closed:
                f.flush()
                os.fsync(f.fileno())

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.sync()
        finally:
            try:
                if self.segment is not None:
                    self.segment.close()
            finally:
                self.log.close()


def _stop(transport, clock, recording):
    # A single space stops ATMA on ELM-compatible devices. Never send CR,
    # repeat a command, or issue additional setup/diagnostic requests.
    if transport.write(b" ") != 1:
        return False
    deadline = clock()+3
    for _ in range(100):
        if clock() >= deadline:
            break
        chunk = transport.read(4096)
        if chunk:
            recording.event("stop_reply", raw_hex=chunk.hex())
        if b">" in chunk:
            return True
    return False


def _monitor(transport, recording, seconds, max_frames, cancelled, notify, clock):
    pending = bytearray()
    sent = False
    prompt = False
    reason = "interrupted"
    last_notify = clock()
    started = clock()
    confirmed = False
    try:
        # Mark start attempted before I/O, so a partial write also stops safely.
        sent = True
        if transport.write(b"ATMA\r") != 5:
            raise OSError("Incomplete monitor command")
        while True:
            if cancelled():
                reason = "user_stop"
                break
            if clock()-started >= seconds:
                reason = "duration_limit"
                break
            if recording.count >= max_frames:
                reason = "frame_limit"
                break
            if clock()-last_notify >= 1:
                if shutil.disk_usage(recording.path).free < RESERVE:
                    raise OSError("Disk reserve reached")
                notify(recording.count, len(recording.ids))
                last_notify = clock()
            chunk = transport.read(4096)
            if not chunk:
                continue
            ended = False
            for offset, b in enumerate(chunk):
                if b == 62:  # prompt means monitoring has already stopped
                    prompt = True
                    reason = "adapter_stopped"
                    ended = True
                    break
                if b in (10, 13):
                    line = bytes(pending).strip()
                    pending.clear()
                    if not line or line == b"ATMA":
                        continue
                    parsed = frame(line)
                    if parsed is None:
                        recording.event("unparsed_or_adapter_status", raw_hex=line.hex(),
                                        note="No automatic retry; possible lost frames")
                        reason = "adapter_status_or_format"
                        ended = True
                        break
                    recording.add(*parsed)
                    if recording.count >= max_frames:
                        reason = "frame_limit"
                        ended = True
                        break
                else:
                    pending.append(b)
                    if len(pending) > MAX_LINE:
                        recording.event("oversized_line", raw_hex=bytes(pending).hex())
                        pending.clear()
                        reason = "adapter_status_or_format"
                        ended = True
                        break
            if ended:
                # A prompt may be in the rest of the same received chunk.
                prompt = prompt or b">" in chunk
                tail = chunk[offset+1:]
                if tail.strip(b"\r\n >"):
                    recording.event("unprocessed_chunk_tail", raw_hex=tail.hex(),
                                    note="Already received bytes not decoded after stopping")
                break
    except KeyboardInterrupt:
        reason = "user_stop"
    except (OSError, ValueError, TimeoutError) as exc:
        reason = "capture_error"
        recording.event("error", category=type(exc).__name__)
    finally:
        try:
            confirmed = prompt or (sent and _stop(transport, clock, recording))
        except (OSError, ValueError, TimeoutError):
            confirmed = False
        if pending:
            recording.event("partial_line", raw_hex=bytes(pending).hex())
        recording.event("monitor_end", reason=reason, stop_confirmed=confirmed)
    return reason, confirmed


def capture(port, baud, path, *, seconds=30, max_frames=MAX_FRAMES, mode="bench",
            stationary_confirmed=False, fresh_idle_confirmed=False, qualification=None,
            cancelled=lambda: False, notify=lambda n, k: None,
            factory=open_serial, clock=time.monotonic, kind="recorded"):
    if (not isinstance(port, str) or not port.strip() or baud not in BAUDS
            or type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS
            or type(max_frames) is not int or not 1 <= max_frames <= MAX_FRAMES):
        raise ValueError("Explicit supported port, baud and bounded duration required")
    if kind not in ("recorded", "simulation") or kind=="simulation" and factory is open_serial:
        raise ValueError("Invalid provenance")
    if factory is not open_serial and kind!="simulation":
        raise ValueError("Injected transport must be explicitly simulation")
    if stationary_confirmed is not True or fresh_idle_confirmed is not True:
        raise ValueError("Confirm stationary start and fresh idle adapter")
    if mode == "bench":
        if seconds > 30 or qualification is not None:
            raise ValueError("Stationary monitor test limited to 30 seconds")
        q = None
    elif mode == "drive":
        if qualification is None:
            raise ValueError("Independent listen-only qualification required for drive mode")
        q = read_qualification(qualification, port, baud)
    else:
        raise ValueError("Invalid mode")
    if cancelled():
        return {"status": "cancelled_before_start", "frames": 0}
    p = Path(path)
    if not p.parent.is_dir() or shutil.disk_usage(p.parent).free < 2*RESERVE:
        raise OSError("Recording folder or free storage unavailable")
    r = Recording(p, kind, mode, clock=clock)
    reason, stop_confirmed = "setup_failed", False
    try:
        with factory(port, baud) as transport:
            ident = {}
            for c in IDENTITY:
                if cancelled():
                    reason = "cancelled_before_monitor"
                    break
                ident[c] = elm_probe.query(transport, c)
            else:
                r.event("adapter", identity=ident, port=port, baud=baud,
                        independent_qualification_asserted=q is not None)
                if q is not None and q["identity"] != ident:
                    raise ValueError("Adapter identity differs from qualification")
                for c in SETUP:
                    if cancelled():
                        reason = "cancelled_before_monitor"
                        break
                    answer = elm_probe._exchange(transport, c)
                    r.event("setup", command=c, reply=answer)
                    if answer != "OK":
                        raise OSError("Adapter rejected fixed silent-monitor setup")
                else:
                    if not cancelled():
                        actual = elm_probe._exchange(transport, "ATDPN")
                        r.event("protocol", actual=actual)
                        if actual != "6":
                            raise ValueError("Fixed CAN protocol not confirmed")
                        if not cancelled():
                            reason, stop_confirmed = _monitor(
                                transport, r, seconds, max_frames, cancelled, notify, clock)
                        else:
                            reason = "cancelled_before_monitor"
                    else:
                        reason = "cancelled_before_monitor"
    except KeyboardInterrupt:
        reason = "user_stop"
    except (OSError, ValueError, TimeoutError, ImportError) as exc:
        r.event("error", category=type(exc).__name__, detail=str(exc)[:256])
    finally:
        r.close()
    result = {"status": reason, "frames": r.count, "distinct_ids": len(r.ids),
              "segments": r.segments, "stop_confirmed": stop_confirmed,
              "vehicle_requests_sent": 0, "capture_complete_guaranteed": False}
    _json_file(p / "result.json", result)
    return result


def demo(path, *, frames=1000):
    if type(frames) is not int or not 1 <= frames <= 100000:
        raise ValueError("Invalid demo frame count")
    r = Recording(path, "simulation", "demo")
    try:
        for i in range(frames):
            r.add(("120", "321", "456")[i % 3], (i % 65536).to_bytes(2, "big").hex().upper())
        r.event("synthetic_end", note="Artificial frames, no vehicle data or adapter access")
    finally:
        r.close()
    result = {"status": "demo_complete", "frames": r.count, "distinct_ids": len(r.ids),
              "segments": r.segments, "stop_confirmed": None,
              "vehicle_requests_sent": 0, "capture_complete_guaranteed": False}
    _json_file(Path(path)/"result.json", result)
    return result


def analyze(path):
    """Streaming readback, not ECU identification or inferred decoded values."""
    p = Path(path)
    scope = json.loads((p/"session.json").read_text(encoding="utf-8"))
    if scope.get("schema") != SCHEMA or scope.get("kind") not in ("recorded", "simulation"):
        raise ValueError("Unrecognized session")
    counts = Counter()
    segments = []
    first = last = None
    for i, f in enumerate(sorted(p.glob("can-*.log")), 1):
        if f.name != f"can-{i:04d}.log" or f.is_symlink() or f.stat().st_size > can_stream.MAX_BYTES:
            raise ValueError("Unexpected segment")
        h = hashlib.sha256()
        n = 0
        with f.open("rb") as stream:
            for raw in stream:
                if not raw.endswith(b"\n"):
                    raise ValueError("Partial segment line; preserve original")
                h.update(raw)
                match = can_stream.LINE.fullmatch(raw.decode("ascii").strip())
                if not match or not can_stream.valid_id(match[3]) or len(match[4]) % 2:
                    raise ValueError("Invalid CAN frame")
                t = float(match[1])
                if not math.isfinite(t) or last is not None and t < last:
                    raise ValueError("Nonmonotonic host timestamp")
                first = t if first is None else first
                last = t
                counts[match[3]] += 1
                n += 1
                if n > SEGMENT_FRAMES or len(segments) >= MAX_FRAMES//SEGMENT_FRAMES:
                    raise ValueError("Segment limit")
        segments.append({"file": f.name, "frames": n, "sha256": h.hexdigest()})
    result = None
    if (p/"result.json").is_file():
        result = json.loads((p/"result.json").read_text(encoding="utf-8"))
        if (result.get("frames") != sum(counts.values()) or result.get("segments") != len(segments)
                or result.get("distinct_ids") != len(counts)):
            raise ValueError("Recording result differs from saved frames")
    return {"schema": SCHEMA, "kind": scope["kind"], "mode": scope["mode"],
            "frames": sum(counts.values()), "distinct_ids": len(counts),
            "duration_s": round(last-first, 3) if first is not None else None,
            "ids": [{"id": k, "frames": v} for k, v in counts.most_common()],
            "segments": segments, "result": result,
            "note": "Observed frame IDs, not identified ECUs. Host receipt timestamps. Missing frames possible."}


def new_path(root=DEFAULT_ROOT):
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / ("fahrt-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%fZ"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--out", type=Path)
    a = sub.add_parser("analyze")
    a.add_argument("path", type=Path)
    r = sub.add_parser("record")
    r.add_argument("--port", required=True)
    r.add_argument("--baud", type=int, choices=BAUDS, default=115200)
    r.add_argument("--seconds", type=int, default=30)
    r.add_argument("--out", type=Path)
    r.add_argument("--stationary-start", action="store_true")
    r.add_argument("--fresh-idle-adapter", action="store_true")
    r.add_argument("--qualification", type=Path)
    args = parser.parse_args()
    if args.action == "analyze":
        result = analyze(args.path)
    else:
        path = args.out or new_path()
        if args.action == "demo":
            demo(path)
        else:
            capture(args.port, args.baud, path, seconds=args.seconds,
                    mode="drive" if args.qualification else "bench",
                    stationary_confirmed=args.stationary_start,
                    fresh_idle_confirmed=args.fresh_idle_adapter, qualification=args.qualification)
        result = analyze(path)
        result["path"] = str(path)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
