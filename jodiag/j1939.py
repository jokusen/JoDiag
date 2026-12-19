"""Passive classic J1939, selected standard PGNs, broadcast BAM only."""
from .can_stream import valid_id
from .telemetry import Series

SOURCES=["https://www.csselectronics.com/pages/j1939-explained-simple-intro-tutorial",
         "https://www.csselectronics.com/pages/j1939-73-dm1-diagnostic-message-dtc",
         "https://canlogger.csselectronics.com/tools-docs/decoders_txt/transportprotocol/j1939tp.html",
         "https://www.cattron.com/wp-content/uploads/dynagen-tough-series-J1939-reference-manual-en.pdf#page=23"]

# Selected standard field layouts, DynaGen J1939 Reference Manual p. 23.
# Conservative numerical data range; all reserved/error/unavailable values
# and out-of-range values are represented as missing, not physical readings.
# (SPN, label, unit, byte offset, length, scale, offset, maximum raw)
SIGNALS={
 61444:((190,"Motordrehzahl","U/min",3,2,.125,0,64255),(513,"Motordrehmoment (relativ)","%",2,1,1,-125,250)),
 61443:((92,"Motorlast","%",2,1,1,0,125),),
 65262:((110,"Kühlmitteltemperatur","°C",0,1,1,-40,250),),
 65263:((100,"Motoröldruck","kPa",3,1,4,0,250),),
 65271:((168,"Versorgungsspannung","V",4,2,.05,0,64255),),
 65276:((96,"Kraftstofffüllstand","%",1,1,.4,0,250),),
 65253:((247,"Motorbetriebsstunden","h",0,4,.05,0,0xFAFFFFFF),),
}

def header(ident):
    if not valid_id(ident) or len(ident)!=8:raise ValueError("29-bit CAN ID required")
    n=int(ident,16);pf=(n>>16)&255;ps=(n>>8)&255
    return {"priority":(n>>26)&7,"pgn":((n>>8)&0x3ffff)&(0x3ff00 if pf<240 else 0x3ffff),
            "source":n&255,"destination":ps if pf<240 else None}

def dm1(data):
    if len(data)<6:raise ValueError("Short DM1")
    if len(data)==8:
        if data[6:]!=b"\xff\xff":raise ValueError("Unexpected DM1 padding")
        data=data[:6]
    if (len(data)-2)%4:raise ValueError("Incomplete DTC record")
    lamps={name:{"status_raw":(data[0]>>shift)&3,"flash_raw":(data[1]>>shift)&3}
           for name,shift in (("mil",6),("red_stop",4),("amber_warning",2),("protect",0))}
    records=[]
    empty=data[2:]==bytes(4)
    if not empty:
        for i in range(2,len(data),4):
            a,b,c,d=data[i:i+4];cm=d>>7
            records.append({"raw":data[i:i+4].hex().upper(),"spn":a|(b<<8)|((c&224)<<11) if cm==0 else None,
                            "fmi":c&31 if cm==0 else None,"occurrence_count":d&127 if d&127!=127 else None,
                            "conversion_method":cm})
    return {"lamps":lamps,"records":records,"zero_dtc_marker":empty,"fault_memory_complete_verified":False}

def analyze(stream,bus):
    if not any(f["bus"]==bus for f in stream["frames"]):raise ValueError("Select observed bus")
    groups={};pending={};issues=[];faults=[];samples={}
    def emit(pgn,sa,t,data):
        if pgn==65226:
            try:faults.append({"source":sa,"time_s":t,**dm1(data)})
            except ValueError as exc:issues.append({"source":sa,"time_s":t,"reason":str(exc)})
        elif pgn in SIGNALS:
            if len(data)!=8:issues.append({"source":sa,"time_s":t,"reason":"invalid_pgn_length","pgn":pgn});return
            for spn,label,unit,start,n,factor,offset,max_raw in SIGNALS[pgn]:
                raw=int.from_bytes(data[start:start+n],"little")
                samples.setdefault((sa,spn,label,unit),[]).append((t,raw*factor+offset if raw<=max_raw else None))
    for f in stream["frames"]:
        if f["bus"]!=bus or len(f["id"])!=8:continue
        h=header(f["id"]);pgn=h["pgn"];sa=h["source"];t=f["time_s"];b=bytes.fromhex(f["data"])
        groups[(sa,pgn)]=groups.get((sa,pgn),0)+1
        if sa in pending and t-pending[sa][3]>.75:
            issues.append({"source":sa,"time_s":t,"reason":"bam_timeout"});del pending[sa]
        if pgn==60416 and h["destination"]==255:
            if len(b)==8 and b[0]==32:
                if sa in pending:issues.append({"source":sa,"time_s":t,"reason":"bam_interrupted"});del pending[sa]
                n=int.from_bytes(b[1:3],"little");count=b[3];target=int.from_bytes(b[5:8],"little")
                if not 9<=n<=1785 or count!=(n+6)//7 or b[4]!=255 or target>0x3ffff:
                    issues.append({"source":sa,"time_s":t,"reason":"invalid_bam"});continue
                pending[sa]=(target,n,1,t,bytearray())
            elif len(b)==8 and b[0]==255:pending.pop(sa,None)
        elif pgn==60160 and h["destination"]==255:
            if sa not in pending:issues.append({"source":sa,"time_s":t,"reason":"orphan_tp_dt"});continue
            target,n,seq,_,raw=pending[sa]
            if len(b)!=8 or b[0]!=seq:
                issues.append({"source":sa,"time_s":t,"reason":"bam_sequence_or_length"});del pending[sa];continue
            raw.extend(b[1:])
            if len(raw)>=n:
                emit(target,sa,t,bytes(raw[:n]));del pending[sa]
            else:pending[sa]=(target,n,seq+1,t,raw)
        else:emit(pgn,sa,t,b)
    for sa,(_,_,_,t,_) in pending.items():issues.append({"source":sa,"time_s":t,"reason":"incomplete_bam"})
    channels=[Series(f"SA {sa:02X} / {label} SPN {spn}",unit,"CAN-Aufzeichnung [s]",tuple(points)) for (sa,spn,label,unit),points in sorted(samples.items())]
    return channels,{"kind":stream["kind"],"source_sha256":stream["sha256"],"bus":bus,"pgns":[{"source":sa,"pgn":pgn,"frames":n} for (sa,pgn),n in sorted(groups.items())],
        "dm1":faults,"issues":issues,"sources":SOURCES,"identity_verified":False,
        "note":"Explicit J1939 bus selection. Broadcast BAM only; no addressed TP, address claiming, live traffic or complete fault-memory assertion."}
