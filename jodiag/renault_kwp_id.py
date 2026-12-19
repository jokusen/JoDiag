"""Offline inspection of recorded Renault STD_A identification reply (21 80).
No automatic session selection, no transmission. Explicit source address required.
"""
import re
from .kwp_live import validate_target

def decode(raw,target):
    validate_target(target)
    if target is None:raise ValueError("Explicit target required")
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){4,66}",raw):
        raise ValueError("Single short KWP frame required")
    b=bytes.fromhex(raw)
    if b[0]&0xC0!=0x80 or b[0]&63!=len(b)-4 or b[1]!=0xF1 or b[2]!=int(target,16) or sum(b[:-1])&255!=b[-1]:
        raise ValueError("Invalid KWP frame, checksum or source")
    d=b[3:-1]
    if len(d)==3 and d[:2]==b"\x7f\x21":
        return {"address":target,"status":"negative_response","nrc":f"{d[2]:02X}"}
    if not d.startswith(b"\x61\x80") or len(d)<26:
        raise ValueError("Not a complete STD_A identification payload")
    return {"address":target,"status":"candidate_identifiers","diagnostic_version":str(d[7]),
            "supplier_hex":d[8:11].hex().upper(),"software":d[16:18].hex().upper(),
            "version":d[18:20].hex().upper(),"payload_hex":d.hex(" ").upper(),
            "identity_verified":False,"note":"STD_A offsets; verify against selected local ECU definition and exact database identifiers."}

def match_index(raw,target,root,group,project):
    """Match all four decoded fields, preserving ambiguity and revision differences."""
    from .database import compare
    if not isinstance(group,str) or not group.strip() or not isinstance(project,str) or not project.strip():
        raise ValueError("Explicit group and project required")
    r=decode(raw,target)
    if r["status"]!="candidate_identifiers":
        return {**r,"matches":[]}
    supplier=bytes.fromhex(r["supplier_hex"])
    if any(not 32<=v<=126 for v in supplier) or not supplier.strip():
        return {**r,"matches":[],"status":"supplier_encoding_unconfirmed"}
    ids=[r["diagnostic_version"],supplier.decode("ascii").strip(),r["software"],r["version"]]
    hits=compare(root,group,ids,project)
    exact=[h for h in hits if h["exact"] and h["project_match"]]
    files=sorted({h["file"] for h in exact if h["file"]})
    return {**r,"identifiers":ids,"group":group,"project":project,"matches":hits[:50],
            "exact_files":files,"match_status":"single_exact_file" if len(files)==1 else "ambiguous" if len(files)>1 else "unconfirmed",
            "identity_verified":False,"write_compatibility_verified":False}
