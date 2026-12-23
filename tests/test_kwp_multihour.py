"""Four-hour shared capture rehearsal; synthetic transport only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import kwp_long_logger as l, recording_archive as a

class MultihourTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"fahrt-20261223-210000-000000Z"

    def test_four_hours(self):
        result=l.demo(self.p,"7A",14400,profile=l.PREP_PROFILE,
                      segmented=True,motion_trial=True,rehearsal=True)
        report,_=l.analyze(self.p)
        rows,files=l.read_measurements(self.p)
        self.assertEqual(result["status"],"duration_limit")
        self.assertEqual(result["measurement_window_s"],14400)
        self.assertTrue(result["close_confirmed"])
        self.assertEqual(report["kind"],"simulation")
        self.assertFalse(report["road_qualified"])
        self.assertEqual(result["requests"],len(rows))
        self.assertGreater(len(rows),12000)
        self.assertGreater(len(files),20)
        self.assertEqual(report["statuses"],{"ok":len(rows)})
        self.assertGreater(result["voltage_checks"],1200)
        self.assertEqual(sum(r["command"]=="0100" for r in rows),1)
        self.assertTrue(all(b["elapsed_s"]-a["response_elapsed_s"]>=l.PREP_PAUSE-1e-8
                            for a,b in zip(rows,rows[1:])))
        with self.assertRaises(ValueError):a._members(self.p)
        print("FOUR_HOURS",json.dumps({
            "requests":len(rows),"segments":len(files),
            "voltage_checks":result["voltage_checks"],
            "bytes":sum(f.stat().st_size for f in self.p.iterdir()),
            "measurement_window_s":result["measurement_window_s"],
            "close_confirmed":result["close_confirmed"],
            "intervals":report["intervals"]}))
        h=self.p/"session.json"
        s=json.loads(h.read_text())
        s["kind"]="recorded"
        h.write_text(json.dumps(s))
        with self.assertRaises(ValueError):l.analyze(self.p)
        with self.assertRaises(ValueError):a._members(self.p)

    def test_real_and_endurance_duration_unchanged(self):
        for opts in (dict(seconds=3601,endurance=True,segmented=True),
                     dict(seconds=61,motion_trial=True,trial_confirmed=True),
                     dict(seconds=14400,rehearsal=True,segmented=True,motion_trial=True,trial_confirmed=True)):
            with self.assertRaises(ValueError):
                l.capture("COM12","7A",self.p,confirmed=True,profile=l.PREP_PROFILE,**opts)
        self.assertFalse(self.p.exists())
