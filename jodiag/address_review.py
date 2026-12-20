"""Special OBDb address metadata, not executable routes.

Schema: https://github.com/OBDb/.schemas/blob/main/signals.json
Only normal-fixed DA candidates and explicit extended-address metadata.
The default priority/tester assumption is marked; no live use.
"""
import re
def hexstr(v,n):
    return isinstance(v,str) and re.fullmatch(r"[0-9A-Fa-f]{"+str(n)+"}",v) is not None

def classify(row):
    h=row.get("header_raw");r=row.get("reply_raw");ctx=row.get("address_context_raw",{})
    out={**row,"candidate":None,"live_scan_authorized":False,"wire_verified":False}
    if ctx.get("proto") is not None or not isinstance(h,str) or not isinstance(r,str):return out
    h=h.upper();r=r.upper()
    if hexstr(h,3) and hexstr(r,3) and 0<int(h,16)<=0x7ff and 0<int(r,16)<=0x7ff and h!=r and hexstr(ctx.get("eax"),2) and not any(k in ctx for k in ("pri","tst")):
        out["candidate"]={"format":"can11_extended","request_id":h,"response_id":r,
                          "request_address_byte":ctx["eax"].upper(),"response_address_byte":None,
                          "status":"response_address_byte_unconfirmed"}
    elif re.fullmatch(r"DA[0-9A-F]{2}",h) and hexstr(r,2) and r==h[2:] and "eax" not in ctx:
        pri=ctx.get("pri","18");tester=ctx.get("tst","F1")
        if hexstr(pri,2) and int(pri,16)<=0x1f and hexstr(tester,2) and tester.upper()!=r:
            pri=pri.upper();tester=tester.upper()
            out["candidate"]={"format":"can29_normal_fixed","request_id":pri+h+tester,
                "response_id":pri+"DA"+tester+r,"assumptions":[k for k in ("pri","tst") if k not in ctx],
                "status":"address_candidate_only"}
    return out

def summarize(rows):
    from collections import Counter
    reviewed=[classify(r) for r in rows]
    return {"candidates":reviewed,"counts":dict(Counter(r["candidate"]["format"] if r["candidate"] else "unresolved" for r in reviewed)),
            "vehicle_requests_sent":0,"live_scan_authorized":False}
