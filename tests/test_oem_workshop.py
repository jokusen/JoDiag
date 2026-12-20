import json,tempfile,unittest
from pathlib import Path
from jodiag import oem_recordings as o,ev_workshop as ev,rdks_history as rd,variant_plan as v,oem_workshop_lab as lab,obdb_decode

class OEMWorkshopTests(unittest.TestCase):
    def test_quality_scenarios(self):
        self.assertTrue(all(x["passed"] for x in lab.run_all()))
    def test_uds_supported_and_guards(self):
        t=lab.tx();t["request"]="19 0A";t["frames"][0]["data"]="07 59 0A FF 12 34 56 00"
        r=o.analyze(lab.bundle([t]))["transactions"][0]["decoded"];self.assertIsNone(r["records"][0]["matches_requested_supported_mask"])
        t["request"]="14 FF FF"
        with self.assertRaises(ValueError):o.analyze(lab.bundle([t]))
        t=lab.tx("kwp_short");t["frame"]=t["frame"][:-2]+"00"
        with self.assertRaises(ValueError):o.analyze(lab.bundle([t]))
    def test_automatic_decode_exact_scope_and_address(self):
        t=lab.tx();t.update(request="22 F1 90",request_id="7E0",frames=[{"id":"7E8","data":"05 62 F1 90 00 64"}])
        f=obdb_decode.normalize({"id":"S","fmt":{"len":16,"unit":"V","div":10,"max":100}})
        profile={"schema":"jodiag.obdb_signals.v1","source":{"scope":"synthetic"},"commands":[{"request":"7E0","response":"7E8","selector":"22F190","fields":[f],"source_filter_metadata":{}}]}
        r=o.analyze(lab.bundle([t]),profile);self.assertEqual(r["transactions"][0]["signals"]["values"][0]["value"],10)
        t["request_id"]="7E1";self.assertEqual(o.analyze(lab.bundle([t]),profile)["transactions"][0]["definition_status"],"missing")
        profile["source"]["scope"]="other"
        with self.assertRaises(ValueError):o.analyze(lab.bundle([t]),profile)
    def test_ev_unknown_sign_and_missing_cells(self):
        d=lab.battery();d["power_sign"]="unknown";r=ev.analyze(d)
        self.assertIsNone(r["energy"]["charge_kwh"]);self.assertEqual(r["complete_cell_snapshots"],2);self.assertFalse(r["hv_safe_verified"])
        d["power_sign"]="positive_discharge";r=ev.analyze(d);self.assertAlmostEqual(r["energy"]["charge_kwh"],.125)
    def test_rdks_history_mapping(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"r.jsonl";sample={"model":"Renault-0435R","id":"123ABC","pressure_kPa":220,"temperature_C":20,"rssi":-50}
            event={"kind":"rx_snapshot","observed_at":"2026-01-01T10:00:00+00:00","data":{"receiver":{"tpms_messages":[sample]}}}
            p.write_text("\n".join(json.dumps(x) for x in [event,event,sample]))
            report=rd.history([p,p]);s=report["sensors"][0]
            self.assertEqual((s["ring_appearances"],s["standalone_samples"]),(2,1))
            self.assertEqual(len(report["source_hashes"]),1)
            for m in ({"VL":"123ABC","VR":"123ABC"},{"VL":"FFFFFF"}):
                with self.assertRaises(ValueError):rd.mapping(report,"test","winter",m,confirmed=True,note="fixture")
            with self.assertRaises(ValueError):rd.mapping(report,"test","winter",{"VL":"123ABC"})
            record=rd.mapping(report,"test","winter",{"VL":"123ABC"},confirmed=True,note="fixture")
            self.assertFalse(record["complete"]);self.assertFalse(record["vehicle_programming_performed"])
            out=Path(td)/"map.json";rd.save(out,record)
            with self.assertRaises(FileExistsError):rd.save(out,record)
    def test_variant_review(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"eculist.xml";p.write_text('<Ecus><Function Name="ABS" Address="1"><Target href="a.xml"><Protocol>KWP2000</Protocol><Projects><x65/></Projects></Target></Function></Ecus>')
            r=v.build([p],"x65",observed=["01","7A"]);self.assertEqual(r["candidates"][0]["status"],"identity_review_required");self.assertEqual(r["unmapped_observed_addresses"],["7A"]);self.assertFalse(r["automatic_execution"])
            self.assertFalse(v.build([p],"x10")["candidates"])
