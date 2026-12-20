"""Integrated offline workshop flow. Existing cases remain the evidence authority."""
from pathlib import Path
from collections import defaultdict
import hashlib
from . import auto_vehicle,fleet,diagnostic_context,obd_workbench,workshop,repair_learning,measure_import,function_registry,variant_plan,manufacturer_workbench,diagnostic_store,oem_recordings

def route(vehicle,folder):
    fleet.validate({"schema":"jodiag.fleet.v1","vehicles":[vehicle]})
    backends=vehicle.get("backends",[]);project=vehicle.get("project")
    # Explicit model-family rules only. No generic make-only match.
    name=vehicle["name"].casefold()
    ids=set()
    if "obd_generic" in backends:ids.add("obdb_sae_j1979")
    if project=="x10" and "zoe" in name and "ddt_can" in backends:ids.update(("canze_zoe_phase1","obdb_zoe_default"))
    if "mercedes" in name and ("s211" in (vehicle.get("model") or "").casefold()):ids.add("obdb_mercedes_benz_e_class_default")
    if "jeep" in name and "kj" in name:ids.add("obdb_jeep_cherokee_default")
    refs=[{k:r[k] for k in ("id","scope","status","revision","sha256")} for r in diagnostic_context.reference_overview(folder) if r["id"] in ids]
    return {"vehicle_id":vehicle["id"],"vehicle_name":vehicle["name"],"project":project,"routes":[{"backend":b,"label":fleet.BACKENDS[b],"requires_explicit_qualification":True} for b in backends],
            "references":refs,"identity_verified_live":False,"automatic_execution":False}

def identified(result,vehicles,registry,folder):
    match=auto_vehicle.match_vehicle(result,vehicles,registry)
    if match["status"]!="local_match":return {"status":match["status"],"route":None,"automatic_execution":False}
    v=match["vehicle"];vin=result["vin"]
    known={k for k,ids in registry.items() if v["id"] in ids}
    if v.get("vin"):known.add(v["vin"])
    if known!={vin}:return {"status":"local_registry_conflict","route":None,"automatic_execution":False}
    return {"status":"local_match","route":route(v,folder),"automatic_execution":False}

