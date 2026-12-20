"""Explicit, locally enrolled Zoe UCH VIN-only read. No configuration writes."""
import hashlib
import json
from pathlib import Path
import re
from . import auto_vehicle,icarsoft_scn,icarsoft_history,renault_vin,ddt_offline
from .elm_probe import probe,_exchange
from .live_run import open_serial
from .can_replay import reassemble

IDS=["4","001","140E","2300"]
MEMBER="ecus/BCM95_SW25_V1.1_20150429T131442.xml"
SETUP=("ATD","ATE0","ATL0","ATS1","ATH1","ATM0","ATR1","ATSP6","ATCAF1","ATCFC1","ATSH745","ATCRA765","ATFCSH745","ATFCSD300000","ATFCSM1")

def default_path():
    return Path(__file__).resolve().parents[1]/"private"/"zoe-uch-vin-profile.json"

def identity(payload):
    if len(payload)!=26 or not payload.startswith(b"\x61\x80"):raise ValueError("Unexpected UCH identification")
    return [str(payload[7]),payload[8:11].decode("ascii"),payload[16:18].hex().upper(),payload[18:20].hex().upper()]

def vin(payload):
    if len(payload)!=21 or not payload.startswith(b"\x61\x81"):raise ValueError("Unexpected UCH VIN layout")
    b=payload[2:19];v=b.decode("ascii")
    if not auto_vehicle.valid_vin(v) or renault_vin.crc(b)!=payload[19:]:raise ValueError("Invalid VIN or CRC")
    return v

def definition(path):
    d,m=ddt_offline.read_xml(path,MEMBER)
    c=ddt_offline.children;o=ddt_offline.one
    if o(d,"Function").get("Address")!="38" or o(d,"CAN").get("BaudRate")!="500000":raise ValueError("Unexpected UCH protocol")
    exact=[a for a in c(o(d,"AutoIdents"),"AutoIdent") if [a.get(k) for k in ("DiagVersion","Supplier","Soft","Version")]==IDS]
    if len(exact)!=1:raise ValueError("Exact UCH definition missing")
    defs=ddt_offline.data_index(d)
    for selector,minimum in (("2180",26),("2181",21)):
        hits=[]
        for r in c(o(d,"Requests"),"Request"):
            s=c(r,"Sent")
            if len(s)!=1:continue
            b=c(s[0],"SentBytes")
            if len(b)==1 and (b[0].text or "").strip().upper()==selector:
                if len(s[0])!=1:raise ValueError("Unexpected request fields")
                rec=o(r,"Received")
                if rec.get("MinBytes")!=str(minimum):raise ValueError("Unexpected reply size")
                hits.append(rec)
        if len(hits)!=1:raise ValueError("Unique read definition required")
        if selector=="2181":
            fields=c(hits[0],"DataItem")
            if len(fields)!=2:raise ValueError("Unexpected VIN fields")
            for f,offset,n in zip(sorted(fields,key=lambda f:int(f.get("FirstByte","0"))),(3,20),(17,2)):
                if f.get("FirstByte")!=str(offset) or f.get("BitOffset","0")!="0" or o(defs[f.get("Name")],"Bytes").get("count")!=str(n):
                    raise ValueError("Unexpected VIN field layout")
    return m["sha256"]

def prepare(source,scn,history):
    ref=icarsoft_history.load(history)
    # The observed Renault history package uses a numeric brand token;
    # the SCN header independently requires Brand:RENAULT.
    if ref["brand_raw"].strip().upper()!="0X1C" or not ref.get("filename_vin_consistent") or not ref["count_matches"] or not auto_vehicle.valid_vin(ref["vin"]):
        raise ValueError("Reference report unconfirmed")
    if Path(scn).stat().st_size>icarsoft_scn.MAX_BYTES:raise ValueError("SCN too large")
    raw=Path(scn).read_bytes();meta,rows=icarsoft_scn.records(raw)
    if meta.get("Brand")!="RENAULT":raise ValueError("Renault SCN reference required")
    ids=[];vins=[]
    for q,a in zip(rows,rows[1:]):
        if q[3][6]!=0x51 or a[3][6]!=0x52:continue
        _,qt,x=icarsoft_scn.embedded(q,False);_,at,y=icarsoft_scn.embedded(a,True)
        if qt!=at or qt!="can_record_candidate" or x["address"]!="745" or y["address"]!="765":continue
        if x["payload"]==b"\x21\x80" and y["payload"][:2]==b"\x61\x80":ids.append(identity(y["payload"]))
        if x["payload"]==b"\x21\x81" and y["payload"][:2]==b"\x61\x81":vins.append(vin(y["payload"]))
    if not ids or any(i!=IDS for i in ids) or not vins or any(v!=ref["vin"] for v in vins):raise ValueError("Historical UCH evidence mismatch")
    return {"schema":"jodiag.zoe_uch_vin.v1","source":str(Path(source).resolve()),"definition_sha256":definition(source),
            "scn":str(Path(scn).resolve()),"scn_sha256":hashlib.sha256(raw).hexdigest(),
            "history":str(Path(history).resolve()),"history_sha256":ref["source_sha256"]}

