import unittest
from jodiag import address_review as a,multibrand_lab as m
class AddressTests(unittest.TestCase):
    def test_explicit_and_assumed(self):
        r=a.classify({"header_raw":"6F1","reply_raw":"612","address_context_raw":{"eax":"12"}})
        self.assertEqual(r["candidate"]["format"],"can11_extended")
        self.assertIsNone(r["candidate"]["response_address_byte"])
        r=a.classify({"header_raw":"DA10","reply_raw":"10","address_context_raw":{}})
        self.assertEqual(r["candidate"]["request_id"],"18DA10F1")
        self.assertEqual(r["candidate"]["assumptions"],["pri","tst"])
        self.assertFalse(r["live_scan_authorized"])
        self.assertIsNone(a.classify({"header_raw":"DA10","reply_raw":"11"})["candidate"])
        self.assertIsNone(a.classify({"header_raw":"DA10","reply_raw":"10","address_context_raw":{"proto":"14230"}})["candidate"])
    def test_matrix(self):
        rows=m.run_all()
        self.assertEqual(len(rows),14)
        self.assertTrue(all(x["passed"] and not x["hardware_access"] for x in rows))
