"""Bounded standard OBD monitor and vehicle information decoders."""
import re
from . import auto_vehicle
PAGES=tuple(range(0,256,32))
INFO=(2,4,6,8,10,11)
SENSORS=(1,2,4,8,16,32,64,128)

def command(cmd):
    if re.fullmatch(r"(?:06[0-9A-F]{2}|09[0-9A-F]{2}|0113|05[0-9A-F]{4})",cmd):
        b=bytes.fromhex(cmd)
        if b[0]==9 and b[1] not in (*PAGES,*INFO,1,3,5,9):raise ValueError("Unsupported info type")
        if b[0]==5 and b[2] not in SENSORS:raise ValueError("Single oxygen sensor required")
        return b
    return None

def bitmap(pid,v):
    if len(v)!=4:raise ValueError("Bitmap length")
    return {"supported":[f"{pid+i:02X}" for i in range(1,33) if pid+i<=255 and int.from_bytes(v,"big")&(1<<(32-i))]}

def info(pid,v,can):
    if pid in PAGES:return bitmap(pid,v)
    if pid in (1,3,5,9):
        if can or len(v)!=1:raise ValueError("Invalid legacy count")
        return {"message_count":v[0]}
    if not can: # assembler supplies joined four-byte records
        if pid==2:
            if len(v)!=20 or v[:3]!=b"\0"*3:raise ValueError("Legacy VIN padding")
            v=b"\1"+v[3:]
        elif pid in (4,6,10):
            width={4:16,6:4,10:20}[pid]
            if not v or len(v)%width:raise ValueError("Legacy info length")
            v=bytes([len(v)//width])+v
        else:return {"data_hex":v.hex().upper(),"interpretation":"legacy raw"}
    if not v or not v[0]:raise ValueError("Empty info")
    n,data=v[0],v[1:]
    if pid in (8,11):
        if len(data)!=2*n:raise ValueError("IPT counter length")
        return {"counters_raw":[int.from_bytes(data[i:i+2],"big") for i in range(0,len(data),2)],"interpretation":"counter mapping unverified"}
    width={2:17,4:16,6:4,10:20}[pid]
    if len(data)!=n*width or pid==2 and n!=1:raise ValueError("Info item count mismatch")
    items=[data[i:i+width] for i in range(0,len(data),width)]
    if pid==6:return {"cvn":[x.hex().upper() for x in items]}
    if pid==2:
        vin=items[0].decode("ascii")
        if not auto_vehicle.valid_vin(vin):raise ValueError("Invalid VIN")
        return {"vin":vin,"identity_verified":False}
    values=[]
    for item in items:
        if any(b!=0 and not 32<=b<=126 for b in item):raise ValueError("Nonprintable info")
        values.append(item.rstrip(b"\0 ").decode("ascii").replace("\0"," "))
    return {"calibration_ids" if pid==4 else "ecu_names":values}

def monitor(pid,v,can):
    if pid in PAGES:return bitmap(pid,v)
    if not can:
        if len(v)!=5:raise ValueError("Legacy monitor length")
        return {"component_id":v[0]&127,"limit_type":"minimum" if v[0]&128 else "maximum","value_raw":int.from_bytes(v[1:3],"big"),"limit_raw":int.from_bytes(v[3:],"big"),"interpretation":"OEM scaling required"}
    data=bytes([pid])+v
    if len(data)%9 or not data:raise ValueError("CAN monitor record length")
    tests=[];seen=set()
    for i in range(0,len(data),9):
        mid,tid,unit=data[i:i+3]
        if mid!=pid or tid in seen:raise ValueError("Wrong MID or duplicate TID")
        seen.add(tid)
        raw=[int.from_bytes(data[j:j+2],"big") for j in (i+3,i+5,i+7)]
        r={"tid":f"{tid:02X}","uasid":f"{unit:02X}","value_raw":raw[0],"min_raw":raw[1],"max_raw":raw[2],"interpretation":"scaling unverified"}
        # Only a verified unit mapping; do not infer test completion or repairs.
        if unit==0x24 and raw[1]<=raw[2]:
            r.update(unit="count",value=raw[0],minimum=raw[1],maximum=raw[2],within_limits=raw[1]<=raw[0]<=raw[2],interpretation="numeric limit comparison only")
        tests.append(r)
    return {"tests":tests}

def oxygen(tid,sensor,v):
    if tid in PAGES:return {**bitmap(tid,v),"sensor_mask":sensor}
    if not v:raise ValueError("Empty oxygen test")
    r={"sensor_mask":sensor,"test_data_hex":v.hex().upper(),"interpretation":"TID scaling not qualified"}
    if 1<=tid<=10:
        if len(v)!=3:raise ValueError("Standard oxygen test length")
        factor,unit=(0.004,"s") if tid in (5,6) else (0.04,"s") if tid in (9,10) else (0.005,"V")
        r.update(unit=unit,value=round(v[0]*factor,6),minimum=round(v[1]*factor,6),maximum=round(v[2]*factor,6),
                 interpretation="numeric values only; completion not verified")
    return r

def legacy_info(payloads,c):
    if c[1] not in INFO:return payloads
    grouped={}
    for ecu,b in payloads:grouped.setdefault(ecu,[]).append(b)
    out=[]
    for ecu,parts in grouped.items():
        if len(parts)==1 and parts[0][:1]==b"\x7f":out.append((ecu,parts[0]));continue
        if any(len(p)!=7 or p[:2]!=bytes((0x49,c[1])) or p[2]!=i for i,p in enumerate(parts,1)):
            raise ValueError("Legacy info sequence/length")
        out.append((ecu,bytes((0x49,c[1]))+b"".join(p[3:] for p in parts)))
    return out

def collect(protocol,known,read,pages):
    can=protocol not in ("4","5")
    result={"monitor_ids":{},"info_types":{},"oxygen_test_ids":{},"responses":{},"deferred":[]}
    def query(cmd,eligible):
        rows={ecu:{"status":"not_observed"} for ecu in sorted(eligible)}
        for r in read(cmd):
            ecu=r["ecu"]
            if ecu not in known or r["status"]=="ok" and ecu not in eligible:raise ValueError("Unexpected advanced response source")
            if ecu in eligible:rows[ecu]=r
        result["responses"][cmd]=rows
        return rows
    for service,key in ((6,"monitor_ids"),(9,"info_types")):
        scope={};pages(service,scope,set(known))
        result[key]={e:sorted(v) for e,v in sorted(scope.items())}
        ids=sorted({int(x,16) for v in scope.values() for x in v if int(x,16) not in PAGES})
        permitted=ids if service==6 else [i for i in ids if i in INFO or not can and i in (1,3,5,9)]
        for pid in permitted[:12]:
            rows=query(f"{service:02X}{pid:02X}",{e for e,v in scope.items() if f"{pid:02X}" in v})
            if service==9 and not can and pid in (2,4,6,10):
                count_pid={2:1,4:3,6:5,10:9}[pid]
                for ecu,row in rows.items():
                    if row["status"]!="ok":continue
                    count=result["responses"].get(f"09{count_pid:02X}",{}).get(ecu,{})
                    actual=(len(bytes.fromhex(row["payload_hex"]))-2)//4
                    if count.get("status")=="ok" and count["message_count"]!=actual:
                        raise ValueError("Legacy info message count mismatch")
                    row["legacy_message_count_verified"]=count.get("status")=="ok"
        result["deferred"] += [f"{service:02X}{i:02X}" for i in ids if i not in permitted[:12]]
    if not can:
        eligible={e for e,v in known.items() if "13" in v}
        if eligible:
            sensor_rows=query("0113",eligible)
            for sensor in SENSORS:
                targets={e for e,r in sensor_rows.items() if r["status"]=="ok" and r["sensor_mask"]&sensor}
                if not targets:continue
                scope={};expected=targets
                for tid in PAGES:
                    if not expected:break
                    rows=query(f"05{tid:02X}{sensor:02X}",expected)
                    for e,r in rows.items():
                        if r["status"]=="ok":scope.setdefault(e,set()).update(r["supported"])
                    expected={e for e,r in rows.items() if r["status"]=="ok" and f"{tid+32:02X}" in scope[e]}
                result["oxygen_test_ids"][f"{sensor:02X}"]={e:sorted(v) for e,v in scope.items()}
                ids=sorted({int(x,16) for v in scope.values() for x in v if int(x,16) not in PAGES})
                # Bound the entire oxygen result sweep, not merely each sensor.
                for tid in ids:
                    cmd=f"05{tid:02X}{sensor:02X}"
                    if sum(k.startswith("05") and int(k[2:4],16) not in PAGES for k in result["responses"])>=12:
                        result["deferred"].append(cmd);continue
                    query(cmd,{e for e,v in scope.items() if f"{tid:02X}" in v})
    result["mode05_status"]="not_applicable_protocol" if can else "scoped_pid13_only"
    return result