def validate(profile):
    if not isinstance(profile,dict) or profile.get("schema")!="jodiag.zoe_uch_vin.v1":raise ValueError("Invalid Zoe profile")
    if prepare(profile["source"],profile["scn"],profile["history"])!=profile:raise ValueError("Zoe reference changed")
    return icarsoft_history.load(profile["history"])["vin"]

def load(path=None):
    p=Path(path) if path else default_path()
    if not p.exists():return None
    if p.stat().st_size>65536:raise ValueError("Zoe profile too large")
    d=json.loads(p.read_text(encoding="utf-8-sig"));validate(d);return d

def reply(raw,prefix,length):
    frames=[]
    for line in raw.splitlines():
        p=line.split()
        if len(p)<2 or p[0]!="765" or not all(re.fullmatch(r"[0-9A-F]{2}",v) for v in p[1:]):raise ValueError("Unexpected UCH response/source")
        frames.append({"id":p[0],"data":" ".join(p[1:])})
    r=reassemble(frames)
    if len(r)!=1 or len(r[0][1])!=length or not r[0][1].startswith(prefix):raise ValueError("Unexpected UCH payload")
    return r[0][1]

def identify(port,baud,profile,*,confirmed=False,factory=open_serial,cancelled=lambda:False,notify=lambda _:None):
    if confirmed is not True:raise ValueError("Explicit stationary Zoe VIN read approval required")
    expected=validate(profile)
    result={"status":"vin_unavailable","vin":None,"vins":[],"ecus":[],"vehicle_requests_sent":0,
            "vin_method":"zoe_uch_2181","protocol":"CAN 11 Bit 500 kbit/s","protocol_number":"6","trace":[]}
    def finish(status,**kw):return {**result,"status":status,**kw}
    if cancelled():return finish("cancelled")
    try:
        with factory(port,baud) as t:
            adapter=probe(t);result["adapter"]=adapter
            v=adapter["voltage_v"]
            if adapter["device_identity"]!="vLinker FS r2" or v is None or not 11.8<=v<=15:return finish("voltage_unconfirmed")
            active=False;close_ok=False;session_end=False;outcome="vin_unavailable";found=None
            def command(c,prefix,n):
                result["vehicle_requests_sent"]+=1
                result["trace"].append({"command":c})
                return reply(_exchange(t,c,timeout=8),prefix,n)
            try:
                for c in SETUP:
                    if cancelled():outcome="cancelled";break
                    if _exchange(t,c)!="OK":raise ValueError("Adapter setup rejected")
                else:
                    if cancelled():outcome="cancelled"
                    else:
                        notify("Zoe UCH: Identifikation")
                        active=True
                        command("10C0",b"\x50\xc0",2)
                        if cancelled():outcome="cancelled"
                        elif identity(command("2180",b"\x61\x80",26))!=IDS:outcome="identity_mismatch"
                        elif cancelled():outcome="cancelled"
                        else:
                            found=vin(command("2181",b"\x61\x81",21))
                            outcome="vin_read" if found==expected else "reference_vin_conflict"
            except (OSError,ValueError) as e:
                outcome="communication_error";result["trace"].append({"error_type":type(e).__name__})
            finally:
                try:
                    if active:
                        command("1081",b"\x50\x81",2);session_end=True
                except (OSError,ValueError):pass
                try:close_ok=_exchange(t,"ATPC")=="OK"
                except (OSError,ValueError):pass
            result["session_end_confirmed"]=session_end;result["adapter_close_confirmed"]=close_ok
            if not close_ok or active and not session_end:return finish("session_close_failed")
            if cancelled():return finish("cancelled")
            if outcome=="vin_read":
                return finish(outcome,vin=found,vins=[{"ecu":"765","vin":found}],reference_vin_matched=True,
                              fallback_results=[{"ecu":"765","identifiers":IDS,"status":"vin_read","vin_crc_verified":True}])
            return finish(outcome)
    except (OSError,ValueError) as e:return finish("communication_error",error_type=type(e).__name__)
