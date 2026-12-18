import json
import tempfile
import unittest
from pathlib import Path
from jodiag.renault import inventory
from jodiag.rdks_archive import load,analyze,series
from jodiag.lpg_mapping import convert
from jodiag.telemetry import segments

class SpecializedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_ddt_project(self):
        p=self.root/"eculist.xml"
        p.write_text('<ecus><Function Name="Battery"><Target href="demo.xml"><Protocol>CAN</Protocol><Projects><X10/></Projects><AutoIdents><AutoIdent/></AutoIdents></Target><Target href="other.xml"><Projects><x65/></Projects></Target></Function></ecus>')
        r=inventory([p],"x10")
        self.assertEqual(r["sources"][0]["candidate_count"],1)
        self.assertEqual(r["sources"][0]["groups"]["Battery"][0]["identifier_count"],1)
        self.assertFalse(r["vehicle_connection"])
        self.assertEqual(inventory([p],"unknown")["sources"][0]["candidate_count"],0)
        with self.assertRaises(ValueError):inventory([p],"")

    def test_archive_events_and_reset(self):
        rows=[{"observed_at":"2026-01-01T00:00:00+00:00","kind":"status_snapshot","data":{"rx_decoded_total":10,"uptime_seconds":30}},
              {"observed_at":"2026-01-01T00:00:01+00:00","kind":"collector_warning","data":{"error":"simulated"}},
              {"observed_at":"2026-01-01T00:00:02+00:00","kind":"status_snapshot","data":{"rx_decoded_total":1,"uptime_seconds":2}}]
        p=self.root/"events.jsonl";p.write_text("\n".join(map(json.dumps,rows)))
        a,s=analyze(load(p))
        self.assertEqual(a["records"],3)
        self.assertEqual(a["uptime_decreases"],1)
        self.assertEqual(a["sensors"],{})
        self.assertEqual(len(segments(series(s)[0])),2)

    def test_decoded_and_unknown_model(self):
        a,_=analyze([{"decoded_json":{"model":"Renault-0435R","id":"AABBCC","pressure_kPa":220,"temperature_C":20,"rssi":-70}},
                     {"decoded_json":{"model":"other"}},{"decoded_json":{"model":"Renault-0435R"}}])
        self.assertEqual(a["sensors"]["AABBCC"]["samples"],1)
        self.assertIsNone(a["sensors"]["AABBCC"]["position"])
        self.assertEqual(a["invalid_decoded_samples"],1)
        self.assertEqual(a["decoded_models"]["other"],1)

    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            analyze([{"observed_at":"2026-01-01T00:00:00","kind":"status_snapshot","data":{}}])

    def mapping(self):
        return {"schema":"jodiag.lpg.mapping.v1","delimiter":";","decimal":",",
                "columns":{"time_s":{"column":"t","unit":"ms"},"fuel_mode":{"column":"mode"},
                           "gas_pressure_differential_kpa":{"column":"p","unit":"bar differential"}},
                "fuel_modes":{"B":"petrol","G":"lpg"}}

    def csv(self,text):
        p=self.root/"gas.csv";p.write_text(text);return p

    def test_lpg_mapping(self):
        r=convert(self.csv("t;mode;p\n0;B;\n1000;G;1,25\n"),self.mapping())
        self.assertNotIn("gas_pressure_differential_kpa",r[0])
        self.assertEqual(r[1]["time_s"],1)
        self.assertEqual(r[1]["gas_pressure_differential_kpa"],125)

    def test_pressure_reference_rejected(self):
        m=self.mapping();m["columns"]["gas_pressure_differential_kpa"]["unit"]="bar absolute"
        with self.assertRaises(ValueError):convert(self.csv("t;mode;p\n0;G;1,0\n"),m)

    def test_unknown_mode_and_bad_time(self):
        for text in ("t;mode;p\n0;X;1\n","t;mode;p\n2;G;1\n1;G;1\n","t;mode;p\n0;G;nan\n"):
            with self.assertRaises(ValueError):convert(self.csv(text),self.mapping())

    def test_missing_and_duplicate_columns(self):
        for text in ("t;mode\n0;G\n","t;mode;p;p\n0;G;1;2\n"):
            with self.assertRaises(ValueError):convert(self.csv(text),self.mapping())
