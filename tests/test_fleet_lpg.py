import json,tempfile,unittest
from pathlib import Path
from jodiag.fleet import validate,describe,load_fleet
from jodiag.lpg import load_csv,summarize

def fixture():
    return {"schema":"jodiag.fleet.v1","vehicles":[{"id":"demo","kind":"car","name":"Example","confidence":"partial","year":None,"backends":["lpg_vendor"]}]}
class FleetTests(unittest.TestCase):
    def test_unknown_year(self):
        r=validate(fixture())[0];self.assertIsNone(r["year"]);self.assertFalse(describe(r)["automatic_vehicle_access"])
    def test_duplicate(self):
        d=fixture();d["vehicles"]*=2
        with self.assertRaises(ValueError):validate(d)
    def test_backend(self):
        d=fixture();d["vehicles"][0]["backends"]=["unknown"]
        with self.assertRaises(ValueError):validate(d)
    def test_local_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fleet.json";p.write_text(json.dumps(fixture()))
            self.assertEqual(len(load_fleet(p)),1)
class LpgTests(unittest.TestCase):
    def parse(self,text):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log.csv";p.write_text(text)
            return load_csv(p)
    def test_modes(self):
        r=self.parse("time_s,fuel_mode,rpm,gas_pressure_differential_kpa\n0,petrol,800,\n1,lpg,810,100\n2,lpg,820,110\n")
        s=summarize(r)
        self.assertEqual(s["by_fuel_mode"]["lpg"]["channels"]["gas_pressure_differential_kpa"]["median"],105)
        self.assertNotIn("gas_pressure_differential_kpa",s["by_fuel_mode"]["petrol"]["channels"])
    def test_pressure_reference(self):
        with self.assertRaises(ValueError):self.parse("time_s,fuel_mode,pressure\n0,lpg,1\n")
    def test_nonfinite(self):
        with self.assertRaises(ValueError):self.parse("time_s,fuel_mode,rpm\n0,lpg,nan\n")
    def test_time_order(self):
        with self.assertRaises(ValueError):self.parse("time_s,fuel_mode\n2,lpg\n1,petrol\n")
    def test_unknown_mode(self):
        with self.assertRaises(ValueError):self.parse("time_s,fuel_mode\n0,other\n")
    def test_negative_differential_allowed(self):
        r=self.parse("time_s,fuel_mode,gas_pressure_differential_kpa\n0,lpg,-1\n")
        self.assertEqual(r[0]["gas_pressure_differential_kpa"],-1)
