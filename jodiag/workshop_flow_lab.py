"""Integrated synthetic workshop scenarios, independent of private data."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from . import workshop_flow as flow,workshop,obd_extended,obd_status_lab,simulator,oem_workshop_lab

VEHICLE={"id":"demo","name":"Synthetic Clio","kind":"car","confidence":"unconfirmed","project":"x65","backends":["obd_generic","ddt_kwp"],"vin":"VF1ABCDEF12345678"}

def run_all():
    rows=[]
    def add(name,passed):rows.append({"scenario":"workshop_flow_"+name,"kind":"simulation","hardware_access":False,"passed":bool(passed)})
    with TemporaryDirectory() as td:
        root=Path(td);case=workshop.create(VEHICLE,"Synthetic test",["electrical"])
        r=flow.identified({"status":"vin_read","vin":VEHICLE["vin"]},[VEHICLE],{},root)
        add("identity_and_route",r["status"]=="local_match" and len(r["route"]["routes"])==2 and not r["automatic_execution"])
        r=flow.identified({"status":"vin_read","vin":VEHICLE["vin"]},[VEHICLE],{"VF1ABCDEF12345679":["demo"]},root)
        add("identity_conflict",r["status"]=="local_registry_conflict" and r["route"] is None)
        m=root/"measurement.json";m.write_text(json.dumps({"schema":"jodiag.measure.v1","kind":"simulation","source":"synthetic","calibration_status":"not_applicable","channels":{"voltage":"V"},"samples":[{"time_s":0,"voltage":12}]}))
        case=workshop.attach_measurement(case,m,"Synthetic only",confirmed=True)
        o=root/"oem.json";o.write_text(json.dumps(oem_workshop_lab.bundle([oem_workshop_lab.tx(),oem_workshop_lab.tx("kwp_short")])))
        r=flow.build(VEHICLE,case,root,measurement_paths=[m],oem_paths=[o],confirmed=True)
        add("mixed_systems_and_measurement",len(r["oem_recordings"][0]["transactions"])==2 and any(e["kind"]=="electrical_measurement" and e["linked_to_case"] for e in r["evidence"]) and not r["repair_verified"])
        add("simulation_separation",sum(s["kind"]=="simulation" for s in r["next_steps"])==2)
        r=flow.build(VEHICLE,case,root,confirmed=True)
        add("missing_evidence",any(s["kind"]=="missing_evidence" for s in r["next_steps"]))
        try:flow.build(VEHICLE,case,root,confirmed=False);valid=False
        except ValueError:valid=True
        add("association_guard",valid)
    return rows
