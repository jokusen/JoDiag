"""Common bounded capture runner; transport creation is explicit and injectable."""
import json
from pathlib import Path
import time
from .live import Session, READS
from .elm_probe import probe

BAUDS = (38400, 115200, 500000)

def open_serial(port, baud):
    if not isinstance(port, str) or not port.strip() or baud not in BAUDS:
        raise ValueError("Explicit port and supported baud required")
    import serial
    import os
    options={"exclusive":True} if os.name=="posix" else {}
    return serial.Serial(port, baud, timeout=.1, write_timeout=1,
                         rtscts=False, dsrdtr=False, **options)

def adapter_check(port, baud, *, factory=open_serial):
    with factory(port, baud) as transport:
        return probe(transport)

def capture(port, baud, path, commands=(), samples=1, *,
            confirmed=False, read_dtc=False, multiframe=False, cancelled=lambda: False, notify=lambda row: None,
            factory=open_serial, delay=time.sleep):
    """No automatic scan or retry. A stopped capture never starts a new request."""
    if confirmed is not True:
        raise ValueError("Explicit stationary-vehicle confirmation required")
    if type(multiframe) is not bool or multiframe and not read_dtc:
        raise ValueError("Multiframe requires explicit stored-code read")
    if type(read_dtc) is not bool:
        raise ValueError("Invalid DTC option")
    if type(samples) is not int or not 1 <= samples <= 20:
        raise ValueError("Samples must be between 1 and 20")
    commands = tuple(dict.fromkeys(commands))
    if not set(commands) <= READS - {"0100"}:
        raise ValueError("Unsupported read request")
    path = Path(path)
    if path.suffix.lower() != ".jsonl":
        raise ValueError("Use a new .jsonl recording file")
    if cancelled():
        return "cancelled"
    with path.open("x", encoding="utf-8") as log:
        def record(row):
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            notify(row)
        if cancelled():
            return "cancelled"
        with factory(port, baud) as transport:
            session = Session(transport,multiframe=multiframe)
            if not session.start(cancelled) or cancelled():
                return "cancelled"
            first = session.read("0100", record)
            if first["status"] != "ok":
                return first["status"]
            if not set(commands) <= session.supported:
                return "unsupported_pid"
            if read_dtc:
                if cancelled(): return "cancelled"
                delay(.5)
                if cancelled(): return "cancelled"
                row=session.read("03",record)
                if row["status"]!="ok": return row["status"]
            for _ in range(samples):
                for command in commands:
                    if cancelled():
                        return "cancelled"
                    delay(.5)
                    if cancelled():
                        return "cancelled"
                    row = session.read(command, record)
                    if row["status"] != "ok":
                        return row["status"]
            return "cancelled" if cancelled() else "ok"
