"""OS-only USB candidate selection. Never open a serial port here."""
KNOWN_USB=(0x0403,0x6015)  # observed FS r2, not unique to Vgate


def inventory(devices=None):
    if devices is None:
        from serial.tools import list_ports
        devices=list_ports.comports()
    rows=[]
    for p in devices:
        vid,pid=getattr(p,"vid",None),getattr(p,"pid",None)
        rows.append({"port":p.device,"description":getattr(p,"description",None) or "",
                     "vid":vid,"pid":pid,"serial_number":getattr(p,"serial_number",None),
                     "preferred":(vid,pid)==KNOWN_USB})
    return sorted(rows,key=lambda r:r["port"])


def select(rows,serial_number=None):
    if serial_number is not None and (not isinstance(serial_number,str) or not serial_number.strip()):
        raise ValueError("Explicit nonempty USB serial number")
    candidates=[r for r in rows if (r.get("vid"),r.get("pid"))==KNOWN_USB
                and (serial_number is None or r.get("serial_number")==serial_number)]
    ports={r["port"] for r in candidates}
    selected=candidates[0] if len(candidates)==1 and len(ports)==1 else None
    return {"status":"candidate" if selected else "ambiguous" if candidates else "not_found",
            "port":selected["port"] if selected else None,
            "adapter_identity_verified":False,"vehicle_requests_sent":0}
