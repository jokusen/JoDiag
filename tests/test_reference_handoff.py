import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import reference_handoff as h,adaptive_study as a

class HandoffTests(unittest.TestCase):
    def test_explicit_sources_and_mapping_failure(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            vehicle={"id":"fixture","name":"Fixture","kind":"car","confidence":"unconfirmed"}
            p=root/"a.csv"
            with p.open("w",encoding="utf-8",newline="") as f:
                w=csv.writer(f)
                w.writerow(["Time",*[x[0] for x in a.INPUTS.values()]])
                w.writerow(["sec",*[x[1] for x in a.INPUTS.values()]])
                for n in range(61):
                    w.writerow([f"{n//60:02d}:{n%60:02d}",0,800,50,350])
            q=root/"b.csv"
            q.write_bytes(p.read_bytes())
            bad=root/"bad-unit.csv"
            bad.write_text(p.read_text(encoding="utf-8").replace("mbar","kPa"),encoding="utf-8")
            before={x:x.read_bytes() for x in (p,q,bad)}
            report=h.review(vehicle,[p,q,bad],epoch="current",confirmed=True)
            self.assertEqual(report["unique_files"],2)
            self.assertEqual(report["duplicate_files_skipped"],1)
            self.assertEqual([x["analysis_status"] for x in report["reports"]],
                             ["offline_review_complete","mapping_unconfirmed"])
            self.assertEqual(report["reports"][1]["summary"]["frame_count"],61)
            self.assertEqual(len(report["pattern_reviews"]),2)
            self.assertEqual(len(report["baseline_draft"]["sources"]),1)
            self.assertFalse(report["automatic_enrollment"])
            self.assertFalse(report["road_qualified"])
            self.assertEqual(before,{x:x.read_bytes() for x in before})
            with self.assertRaises(ValueError):h.review(vehicle,[p],epoch="current")
