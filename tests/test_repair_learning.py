import tempfile,unittest
from pathlib import Path
from jodiag import repair_learning as l,workshop,reports,fault_reasoning
from test_workshop import V
class LearningTests(unittest.TestCase):
    def test_scoped_repeat(self):
        with tempfile.TemporaryDirectory() as td:
            a,b=Path(td)/"a.json",Path(td)/"b.json"
            def write(p,codes,when):
                r=reports.build(V,[{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":codes}]}],"live_recording")
                r["created_utc"]=when;reports.save(p,r)
            write(a,["P0171"],"2026-01-01T00:00:00+00:00")
            write(b,[],"2026-01-02T00:00:00+00:00")
            c=workshop.attach(workshop.create(V,"Synthetic"),a,"before","synthetic")
            c=workshop.repair(c,"Synthetic work")
            c=workshop.attach(c,b,"after","synthetic")
            args=dict(ecu="7E8",code="P0171",conditions_note="synthetic",observed_outcome="resolved",confirmed=True)
            r=l.review(c,a,b,**args)
            self.assertEqual(r["status"],"candidate_repeat_support")
            self.assertFalse(r["repair_verified"])
            store=Path(td)/"reviews"
            self.assertEqual(l.save(r,store),l.save(r,store))
            self.assertEqual(len(l.find(store,V["id"],"P0171")["matches"]),1)
            self.assertFalse(l.find(store,"other","P0171")["matches"])
            with self.assertRaises(ValueError):l.review(c,a,b,**{**args,"ecu":"7E9"})
            a.write_text("{}")
            with self.assertRaises(ValueError):l.review(c,a,b,**args)
    def test_followup_conflict_first(self):
        f=fault_reasoning.review([{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":["P0171"]}]}])["findings"][0]
        name=f["candidate_causes"][0]["name"]
        rows=[{"candidate":name,"outcome":x,"source_sha256":str(i)*64,"conditions":"test","note":"test"} for i,x in enumerate(("supports","contradicts"),1)]
        r=l.next_checks(f,rows)
        self.assertEqual(r["steps"][0]["kind"],"conflict")
        self.assertFalse(r["automatic_execution"])
