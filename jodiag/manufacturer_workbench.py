"""Local manufacturer evidence index. Sources stay separate; no executable plans."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json,re
from . import function_registry,diagnostic_store,diagnostic_context,project_inventory,fleet,rdks_archive,rdks,ddt_compare,database,renault_reads

# Classification is only a navigation aid, never an address or identity mapping.
LABELS={"engine":"Motor / Antrieb","brakes":"ABS / Bremse","restraint":"Airbag / Rückhaltesystem","transmission":"Getriebe","body":"Komfort / Karosserie","ev":"Elektroantrieb / Batterie","tpms":"RDKS","climate":"Klimatisierung","steering":"Lenkung","infotainment":"Infotainment","other":"Weitere / unbekannt"}
RULES=(
("tpms",r"\b(tpms|rdks|reifendruck|reifendrucküberwachungssystem)\b"),
("brakes",r"\b(abs|esp|bremselektronik|antiblockiersystem)\b"),
("restraint",r"\b(airbag|rcm|srs|rückhalte)\b"),
("transmission",r"\b(bva|tcm|automatikgetriebe|getriebe|getriebesteuergerät|esm)\b"),
("ev",r"\b(bcb|evc|peb|vmr|bms|lbc|lbc2|batterieladeeinheit|elektrofahrzeug|leistungselektronikmodul)\b"),
("engine",r"\b(ecm|pcm|injection|motorelektronik|motorsteuergerät|antriebsstrang)\b"),
("climate",r"\b(aac|klimaanlage|klimasteuermodul|climatisation|hvac)\b"),
("steering",r"\b(eps|lenkung)\b"),
("body",r"\b(uch|bcm|cem|komfortsystem|zentralelektrik|türsteuergerät|cabrioverdeckbedienung)\b"),
("infotainment",r"\b(audio|radio|navigation|telefon|soundsystem|informationselektronik)\b"))
def category(name):
    n=name.casefold().replace("_"," ")
    hits={k for k,p in RULES if re.search(p,n)}
    return next(iter(hits)) if len(hits)==1 else "other"

def historical(store):
    grouped={};recordings=[]
    with diagnostic_store.connection(store,readonly=True) as db:
        for r in db.execute("SELECT sha,brand,version,vehicle_key,payload,count_matches FROM reports ORDER BY sha"):
            data=json.loads(r["payload"])
            if data.get("source_sha256")!=r["sha"]:raise ValueError("Report fingerprint reference differs")
            model=tuple((f["title"],f["value"]) for f in data["vehicle_fields"] if f["title"].casefold() in ("modell","fahrzeugmodell","model"))
            for s in data["systems"]:
                key=(r["brand"],r["version"],r["vehicle_key"] or "unassigned:"+r["sha"],model,s["name"])
                g=grouped.setdefault(key,{"sources":set(),"counts":Counter(),"codes":defaultdict(lambda:{"descriptions":set(),"statuses":Counter(),"sources":set()}),"empty_sections":0,"inconsistent_reports":set()})
                g["sources"].add(r["sha"])
                if not r["count_matches"]:g["inconsistent_reports"].add(r["sha"])
                if not s["records"]:g["empty_sections"]+=1
                for item in s["records"]:
                    code=g["codes"][item["code_raw"]];code["descriptions"].add(item["description"]);code["statuses"][item["status_raw"]]+=1;code["sources"].add(r["sha"])
                    g["counts"][item["status_raw"]]+=1
        for r in db.execute("SELECT schema_name,category,brand,count(*) AS recordings,sum(record_count) AS records FROM recordings GROUP BY schema_name,category,brand ORDER BY schema_name,category,brand"):
            recordings.append(dict(r))
    out=[]
    for (brand,version,vehicle_key,model,name),g in sorted(grouped.items(),key=lambda x:repr(x[0])):
        out.append({"brand_raw":brand,"version":version,"vehicle_group":vehicle_key,"model_fields":[list(x) for x in model],"system":name,"category":category(name),"report_count":len(g["sources"]),"source_hashes":sorted(g["sources"]),"empty_sections":g["empty_sections"],"inconsistent_report_count":len(g["inconsistent_reports"]),"fault_observations":sum(g["counts"].values()),"codes":[{"code_raw":k,"descriptions":sorted(v["descriptions"]),"description_conflict":len(v["descriptions"])>1,"status_counts":dict(v["statuses"]),"source_hashes":sorted(v["sources"])} for k,v in sorted(g["codes"].items())],"identity_verified":False,"meaning_verified":False})
    return out,recordings

def rdks_files(paths):
    if len(paths)>64:raise ValueError("At most 64 RDKS archive files")
    rows=[];seen=set();errors=[];total_bytes=0
    for p in map(Path,paths):
        try:
            if p.is_symlink() or p.stat().st_size>rdks_archive.MAX_BYTES:raise ValueError("Invalid archive")
            total_bytes+=p.stat().st_size
            if total_bytes>64*1024*1024:raise ValueError("Archive selection exceeds total size limit")
            raw=p.read_bytes();sha=hashlib.sha256(raw).hexdigest()
            if sha in seen:continue
            records=rdks_archive.load(p)
            info,_=rdks_archive.analyze(records)
            # Ring snapshots can repeat entries; count appearances only, not transmissions.
            sensor_views={};invalid_views=0
            for event in records:
                if event.get("kind")!="rx_snapshot":continue
                receiver=event.get("data",{}).get("receiver",{})
                if not isinstance(receiver,dict):continue
                messages=receiver.get("tpms_messages",[])
                if not isinstance(messages,list) or len(messages)>4096:raise ValueError("Invalid receiver ring")
                for item in messages:
                    if not isinstance(item,dict) or item.get("model")!="Renault-0435R":continue
                    try:sample=rdks.sample(item)
                    except ValueError:invalid_views+=1;continue
                    v=sensor_views.setdefault(sample["id"],{"appearances":0,"pressure_kpa_min":sample["pressure_kPa"],"pressure_kpa_max":sample["pressure_kPa"],"position":None})
                    v["appearances"]+=1;v["pressure_kpa_min"]=min(v["pressure_kpa_min"],sample["pressure_kPa"]);v["pressure_kpa_max"]=max(v["pressure_kpa_max"],sample["pressure_kPa"])
            info.update(receiver_ring_sensors=sensor_views,invalid_ring_samples=invalid_views,ring_appearances_are_unique_transmissions=False)
            if p.read_bytes()!=raw:raise ValueError("Archive changed during read")
            seen.add(sha)
            rows.append({"file":p.name,"sha256":sha,**info,"wheel_assignment_verified":False})
        except (ValueError,OSError) as exc:errors.append({"file":p.name,"error":str(exc)})
    return {"files":rows,"errors":errors,"records":sum(r["records"] for r in rows),"decoded_sensor_samples":sum(sum(s["samples"] for s in r["sensors"].values()) for r in rows),"receiver_ring_appearances":sum(sum(s["appearances"] for s in r["receiver_ring_sensors"].values()) for r in rows),"automatic_vehicle_assignment":False}

def build(folder,*,store=None,ddt_paths=(),projects=(),rdks_paths=()):
    if len(projects)>16 or len(ddt_paths)>8:raise ValueError("Bounded DDT selection required")
    registry=function_registry.build(folder,store=None)
    sources=[]
    for src in registry["sources"]:
        groups=[g for g in registry["groups"] if g["source_id"]==src["id"]]
        sources.append({**src,"group_count":len(groups),"function_count":sum(g["function_count"] for g in groups),"groups":groups})
    ddt=[]
    if ddt_paths:
        for project in sorted(set(projects)):
            r=project_inventory.build(ddt_paths,project)
            ddt.append({**r,"groups":[{**g,"category":category(g["group"]),"identity_verified":False} for g in r["groups"]]})
    has_store=store is not None and Path(store).is_file()
    history,recordings=historical(store) if has_store else ([],[])
    summary=diagnostic_store.summary(store) if has_store else None
    sections={k:{"label":label,"ddt_groups":sum(g["category"]==k for r in ddt for g in r["groups"]),"historical_groups":sum(g["category"]==k for g in history)} for k,label in LABELS.items()}
    rdks=rdks_files(rdks_paths)
    return {"schema":"jodiag.manufacturer_workbench.v1","categories":sections,"reference_sources":sources,"reference_group_count":registry["group_count"],"reference_function_count":registry["reference_function_count"],"unresolved_addresses":registry["unresolved"],"ddt_projects":ddt,"historical_store":summary,"historical_systems":history,"recording_inventory":recordings,"rdks":rdks,"vehicle_requests_sent":0,"automatic_reads_authorized":False,"write_authorized":False,"note":"Quellen bleiben getrennt. Kategorien dienen nur der Navigation; weder gleiche Namen noch Adressen belegen ECU-Identität oder Kompatibilität."}

def select(report,kind,key):
    if report.get("schema")!="jodiag.manufacturer_workbench.v1":raise ValueError("Workbench required")
    if kind=="category" and key in LABELS:
        return {"category":LABELS[key],"ddt_candidates":[{"project":r["project"],**g} for r in report["ddt_projects"] for g in r["groups"] if g["category"]==key],"historical_observations":[g for g in report["historical_systems"] if g["category"]==key],"note":report["note"],"rdks":report["rdks"] if key=="tpms" else None}
    if kind=="source":
        rows=[r for r in report["reference_sources"] if r["id"]==key]
        if len(rows)==1:return rows[0]
    raise ValueError("Unknown selection")


def identity_review(paths,project,group,target,recording):
    """Four exact AutoIdent fields plus explicit project and logical KWP address."""
    if not 1<=len(paths)<=8 or not isinstance(project,str) or not project.strip() or not isinstance(group,str) or not group.strip() or not isinstance(target,str) or not re.fullmatch(r"[0-9A-F]{2}",target) or target in ("00","F1","FF"):
        raise ValueError("Explicit source, project, group and KWP address required")
    raw=renault_reads.identity_frame(recording);ids=renault_reads.identifiers(raw,target)
    results=[];seen=set()
    for path in paths:
        data=ddt_compare.index_bytes(path);sha=hashlib.sha256(data).hexdigest()
        if sha in seen:continue
        seen.add(sha);root=database.parse_xml(data)
        candidates=[]
        for f in root.findall("Function"):
            if f.get("Name")!=group or not (f.get("Address","").isdigit() and int(f.get("Address"))==int(target,16)):continue
            for t in f.findall("Target"):
                protocol=t.findtext("Protocol") or ""
                if not any(k in protocol.casefold() for k in ("kwp","iso14230")):continue
                if project.casefold() not in {x.tag.casefold() for x in t.findall("Projects/*")}:continue
                for a in t.findall("AutoIdents/AutoIdent"):
                    actual=tuple(a.get(k,"").strip().upper() for k in database.FIELDS)
                    differences=[k for k,x,y in zip(database.FIELDS,actual,ids) if x!=y]
                    if len(differences)<=2:candidates.append({"file":t.get("href"),"protocol":protocol,"differences":differences,"exact":not differences})
        results.append({"source":Path(path).name,"index_sha256":sha,"candidates":sorted(candidates,key=lambda x:(len(x["differences"]),x["file"] or ""))})
    return {"project":project,"group":group,"address":target,"identifiers":list(ids),"sources":results,"exact_candidates":sum(c["exact"] for r in results for c in r["candidates"]),"identity_verified":False,"automatic_reads_authorized":False,"vehicle_requests_sent":0,"note":"Exakte Index-Kandidaten, keine Freigabe. Definition und Identität in derselben echten Sitzung separat prüfen."}
