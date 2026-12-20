import json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from jodiag import development_store as d,development_release as release,exploration_lab as e
class ReleaseTests(unittest.TestCase):
    def test_backup_integrity_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/"a.sqlite";b=Path(td)/"b.sqlite"
            d.ingest(a,[e.run(128)],"a"*64)
            r=release.backup(a,b)
            self.assertEqual(r["counts"]["cases"],1)
            self.assertEqual(d.status(b)["integrity"],"ok")
            with self.assertRaises(ValueError):release.backup(a,b)
            self.assertEqual(d.status(a)["configurations"],1)
    def test_receipt_not_authority(self):
        for receipt in (False,True):
            data={"host_receipt_available":receipt,"resource":{"reasons":[]},"installed_regression_profile":"jodiag-offline-development-v1"}
            with patch.object(release,"OWNER",Path(".")),patch.object(release.subprocess,"run",return_value=subprocess.CompletedProcess([],0,json.dumps(data),"")):
                r=release.readiness()
            self.assertFalse(r["ready"]);self.assertFalse(r["authority_issued"])
            self.assertIn("MANAGED_SCOPE_ACTIVATION_NOT_VERIFIED",r["blockers"])
            self.assertEqual("INDEPENDENT_HOST_RECEIPT_MISSING" in r["blockers"],not receipt)
    def test_probe_failure(self):
        with patch.object(release,"OWNER",Path(".")),patch.object(release.subprocess,"run",side_effect=OSError("test")):
            self.assertFalse(release.readiness()["ready"])
    def test_native_health_does_not_replace_receipt(self):
        data={"host_receipt_available":False,"resource":{"reasons":[]},"installed_regression_profile":"jodiag-offline-development-v1",
              "pinned_launcher_verified":True,"kernel_qualification":{"qualified_window":True,"error_count":0}}
        with patch.object(release,"OWNER",Path(".")),patch.object(release.subprocess,"run",return_value=subprocess.CompletedProcess([],0,json.dumps(data),"")):
            r=release.readiness()
        self.assertIn("INDEPENDENT_HOST_RECEIPT_MISSING",r["blockers"])
        self.assertNotIn("PINNED_LAUNCHER_UNVERIFIED",r["blockers"])
        self.assertNotIn("KERNEL_QUALIFICATION_UNVERIFIED",r["blockers"])
        self.assertFalse(r["ready"])
