"""Private opt-in FIN associations. No cloud requests or modification of fleet files."""
import json
import os
from pathlib import Path
import tempfile
from .auto_vehicle import valid_vin
from .fleet import default_path
import re

def path():return default_path().parent/"vin-links.json"

def load(p=None):
    p=Path(p) if p is not None else path()
    if not p.exists():return {}
    if p.stat().st_size>1024*1024:raise ValueError("FIN-Zuordnung zu groß")
    d=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(d,dict) or len(d)>1000:raise ValueError("Ungültige FIN-Zuordnung")
    for vin,ids in d.items():
        if not valid_vin(vin) or not isinstance(ids,list) or len(ids)!=1 or not isinstance(ids[0],str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",ids[0]):raise ValueError("Ungültige FIN-Zuordnung")
    return d

def link(vin,vehicle_id,*,confirmed=False,p=None):
    if confirmed is not True:raise ValueError("FIN-Zuordnung bestätigen")
    if not valid_vin(vin) or not isinstance(vehicle_id,str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",vehicle_id):raise ValueError("Ungültige FIN/Fahrzeug-ID")
    p=Path(p) if p is not None else path();d=load(p)
    if vin in d and d[vin]!=[vehicle_id] or any(vehicle_id in ids and key!=vin for key,ids in d.items()):
        raise ValueError("Widersprüchliche FIN-Zuordnung; bestehende Verknüpfung manuell prüfen")
    d[vin]=[vehicle_id]
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".vin-links-",dir=p.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(d,f,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return d
