import unittest
from jodiag.elm_probe import probe,query,COMMANDS
class Fake:
    def __init__(self,responses):
        self.responses=responses;self.writes=[];self.buffer=b""
    def reset_input_buffer(self):self.buffer=b""
    def write(self,data):
        self.writes.append(data)
        self.buffer=self.responses.get(data.decode().strip(),b"")
        return len(data)
    def read(self,n):
        b,self.buffer=self.buffer[:3],self.buffer[3:]
        return b
class ProbeTests(unittest.TestCase):
    def fixture(self):
        return Fake({"ATI":b"ATI\rELM327 v2.3\r>","STDI":b"vLinker FS r2\r>",
                     "VTVERS":b"MIC3322 V2.3.04\r>","ATRV":b"ATRV\r11.9V\r>"})
    def test_adapter_only(self):
        f=self.fixture();r=probe(f)
        self.assertEqual(r["voltage_v"],11.9)
        self.assertEqual(r["vehicle_requests_sent"],0)
        self.assertEqual(f.writes,[(c+"\r").encode() for c in COMMANDS])
    def test_no_vehicle_voltage(self):
        f=self.fixture();f.responses["ATRV"]=b"--.-V\r>"
        self.assertIsNone(probe(f)["voltage_v"])
    def test_unknown_command(self):
        f=self.fixture()
        for c in ("0100","ATSP0","ATZ","ATI\r04","04"):
            with self.assertRaises(ValueError):query(f,c)
        self.assertEqual(f.writes,[])
    def test_timeout(self):
        f=Fake({}); ticks=iter([0,0.1,0.2,0.3])
        with self.assertRaises(TimeoutError):query(f,"ATI",timeout=.2,clock=lambda:next(ticks))
    def test_oversized(self):
        with self.assertRaises(ValueError):query(Fake({"ATI":b"A"*5000+b">"}),"ATI")
    def test_bad_voltage(self):
        f=self.fixture();f.responses["ATRV"]=b"garbage\r>"
        with self.assertRaises(ValueError):probe(f)
