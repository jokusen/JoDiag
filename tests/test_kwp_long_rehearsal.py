"""One-hour virtual exercise of the real KWP capture/storage pipeline."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jodiag import kwp_long_logger as l, recording_archive as a

class LongRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"fahrt-20261223-180000-000000Z"

    def test_full_hour(self):
        result=l.demo(self.p,"7A",3600,profile=l.PREP_PROFILE,
                      segmented=True,motion_trial=True,rehearsal=True)
        report,_=l.analyze(self.p)
        rows,files=l.read_measurements(self.p)
        self.assertEqual(result["status"],"duration_limit")
        self.assertEqual(result["measurement_window_s"],3600)
        self.assertTrue(result["close_confirmed"])
        self.assertTrue(result["movement_observed"])
        self.assertEqual(report["kind"],"simulation")
        self.assertFalse(report["road_qualified"])
        self.assertEqual(report["test_scope"],l.REHEARSAL_SCOPE)
        self.assertEqual(result["requests"],len(rows))
        self.assertGreater(len(rows),800)
        self.assertGreater(len(files),1)
        self.assertEqual(report["statuses"],{"ok":len(rows)})
        self.assertGreater(result["voltage_checks"],300)
        self.assertTrue(all(b["elapsed_s"]-a["response_elapsed_s"]>=l.PREP_PAUSE-1e-8
                            for a,b in zip(rows,rows[1:])))
        events=[json.loads(line) for line in (self.p/"events.jsonl").read_text().splitlines()]
        self.assertEqual(sum(e["event"]=="setup" for e in events),len(l.kwp_live.SETUP)+3)
        self.assertEqual([e["confirmed"] for e in events if e["event"]=="close"],[True])
        self.assertEqual(rows[0]["command"],"0100")
        self.assertEqual(sum(r["command"]=="0100" for r in rows),1)
        with self.assertRaises(ValueError):a._members(self.p)

    def test_real_scope_still_bounded(self):
        common=dict(confirmed=True,profile=l.PREP_PROFILE,motion_trial=True,trial_confirmed=True)
        with self.assertRaises(ValueError):
            l.capture("COM12","7A",self.p,seconds=3600,segmented=True,rehearsal=True,**common)
        with self.assertRaises(ValueError):
            l.capture("COM12","7A",self.p,seconds=61,**common)
        self.assertFalse(self.p.exists())

    def test_relabel_rejected(self):
        l.demo(self.p,"7A",60,profile=l.PREP_PROFILE,segmented=True,motion_trial=True,rehearsal=True)
        head=self.p/"session.json"
        s=json.loads(head.read_text())
        s["kind"]="recorded"
        head.write_text(json.dumps(s))
        with self.assertRaises(ValueError):l.analyze(self.p)
        with self.assertRaises(ValueError):a._members(self.p)
