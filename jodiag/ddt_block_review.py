"""Offline-only local DDT block review and paired KWP replay.

Candidate definitions never authorize transmission or establish ECU identity.
The caller selects a local definition and an existing STD_A identity log.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from . import database, ddt_address, ddt_offline, ddt_terms, renault_reads, oem_recordings

SCHEMA="jodiag.ddt_block_review.v1"


def prepare(source,member,project,target,identity_log,*,include_raw=False):
    address=ddt_address.load(source,member)
    if (address["address"]!=target or project.casefold() not in
            {p.casefold() for p in address["projects"]} or "FastInit" not in address["initialization"]):
        raise ValueError("Definition address, project or protocol differs")
    t,meta=ddt_offline.read_xml(source,member)
    cat=ddt_offline.catalog(source,member,include_raw=include_raw)
    if len({address["sha256"],meta["sha256"],cat["sha256"]})!=1:
        raise ValueError("Definition changed during review")
    ids=renault_reads.identifiers(renault_reads.identity_frame(identity_log),target)
    entries=[]
    for a in ddt_offline.children(ddt_offline.one(t,"AutoIdents"),"AutoIdent"):
        values=tuple(a.get(key,"").strip().upper() for key in database.FIELDS)
        if not all(values):continue
        differences=[key for key,actual,wanted in zip(database.FIELDS,values,ids) if actual!=wanted]
        entries.append(differences)
    exact=sum(not x for x in entries)
    blocks=[]
    for r in cat["requests"]:
        fields=r["fields"]
        blocks.append({"prefix":r["prefix"],"minimum_bytes":r["minimum_bytes"],
                       "fields":len(fields),"numeric_fields":sum(f["kind"]=="scaled" for f in fields),
                       "enum_fields":sum(f["kind"]=="enum" for f in fields),
                       "raw_fields":sum(f["kind"] in ("raw_integer","raw_bytes") for f in fields),
                       "translated_fields":sum(ddt_terms.annotate(f["name"])["german"] is not None for f in fields)})
    report={"schema":SCHEMA,"target":target,"project":project,"definition_sha256":meta["sha256"],
            "identifiers":list(ids),"exact_definition_entries":exact,
            "closest_differences":sorted([x for x in entries if len(x)==min(map(len,entries),default=4)]),
            "definition_status":"exact_local_candidate" if exact==1 else "ambiguous" if exact>1 else "revision_unconfirmed",
            "blocks":sorted(blocks,key=lambda x:(-x["fields"],x["prefix"])),
            "block_count":len(blocks),"multi_field_blocks":sum(x["fields"]>1 for x in blocks),
            "field_occurrences":sum(x["fields"] for x in blocks),
            "skipped":cat["skipped"],"include_raw":include_raw,"identity_verified":False,"live_authorized":False,
            "vehicle_requests_sent":0}
    return report,cat


def replay(source,member,project,target,identity_log,recording,*,include_raw=False):
    report,cat=prepare(source,member,project,target,identity_log,include_raw=include_raw)
    if not isinstance(recording,dict) or recording.get("schema")!="jodiag.oem_recording.v1":
        raise ValueError("Select paired OEM recording")
    kind=recording.get("kind")
    if kind not in ("recorded","simulation") or recording.get("scope")!=project:
        raise ValueError("Explicit recording provenance and project required")
    if include_raw and kind!="simulation":raise ValueError("Extended raw fields require simulation")
    # Real recorded interpretation requires exact local identity; even then
    # recording-to-vehicle association is not independently verified here.
    if kind=="recorded" and report["definition_status"]!="exact_local_candidate":
        raise ValueError("Recorded OEM interpretation requires exact local identity candidate")
    tx=recording.get("transactions")
    if not isinstance(tx,list) or not 1<=len(tx)<=1024:raise ValueError("Bounded transaction list required")
    rows=[]
    for i,t in enumerate(tx):
        if t.get("transport")!="kwp_short" or t.get("protocol")!="kwp" or t.get("response_id")!=target:
            raise ValueError("Unexpected recorded transport or ECU")
        q=oem_recordings.hexbytes(t["request"])
        if len(q)!=2 or q[0]!=0x21 or q[1] in (0x80,0x81):
            raise ValueError("Only supported measurement blocks")
        prefix=(bytes([0x61,q[1]])).hex().upper()
        if sum(r["prefix"]==prefix for r in cat["requests"])!=1:
            raise ValueError("Unknown or ambiguous measurement block")
        payload=oem_recordings.response(t)
        if len(payload)==3 and payload[:2]==b"\x7f\x21":
            rows.append({"index":i,"prefix":prefix,"status":"negative_response","nrc":f"{payload[2]:02X}","values":[]})
            continue
        if payload[:2].hex().upper()!=prefix:raise ValueError("Mismatched paired response")
        decoded=ddt_offline.decode(cat,payload.hex(" ").upper(),kind=kind)
        values=[{**v,"terminology":ddt_terms.annotate(v["name"])} for v in decoded["values"]]
        rows.append({"index":i,"prefix":prefix,"status":"ok","values":values})
    return {**report,"kind":kind,"transactions":rows,"status_counts":dict(Counter(r["status"] for r in rows)),
            "decoded_field_occurrences":sum(len(r["values"]) for r in rows),
            "recording_identity_association_verified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--member")
    p.add_argument("--project",required=True)
    p.add_argument("--target",required=True)
    p.add_argument("--identity-log",type=Path,required=True)
    p.add_argument("--recording",type=Path)
    p.add_argument("--include-raw",action="store_true",help="Additional opaque fields; simulation only for replay")
    a=p.parse_args()
    args=(a.source,a.member,a.project,a.target,a.identity_log)
    if a.recording:
        if a.recording.stat().st_size>8*1024*1024:raise ValueError("Recording too large")
        r=replay(*args,json.loads(a.recording.read_text(encoding="utf-8")),include_raw=a.include_raw)
    else:r,_=prepare(*args,include_raw=a.include_raw)
    print(json.dumps(r,ensure_ascii=True,indent=2))


if __name__=="__main__":main()
