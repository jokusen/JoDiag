"""Manual time-reference comparison of recorded OBD and external measurement data.
No interpolation, automatic synchronization, hardware access or calibration claim.
"""
import math
from .telemetry import Series,obd_series
from .measure_import import validate,series

def prepare(transactions,measurement,*,obd_kind,obd_anchor_s,measure_anchor_s,anchor_note,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm shared event and source association")
    if obd_kind not in ("recorded","simulation"):raise ValueError("Explicit OBD provenance required")
    data=validate(measurement)
    if obd_kind!=data["kind"]:raise ValueError("Do not mix simulation and recorded measurements")
    if not isinstance(anchor_note,str) or not anchor_note.strip() or len(anchor_note)>500:raise ValueError("Describe shared timing event")
    if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in (obd_anchor_s,measure_anchor_s)):
        raise ValueError("Invalid manual time anchor")
    a=obd_series(transactions);b=series(data)
    if not a or any(s.axis!="Zeit seit Sitzungsbeginn [s]" for s in a):raise ValueError("Timed OBD recording required")
    if sum(len(s.points) for s in a+b)>100000:raise ValueError("Select smaller recordings for interactive comparison")
    def bounds(channels):
        x=[t for s in channels for t,_ in s.points]
        return min(x),max(x)
    al,ah=bounds(a);bl,bh=bounds(b)
    if not al<=obd_anchor_s<=ah or not bl<=measure_anchor_s<=bh:raise ValueError("Anchor outside recorded interval")
    shift=obd_anchor_s-measure_anchor_s
    lo=max(al,bl+shift);hi=min(ah,bh+shift)
    if hi<lo:raise ValueError("No overlapping time interval")
    axis="Manuell zugeordnete Zeit [s]; keine Synchronisationsgarantie"
    combined=[Series("OBD / "+s.label,s.unit,axis,s.points) for s in a]+[
        Series("Messgerät / "+s.label,s.unit,axis,tuple((x+shift,y) for x,y in s.points)) for s in b]
    metadata={"kind":obd_kind,"measurement_source":data["source"],"calibration_status":data["calibration_status"],
              "alignment":"manual_single_event","obd_anchor_s":obd_anchor_s,"measure_anchor_s":measure_anchor_s,
              "anchor_note":anchor_note.strip(),"offset_s":shift,"overlap_s":[lo,hi],
              "clock_drift_verified":False,"synchronization_verified":False,
              "note":"Original samples retained. No interpolation or direct numerical equivalence. Hardware not qualified."}
    return combined,metadata
