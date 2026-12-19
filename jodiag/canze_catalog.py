"""Inspect user-supplied CanZE field definitions, never generate requests."""
from collections import Counter
import hashlib
from pathlib import Path
import math
import re

# MainActivity.java, upstream revision e9554a6. No model inferred from year.
VARIANTS={"Q210":0x002,"R240":0x020,"Q90":0x040,"R90":0x080,"X10PH2":0x010}
REVISION="e9554a6081187b034ff79d032e2eaeb94c1206b1"

def load(path,variant):
    if variant not in VARIANTS:raise ValueError("Choose explicit CanZE variant")
    p=Path(path)
    if p.stat().st_size>8*1024*1024:raise ValueError("Definition file too large")
    raw=p.read_bytes()
    rows=[];skipped=Counter()
    for i,line in enumerate(raw.decode("utf-8-sig").splitlines(),1):
        line=line.split("#",1)[0].strip()
        if not line:continue
        parts=[s.strip() for s in line.split(",")]
        if len(parts)<11:
            skipped["short_or_other_layout"]+=1;continue
        if len(rows)>=20000:raise ValueError("Too many definitions")
        sid,ident,start,end,scale,offset,decimals,unit,request,response,options=parts[:11]
        try:
            frame=int(ident,16);lo=int(start);hi=int(end);mask=int(options,16)
            resolution=float(scale);zero=int(offset);precision=int(decimals)
            if not (0<=frame<=0x1fffffff and 0<=lo<=hi<=32767 and math.isfinite(resolution)
                    and 0<=precision<=12 and 0<=mask<=0x7fff):raise ValueError
        except ValueError:
            skipped["invalid_definition"]+=1;continue
        if not mask&VARIANTS[variant]:
            skipped["other_variant"]+=1;continue
        if 0x800<=frame<=0x8ff:
            skipped["virtual_field"]+=1;continue
        # Only metadata for passive fields and paired read-data definitions.
        # Do not expose request bytes or create an execution path.
        if request or response:
            if not (re.fullmatch(r"21[0-9a-fA-F]{2}",request) and response.lower()=="61"+request[2:].lower()
                    or re.fullmatch(r"22[0-9a-fA-F]{4}",request) and response.lower()=="62"+request[2:].lower()):
                skipped["non_read_or_unpaired"]+=1;continue
        name=parts[11] if len(parts)>11 else ""
        if not name or not unit or (len(parts)>12 and parts[12]):
            skipped["non_numeric_or_unnamed"]+=1;continue
        signal=(sid or (f"{frame:x}.{response}.{lo}" if response else f"{frame:x}.{lo}")).lower()
        rows.append({"sid":signal,"name":name,"unit":unit,"line":i,"kind":"read_definition" if request else "passive_definition",
                     "variant":variant, "frame_id":f"{frame:X}", "response_prefix":response.upper(),
                     "start_bit":lo,"end_bit":hi,"resolution":resolution,"offset":zero,
                     "field_type":mask&0x700,"decimals":precision})
    counts=Counter(r["sid"] for r in rows)
    return {"schema":"jodiag.canze.catalog.v1","variant":variant,"source":p.name,"sha256":hashlib.sha256(raw).hexdigest(),
            "format_reference_revision":REVISION,"definitions":rows,"skipped":dict(skipped),
            "ambiguous_sids":sorted(k for k,v in counts.items() if v>1),
            "note":"Metadata candidates only; actual frames, ECU revision and compatibility not verified. Scaling is source-defined."}

def match(catalog,logged):
    groups={}
    for d in catalog["definitions"]:groups.setdefault(d["sid"],[]).append(d)
    result=[]
    for sid,name,unit in sorted({(r["sid"],r["name"],r["unit"]) for r in logged}):
        candidates=groups.get(sid.lower(),[])
        exact=[d for d in candidates if d["name"]==name and d["unit"]==unit]
        result.append({"sid":sid,"name":name,"unit":unit,
                       "status":"metadata_match" if len(exact)==1 and len(candidates)==1 else "ambiguous" if len(candidates)>1 else "metadata_mismatch" if candidates else "unknown"})
    return result
