"""Synthetic manufacturer replay, EV and RDKS scenarios."""
from . import oem_recordings as o,ev_workshop as ev
from .kwp_lab import frame

def tx(transport="can_normal"):
    if transport=="can_normal":
        return {"protocol":"uds","transport":transport,"request":"19 02 08","response_id":"7E8","frames":[{"id":"7E8","data":"07 59 02 FF 12 34 56 08"}]}
    if transport=="can_extended":
        return {"protocol":"uds","transport":transport,"request":"22 F1 90","response_id":"18DAF110","address_byte":"F1","frames":[{"id":"18DAF110","data":"F1 10 08 62 F1 90 41 42"},{"id":"18DAF110","data":"F1 21 43 44 45"}]}
    return {"protocol":"kwp","transport":"kwp_short","request":"21 01","response_id":"7A","frame":frame("61 01 12 34",ecu=0x7a)}

def bundle(transactions):
    return {"schema":"jodiag.oem_recording.v1","kind":"simulation","scope":"synthetic","transactions":transactions}

def battery():
    return {"schema":"jodiag.ev.v1","kind":"simulation","source":"synthetic","vehicle_variant":"synthetic","current_sign":"positive_charge","power_sign":"positive_charge","expected_cells":3,"samples":[
        {"time_s":0,"cells_v":{"1":3.6,"2":3.7,"3":3.7},"charge_power_kw":12},
        {"time_s":30,"cells_v":{"1":3.6,"2":3.7,"3":3.7},"charge_power_kw":-12},
        {"time_s":60,"cells_v":{"1":3.5,"2":3.7},"charge_power_kw":-12},
        {"time_s":120,"charge_power_kw":12}]}

def run_all():
    rows=[]
    def add(name,passed):rows.append({"scenario":"oem_workshop_"+name,"kind":"simulation","hardware_access":False,"passed":bool(passed)})
    for transport in ("can_normal","can_extended","kwp_short"):
        t=tx(transport);r=o.analyze(bundle([t]))["transactions"][0]["decoded"]
        add(transport,r["status"]=="ok" and not r["identity_verified"])
    t=tx("can_extended");t["frames"][1]["data"]="F2 21 43 44 45"
    try:o.analyze(bundle([t]));valid=False
    except ValueError:valid=True
    add("wrong_extended_address",valid)
    t=tx();t["request"]="19 01 08";t["frames"]=[{"id":"7E8","data":"06 59 01 FF 01 00 02"}]
    add("uds_count",o.analyze(bundle([t]))["transactions"][0]["decoded"]["dtc_count"]==2)
    r=ev.analyze(battery());add("ev_complete_cells",r["complete_cell_snapshots"]==2 and r["max_complete_delta_mv"]==100)
    add("ev_gap_and_sign",abs(r["energy"]["charge_kwh"]-0.025)<1e-8 and abs(r["energy"]["discharge_kwh"]-0.125)<1e-8 and r["energy"]["skipped_intervals"]==1)
    return rows
