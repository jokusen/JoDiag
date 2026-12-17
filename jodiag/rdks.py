"""Read-only import of already decoded JoRDKS samples, without assigning wheels."""
import math
import re
def sample(row):
    d=row.get("decoded_json",row)
    if not isinstance(d,dict) or d.get("model")!="Renault-0435R":
        raise ValueError("Unsupported decoded record")
    sensor=d.get("id","")
    if not isinstance(sensor,str) or not re.fullmatch(r"[0-9a-fA-F]{6}",sensor):
        raise ValueError("Invalid sensor identifier")
    values={}
    for k in ("pressure_kPa","temperature_C","rssi"):
        v=d.get(k)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):
            raise ValueError("Invalid numeric sample")
        values[k]=v
    if values["pressure_kPa"]<0:
        raise ValueError("Invalid pressure")
    return {"id":sensor.upper(),**values,"position":None,"source":"JoRDKS decoded record; RF integrity not independently checked"}
