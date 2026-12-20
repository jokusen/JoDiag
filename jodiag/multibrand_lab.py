"""Synthetic BMW-style extended and Honda-style normal-fixed addressing.
No manufacturer commands or identities are asserted. No I/O.
"""
from . import diagnostic_core as core,virtual_scan

MODELS=("bmw_style_sim","honda_style_sim")
CASES=("normal","wrong_source","truncated","wrong_selector","pending","duplicate","negative")
def extended_frames(ident,ea,payload):
    if len(payload)<=6:parts=[bytes([len(payload)])+payload]
    else:
        n=len(payload);parts=[bytes([0x10|(n>>8),n&255])+payload[:5]]
        parts.extend(bytes([0x20|((i+1)&15)])+payload[pos:pos+6] for i,pos in enumerate(range(5,n,6)))
    return [{"id":ident,"data":(bytes([ea])+p).hex(" ").upper()} for p in parts]

def run(model,scenario):
    if model not in MODELS or scenario not in CASES:raise ValueError("Unknown synthetic case")
    ext=model==MODELS[0];q,a=("6F1","612") if ext else ("18DA10F1","18DAF110")
    payload=b"\x62\x12\x34"+bytes(range(20))
    if scenario=="wrong_selector":payload=b"\x62\x12\x35"+payload[3:]
    elif scenario=="pending":payload=b"\x7f\x22\x78"
    elif scenario=="negative":payload=b"\x7f\x22\x31"
    raw=extended_frames(a,0xf1,payload) if ext else virtual_scan.frames(a,payload)
    if scenario=="wrong_source":
        if ext:raw[0]["data"]="F2"+raw[0]["data"][2:]
        else:raw[0]["id"]="18DAF111"
    elif scenario=="truncated":raw=raw[:-1]
    elif scenario=="duplicate":raw=raw+raw
    try:
        r=core.review_extended(q,a,b"\x22\x12\x34",raw,response_address_byte="F1") if ext else core.review("can",q,a,b"\x22\x12\x34",raw)
        actual=r["status"]
    except core.ResponseError as exc:actual=exc.status
    expected={"normal":"positive_response","wrong_source":"source_mismatch","truncated":"invalid_frame",
              "wrong_selector":"response_mismatch","pending":"response_pending","duplicate":"ambiguous_response","negative":"negative_response"}[scenario]
    return {"scenario":model+"_"+scenario,"kind":"simulation","hardware_access":False,"vehicle_requests_sent":0,
            "passed":actual==expected,"actual":actual,"expected":expected}
def run_all():return [run(m,c) for m in MODELS for c in CASES]