def build(vehicle,case,folder,*,inventory_path=None,measurement_paths=(),repair_folder=None,ddt_paths=(),historical_store=None,registry=None,oem_paths=(),confirmed=False):
    if confirmed is not True:raise ValueError("Confirm vehicle and evidence association")
    workshop.validate(case)
    if case["vehicle"]["id"]!=vehicle["id"]:raise ValueError("Vehicle/case mismatch")
    routes=route(vehicle,folder);state=workshop.status(case)
    evidence=[];findings=[];checks=[];seen=set()
    def step(priority,kind,action,**kw):
        checks.append({"priority":priority,"kind":kind,"action":action,**kw})
    inv=None
    linked_vins={vin for vin,ids in (registry or {}).items() if vehicle["id"] in ids}
    if vehicle.get("vin"):linked_vins.add(vehicle["vin"])
    if len(linked_vins)>1:raise ValueError("Conflicting local VIN associations")
    historical=[]
    if historical_store is not None and Path(historical_store).is_file():
        assignments=diagnostic_context.assignments([vehicle],registry or {},p=historical_store)
        groups={g["group_key"] for g in assignments["groups"] if g["local_vehicle_id"]==vehicle["id"]}
        rows,_=manufacturer_workbench.historical(historical_store)
        historical=[g for g in rows if g["vehicle_group"] in groups]
        for g in historical:
            if g["codes"]:step(2,"historical_review","Historischen Befund mit aktueller ECU-Version und Fehlerstatus abgleichen",system=g["system"],codes=[c["code_raw"] for c in g["codes"]])
    oem=[]
    if not isinstance(oem_paths,(list,tuple)) or len(oem_paths)>8:raise ValueError("Select up to eight OEM recordings")
    for p in oem_paths:
        r=oem_recordings.load(p)
        if r["source_sha256"] in seen:continue
        seen.add(r["source_sha256"])
        oem.append(r)
        evidence.append({"kind":"oem_recording","sha256":r["source_sha256"],"recording_kind":r["kind"],"linked_to_case":any(e["sha256"]==r["source_sha256"] for e in state["inventory_links"])})
        if r["kind"]=="simulation":step(1,"simulation","OEM-Simulation nicht als Fahrzeugbefund verwenden")
        else:step(2,"oem_review","OEM-Antworten und passende Steuergerätedefinitionen prüfen",scope=r["scope"],sha256=r["source_sha256"])

    if inventory_path:
        inv=obd_workbench.load(inventory_path)
        vins={v["vin"] for e in inv["ecus"] for v in e["vehicle_info"].values() if "vin" in v}
        if len(vins)>1 or linked_vins and vins and vins!=linked_vins:raise ValueError("Conflicting recorded VIN")
        seen.add(inv["source_sha256"])
        evidence.append({"kind":"obd_inventory","sha256":inv["source_sha256"],"association":"operator_confirmed","linked_to_case":any(e["sha256"]==inv["source_sha256"] for e in state["inventory_links"])})
        for ecu in inv["ecus"]:
            address=ecu["address"]
            for category,row in ecu["faults"].items():
                if row["status"] not in ("ok","not_applicable_protocol"):
                    step(1,"coverage","Fehlerstatus separat klären",ecu=address,category=category,status=row["status"])
            for f in ecu["findings"]:
                prior=[]
                if repair_folder is not None:
                    r=repair_learning.find(repair_folder,vehicle["id"],f["code"])
                    prior=[{"saved_review_sha256":x["saved_review_sha256"],"status":x["status"],"originals_rechecked":False} for x in r["matches"] if x.get("ecu")==address]
                findings.append({"ecu":address,**f,"previous_repair_candidates":prior})
                for action in f["checks"]:step(2,"manual_check",action,ecu=address,code=f["code"])
        if inv["measurement_plan"]["selected"]:step(2,"measurement_selection","Unterstützte Messparameter im passenden Betriebszustand prüfen",pids=inv["measurement_plan"]["selected"])
    else:step(1,"coverage","Passende Diagnoseaufzeichnung auswählen; Fehlerstatus ist unbekannt")
    if not isinstance(measurement_paths,(tuple,list)) or len(measurement_paths)>16:raise ValueError("Select up to sixteen measurement files")
    for p in measurement_paths:
        r=function_registry.measurement_evidence(p);sha=r["sha256"]
        if sha in seen:continue
        seen.add(sha)
        linked=next((x for x in state["measurement_links"] if x["sha256"]==sha),None)
        evidence.append({"kind":"electrical_measurement","sha256":sha,"linked_to_case":linked is not None,"measurement":r["analysis"],"conditions":linked["note"] if linked else None,"calibration_independently_verified":False})
        if not linked:step(1,"evidence_link","Messaufbau und Zuordnung zur Werkstattakte dokumentieren",sha256=sha)
        elif r["analysis"]["kind"]=="simulation":step(1,"simulation","Simulierte Messung nicht als Fahrzeugbefund verwenden",sha256=sha)
    for link in state["inventory_links"]:
        if link["sha256"] not in seen:step(1,"missing_evidence","Verknüpfte Diagnoseaufzeichnung erneut bereitstellen",sha256=link["sha256"])
    for link in state["measurement_links"]:
        if link["sha256"] not in seen:step(1,"missing_evidence","Verknüpften Messbeleg erneut bereitstellen",sha256=link["sha256"])
    for s in state["steps"]:
        if s["status"] in ("pending","inconclusive"):step(2,"case_step",s["action"],step_id=s["id"],conditions=s.get("conditions",[]))
    variant=None
    if ddt_paths:
        if not routes["project"]:raise ValueError("No exact local project")
        # OBD addresses cannot be treated as DDT logical ECU addresses.
        variant=variant_plan.build(ddt_paths,routes["project"])
    step(3,"qualification","Exakte ECU-Variante und Lesedefinitionen prüfen; reale Tests nur gesondert starten")
    step(4,"repeat","Nach dokumentierter Arbeit unter vergleichbaren Bedingungen erneut prüfen")
    return {"schema":"jodiag.workshop_flow.v1","vehicle":routes,"case_id":case["case_id"],"complaint":case["complaint"],"case_status":state,"evidence":evidence,"standard_obd":inv,"oem_recordings":oem,"historical_systems":historical,"findings":findings,"variant_plan":variant,
            "next_steps":sorted(checks,key=lambda s:s["priority"]),"repair_verified":False,"vehicle_requests_sent":0,"automatic_execution":False,
            "note":"Keine automatischen Ursachenschlüsse. Messwerte und historische Reparaturkandidaten bleiben unabhängige, manuell zu prüfende Belege."}

def attach_selected(case,*,inventory_path=None,oem_paths=(),measurement_paths=(),note,confirmed=False):
    """Build a new case revision, never mutate source files or overwrite a case."""
    if confirmed is not True:raise ValueError("Confirm source association")
    workshop.validate(case)
    out=case;seen={e.get("sha256") for e in case["events"]}
    for p,fmt in ([(inventory_path,"obd_inventory")] if inventory_path else [])+[(p,"oem_recording") for p in oem_paths]+[(p,"measurement") for p in measurement_paths]:
        path=Path(p)
        if path.is_symlink() or path.stat().st_size>16*1024*1024:raise ValueError("Invalid evidence")
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if sha in seen:continue
        out=workshop.attach_measurement(out,p,note,confirmed=True) if fmt=="measurement" else workshop.attach_inventory(out,p,fmt,note,confirmed=True)
        if out["events"][-1]["sha256"]!=sha:raise ValueError("Evidence changed during attachment")
        seen.add(sha)
    return out
