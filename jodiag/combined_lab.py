"""Cross-test dynamic vehicle models against simulated serial adapter traits."""
from .virtual_vehicle import VirtualTransport, MODELS, run

TRAITS={"bytewise":(1,False),"echo_fragmented":(3,True),"full_chunk":(64,False)}

class CombinedTransport(VirtualTransport):
    def __init__(self,model,chunk,echo):
        super().__init__(model)
        self.chunk=chunk
        self.echo=echo

    def write(self,data):
        n=super().write(data)
        if self.echo and not self.disconnected:
            self.buffer=data+self.buffer
        return n

    def read(self,n):
        if self.disconnected:raise OSError("Simulated disconnect")
        n=min(n,self.chunk)
        result,self.buffer=self.buffer[:n],self.buffer[n:]
        return result

def run_all():
    results=[]
    for name in MODELS:
        for trait,(chunk,echo) in TRAITS.items():
            r=run(name,transport_factory=lambda model:CombinedTransport(model,chunk,echo))
            r["scenario"]="combined_"+name+"_"+trait
            r["adapter_trait"]=trait
            results.append(r)
    return results
