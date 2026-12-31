"""Manual time-reference comparison of recorded OBD and external measurement data.
No interpolation, automatic synchronization, hardware access or calibration claim.
"""
import math
from .telemetry import Series,obd_series
from .measure_import import validate,series

def _finite_anchor(value):
    try:
        return type(value) in (int,float) and math.isfinite(value)
    except OverflowError:
        return False

def prepare(transactions,measurement,*,obd_kind,obd_anchor_s,measure_anchor_s,anchor_note,confirmed=False,second_anchor=None):
    if confirmed is not True:raise ValueError("Confirm shared event and source association")
    if obd_kind not in ("recorded","simulation"):raise ValueError("Explicit OBD provenance required")
    data=validate(measurement)
    if obd_kind!=data["kind"]:raise ValueError("Do not mix simulation and recorded measurements")
    if not isinstance(anchor_note,str) or not anchor_note.strip() or len(anchor_note)>500:raise ValueError("Describe shared timing event")
    if any(not _finite_anchor(x) or x<0 for x in (obd_anchor_s,measure_anchor_s)):
        raise ValueError("Invalid manual time anchor")
    a=obd_series(transactions);b=series(data)
    if not a or any(s.axis!="Zeit seit Sitzungsbeginn [s]" for s in a):raise ValueError("Timed OBD recording required")
    if sum(len(s.points) for s in a+b)>100000:raise ValueError("Select smaller recordings for interactive comparison")
    def bounds(channels):
        x=[t for s in channels for t,_ in s.points]
        return min(x),max(x)
    al,ah=bounds(a);bl,bh=bounds(b)
    if not al<=obd_anchor_s<=ah or not bl<=measure_anchor_s<=bh:raise ValueError("Anchor outside recorded interval")
    scale=1.0;alignment="manual_single_event"
    if second_anchor is not None:
        if not isinstance(second_anchor,(list,tuple)) or len(second_anchor)!=2 or any(not _finite_anchor(x) for x in second_anchor):
            raise ValueError("Invalid second event")
        a2,b2=second_anchor
        if not obd_anchor_s<a2<=ah or not measure_anchor_s<b2<=bh:
            raise ValueError("Second event must follow first and be inside both recordings")
        scale=(a2-obd_anchor_s)/(b2-measure_anchor_s)
        if not math.isfinite(scale) or not .95<=scale<=1.05:raise ValueError("Time scale differs by more than 5%; recheck event association")
        alignment="manual_two_events"
    shift=obd_anchor_s-scale*measure_anchor_s
    lo=max(al,bl*scale+shift);hi=min(ah,bh*scale+shift)
    if hi<lo:raise ValueError("No overlapping time interval")
    axis="Manuell zugeordnete Zeit [s]; keine Synchronisationsgarantie"
    combined=[Series("OBD / "+s.label,s.unit,axis,s.points) for s in a]+[
        Series("Messgerät / "+s.label,s.unit,axis,tuple((x*scale+shift,y) for x,y in s.points)) for s in b]
    if not math.isfinite(shift) or not math.isfinite(lo) or not math.isfinite(hi):
        raise ValueError("Non-finite time alignment")
    if any(not math.isfinite(x) for s in combined for x,y in s.points):
        raise ValueError("Non-finite aligned time")
    metadata={"kind":obd_kind,"measurement_source":data["source"],"calibration_status":data["calibration_status"],
              "alignment":alignment,"obd_anchor_s":obd_anchor_s,"measure_anchor_s":measure_anchor_s,
              "anchor_note":anchor_note.strip(),"offset_s":shift,"time_scale":scale,"second_anchor":list(second_anchor) if second_anchor is not None else None,"overlap_s":[lo,hi],
              "clock_drift_verified":False,"synchronization_verified":False,
              "note":"Original values retained; time axis transformed manually. Two events estimate linear clock difference, not verified clock drift. No interpolation or hardware qualification."}
    return combined,metadata
