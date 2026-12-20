import json
from pathlib import Path
import tempfile
import unittest
from jodiag import ecu_catalog as c

META={"scope":"synthetic_phase1","origin":"https://example.invalid/data","revision":"synthetic","license_note":"synthetic fixture"}
class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def test_canze_and_exact_pair(self):
        p=self.root/"ecus.csv"
        p.write_text("# header\nSynthetic,1,V,772,752,ECU,-,,50c0,0\nVirtual,2,V,800,800,VFC,-,,50c0,0\nPlaceholder,3,V,0,0,-,-,,50c0,0\n")
        r=c.canze(p,**META)
        self.assertEqual(len(r["entries"]),1);self.assertEqual(r["skipped"]["placeholder_or_virtual"],2)
        obs=[{"transport":"can","request":"752","response":"772","count":2},{"transport":"can","request":"752","response":"773","count":1}]
        comp=c.compare([r,r],obs,scope=META["scope"],observation_kind="simulation")
        self.assertEqual(comp["counts"],{"named_candidate":1,"unmapped":1});self.assertEqual(len(comp["sources"]),1)
        self.assertFalse(comp["live_scan_authorized"])
        with self.assertRaises(ValueError):c.compare([r],obs,scope="other",observation_kind="simulation")
    def test_obdb_metadata_filters(self):
        p=self.root/"default.json"
        def entry(hdr,rax,cmd):return {"hdr":hdr,"rax":rax,"cmd":cmd,"signals":[{"id":"TEST","fmt":{"len":8}}]}
        p.write_text(json.dumps({"commands":[entry("752","772",{"22":"1234"}),entry("DADB","DB",{"21":"81"}),entry("752",None,{"21":"81"}),entry("752","772",{"2E":"1234"})]}))
        r=c.obdb(p,**META)
        self.assertEqual(len(r["entries"]),1);self.assertEqual(r["entries"][0]["signal_ids"],["TEST"])
        self.assertEqual(r["skipped"]["unresolved_or_special_address"],2)
        self.assertEqual(r["skipped"]["non_read_or_unsupported_selector"],1)
        self.assertFalse(r["entries"][0]["scaling_verified"])
    def test_scn_and_conflict(self):
        report={"schema":"jodiag.icarsoft_scn.v1","record_sequence_complete":True,"record_boundary_complete":True,
                "address_pairs":[{"transport_candidate":"kwp_short_frame","request":"01","response":"01","count":5}]}
        obs=c.observed_scn(report);self.assertEqual(obs[0]["transport"],"kwp")
        with self.assertRaises(ValueError):c.observed_scn({**report,"record_boundary_complete":False})
        cats=[]
        for i,name in enumerate(("A","B")):
            cats.append({"schema":c.SCHEMA,"source":{"kind":"local_ddt_index","scope":META["scope"],"sha256":str(i)},
                         "entries":[{"transport":"kwp","request":"01","response":"01","name":name}]})
        r=c.compare(cats,obs,scope=META["scope"],observation_kind="external_scn_report")
        self.assertEqual(r["counts"],{"conflicting_names":1})
        with self.assertRaises(ValueError):c.compare(cats,obs+obs,scope=META["scope"],observation_kind="simulation")
    def test_ddt_logical_address(self):
        p=self.root/"eculist.xml"
        p.write_text('<EcuList><Function Name="Synthetic KWP" Address="1"><Target href="a.xml"><Projects><x65/></Projects><Protocol>KWP2000</Protocol></Target></Function><Function Name="Other CAN" Address="2"><Target href="b.xml"><Projects><x65/></Projects><Protocol>CAN</Protocol></Target></Function></EcuList>')
        r=c.ddt([p,p],"x65",**META)
        self.assertEqual(len(r["entries"]),1)
        self.assertEqual(r["entries"][0]["request"],"01")
        self.assertEqual(r["entries"][0]["candidate_count"],1)
    def test_pinned_reference_rejects_changed_file(self):
        p=self.root/"other.csv"
        p.write_text("Synthetic,1,V,772,752,ECU,-,,50c0,0\n")
        refs=c.references()
        ids={r["id"] for r in refs}
        self.assertEqual(len(ids),len(refs))
        self.assertTrue({"canze_zoe_phase1","obdb_zoe_default","obdb_sae_j1979","obdb_bmw_3_series_default","obdb_ford_fiesta_default","obdb_volkswagen_golf_default"}<=ids)
        self.assertTrue(all(len(r["sha256"])==64 and r["revision"] in r["origin"] for r in refs))
        with self.assertRaises(ValueError):c.load_reference(p,"canze_zoe_phase1")
        with self.assertRaises(ValueError):c.load_reference(p,"unknown")
