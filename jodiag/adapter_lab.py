"""Synthetic adapter traits, using actual adapter probe parser; no physical access."""
from .simulator import SimTransport,BASE
from .elm_probe import probe

PROFILES={
    "fragmented":({"ATI":"ATI\rELM simulated","STDI":"?","VTVERS":"?","ATRV":"12.4V"},3,"ok"),
    "single_byte":({"ATI":"ELM simulated","STDI":"SIM","VTVERS":"1.0","ATRV":"11.9V"},1,"ok"),
    "no_voltage":({"ATI":"ELM simulated","STDI":"?","VTVERS":"?","ATRV":"--.-V"},64,"ok"),
    "malformed_voltage":({"ATI":"ELM simulated","STDI":"?","VTVERS":"?","ATRV":"unknown"},64,"ValueError"),
    "oversized":({"ATI":"A"*5000},64,"ValueError"),
    "disconnect_probe":({"ATI":None},64,"OSError"),
}
class Adapter(SimTransport):
    def __init__(self,replies,chunk):
        super().__init__(replies);self.chunk=chunk
    def read(self,n):
        if self.disconnected:raise OSError("Simulated disconnect")
        result,self.buffer=self.buffer[:min(n,self.chunk)],self.buffer[min(n,self.chunk):]
        return result

def run(name):
    replies,chunk,expected=PROFILES[name]
    t=Adapter(replies,chunk);info=None
    try:
        with t:info=probe(t)
        outcome="ok"
    except (ValueError,OSError) as exc:outcome=type(exc).__name__
    from .elm_probe import COMMANDS
    passed=outcome==expected and t.closed and t.commands==list(COMMANDS)[:len(t.commands)]
    if name=="no_voltage":passed=passed and info["voltage_v"] is None
    if name=="single_byte":passed=passed and info["voltage_v"]==11.9
    return {"scenario":"adapter_"+name,"kind":"simulation","hardware_access":False,"passed":passed,
            "expected":expected,"actual":outcome,"commands":t.commands,"adapter_info":info}
def run_all():return [run(name) for name in PROFILES]
