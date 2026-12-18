"""Offline SAE J1979 decoding for ELM ISO14230 short KWP frames.
No serial access, vehicle session, or command transmission.
"""
import re
from pathlib import Path
import json
MAX_LOG=16*1024*1024
PIDS={
    0x05:("Kühlmitteltemperatur","°C",1,lambda b:b[0]-40),
    0x0B:("Saugrohrdruck absolut","kPa",1,lambda b:b[0]),
    0x0C:("Motordrehzahl","U/min",2,lambda b:int.from_bytes(b,"big")/4),
    0x0D:("Geschwindigkeit","km/h",1,lambda b:b[0]),
    0x0F:("Ansauglufttemperatur","°C",1,lambda b:b[0]-40),
    0x11:("Drosselklappenstellung","%",1,lambda b:b[0]*100/255),
    0x42:("Steuergerätespannung","V",2,lambda b:int.from_bytes(b,"big")/1000),
}
def dtc(a,b):
    return "PCBU"[a>>6]+str((a>>4)&3)+f"{a&15:X}{b:02X}"

def decode(command,response):
    cmd=command.replace(" ","").upper()
    if not (cmd=="03" or (re.fullmatch(r"01[0-9A-F]{2}",cmd) and int(cmd[2:],16) in {*PIDS,0,1})):
        raise ValueError("Nicht unterstützte Offline-Abfrage")
    if len(response)>65536:raise ValueError("Antwort zu groß")
    requested=int(cmd[:2],16)
    records=[]
    for line in response.replace(">","\n").splitlines():
        s=line.strip().upper()
        if not s or s.replace(" ","")==cmd or s=="SEARCHING...":continue
        if s in {"NO DATA","UNABLE TO CONNECT","STOPPED","BUS ERROR","ERROR","?"}:
            records.append({"status":s});continue
        if not re.fullmatch(r"[0-9A-F]{2}(?:[ ]+[0-9A-F]{2})+",s):
            raise ValueError("Ungültiges KWP-Frame")
        raw=bytes.fromhex(s)
        if len(raw)<5 or raw[0]&0xC0!=0x80 or raw[1]!=0xF1 or raw[0]&0x3F!=len(raw)-4:
            raise ValueError("Nicht unterstützter KWP-Header oder falsche Länge")
        if sum(raw[:-1])&255!=raw[-1]:raise ValueError("KWP-Prüfsumme falsch")
        d=raw[3:-1]
        item={"ecu":f"{raw[2]:02X}","raw":s}
        if len(d)==3 and d[0]==0x7F and d[1]==requested:
            records.append({**item,"status":"negative_response","nrc":f"{d[2]:02X}"});continue
        if d[0]!=requested+0x40:raise ValueError("Antwortdienst passt nicht zur Abfrage")
        if requested==3:
            if len(d[1:])%2:raise ValueError("Ungültige Fehlercode-Länge")
            codes=[dtc(a,b) for a,b in zip(d[1::2],d[2::2]) if a or b]
            records.append({**item,"status":"ok","label":"Gespeicherte generische OBD-Fehlercodes","codes":codes});continue
        pid=int(cmd[2:],16)
        if len(d)<2 or d[1]!=pid:raise ValueError("PID passt nicht zur Abfrage")
        b=d[2:]
        if pid in (0,1):
            if len(b)!=4:raise ValueError("Ungültige PID-Länge")
            if pid==0:
                mask=int.from_bytes(b,"big")
                item.update(label="Unterstützte PIDs 01–20",supported=[f"{i:02X}" for i in range(1,33) if mask&(1<<(32-i))])
            else:item.update(label="Motorkontrollleuchte / DTC-Anzahl",mil=bool(b[0]&128),dtc_count=b[0]&127)
        else:
            label,unit,size,fn=PIDS[pid]
            if len(b)!=size:raise ValueError("Ungültige PID-Länge")
            item.update(label=label,unit=unit,value=fn(b))
        records.append({**item,"status":"ok"})
    if not records:raise ValueError("Keine auswertbare Antwort")
    return records

def import_log(path):
    p=Path(path)
    if p.stat().st_size>MAX_LOG:raise ValueError("Datei zu groß")
    data=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data,list) or len(data)>10000:raise ValueError("Erwartet: Liste von Abfragen")
    return [{"command":r["command"],"records":decode(r["command"],r["response"])} for r in data]
