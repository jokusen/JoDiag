"""Standard emissions status only; no inference of whole-vehicle health."""
from .obd_replay import dtc

COMMON=("Verbrennungsaussetzer","Kraftstoffsystem","Umfassende Komponenten")
SPARK={0:"Katalysator",1:"Beheizter Katalysator",2:"Tankentlüftung",3:"Sekundärluft",5:"Lambdasonde",6:"Lambdasondenheizung",7:"AGR/VVT"}
DIESEL={0:"NMHC-Katalysator",1:"NOx/SCR",3:"Ladedruck",5:"Abgassensor",6:"Partikelfilter",7:"AGR/VVT"}
CATEGORIES={3:"confirmed",7:"pending",10:"permanent"}

def codes(service,data,*,can):
    if service not in CATEGORIES:raise ValueError("Invalid DTC service")
    if can:
        if not data or len(data)!=1+2*data[0]:raise ValueError("CAN DTC count mismatch")
        pairs=data[1:]
        if any(not (a or b) for a,b in zip(pairs[::2],pairs[1::2])):raise ValueError("Zero code in CAN DTC list")
    else:
        if len(data)%2 or not data:raise ValueError("Invalid KWP DTC length")
        pairs=data
    return {"category":CATEGORIES[service],"codes":[dtc(a,b) for a,b in zip(pairs[::2],pairs[1::2]) if a or b]}

def monitor(pid,data):
    if pid not in (1,0x41) or len(data)!=4:raise ValueError("Invalid readiness PID/length")
    a,b,c,d=data
    if pid==0x41 and a:raise ValueError("Reserved PID 41 byte A")
    diesel=bool(b&8)
    rows=[]
    def add(key,label,flag,incomplete):
        rows.append({"monitor":key,"label":label,"flag":flag,"incomplete":incomplete,
                     "status":("incomplete" if incomplete else "complete") if flag else ("not_supported" if pid==1 else "support_unknown")})
    for i,label in enumerate(COMMON):
        add("B"+str(i),label,bool(b&(1<<i)),bool(b&(1<<(i+4))))
    for i,label in (DIESEL if diesel else SPARK).items():
        add("C"+str(i),label,bool(c&(1<<i)),bool(d&(1<<i)))
    result={"scope":"since_clear" if pid==1 else "current_cycle","ignition":"compression" if diesel else "spark","monitors":rows,
            "reserved_bits":{"B":b&128,"C":c&(0x14 if diesel else 0x10),"D":d&(0x14 if diesel else 0x10)}}
    if pid==1:result.update(mil=bool(a&128),dtc_count=a&127)
    else:
        for row in rows:
            row["status"]="support_unknown"
    return result

def correlate_cycle(cycle,baseline):
    # PID 41 flags are enabled, not supported. Use only same-ECU PID 01.
    match=baseline.get("status")=="ok" and baseline.get("ignition")==cycle["ignition"]
    support={r["monitor"]:r["flag"] for r in baseline.get("monitors",[])} if match else {}
    rows=[]
    for r in cycle["monitors"]:
        supported=support.get(r["monitor"])
        status="support_unknown" if supported is None else "not_supported" if not supported else ("incomplete" if r["incomplete"] else "complete")
        if supported is False and (r["flag"] or r["incomplete"]):status="inconsistent"
        rows.append({**r,"supported":supported,"enabled":r["flag"],"status":status})
    return {**cycle,"monitors":rows,"baseline_matched":match}
