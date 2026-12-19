import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from jodiag import document_review as d,knowledge_store as k,knowledge_bridge as b,hypothesis_lab as h,dynamic_lab

class DocumentTests(unittest.TestCase):
    def test_pages(self):
        source={"type":"local_file","sha256":"a"*64,"reference":"example.pdf","license_note":"synthetic"}
        r=d.scan_pages(["Troubleshooting\n"+"Bias test point "*12,""],source)
        self.assertEqual(r["page_count"],2);self.assertEqual(r["visual_review_pages"],1)
        self.assertEqual(r["pages"][0]["hits"][0]["topic"],"troubleshooting")
        self.assertFalse(r["knowledge_promoted"])
    def test_manual_candidate(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"sample.pdf";p.write_bytes(b"synthetic")
            src=k.source_file(p,"page 1","synthetic")
            r=d.scan_pages(["test point"],src)
            args=(r,p,1,"test",k.scope_general("synthetic"),"title","summary",["condition"],["check"])
            with self.assertRaises(ValueError):d.candidate_entry(*args)
            e=d.candidate_entry(*args,confirmed=True)
            self.assertEqual(e["review_status"],"unreviewed")
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):d.candidate_entry(*args,confirmed=True)
    def test_context_is_not_evidence(self):
        review=h.from_dynamic(dynamic_lab.make("motor_idle_trim"))
        r=b.attach(review,k.seed(),include_general=True)
        self.assertEqual(r["reading_context"]["references"],[])
        self.assertEqual(r["hypotheses"],review["hypotheses"])
        self.assertEqual(r["next_tests"],review["next_tests"])
        c=b.context(k.seed(),"motor_trim",include_general=True)
        self.assertTrue(c["references"]);self.assertFalse(c["evidence_added"])
        self.assertEqual(b.context(k.seed(),"motor_trim")["references"],[])
    def test_reject_invalid_pdf(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"bad.pdf";p.write_bytes(b"not pdf")
            with self.assertRaises(ValueError):d.extract(p,"synthetic")
    def test_poppler_integration(self):
        import shutil
        if not all(shutil.which(x) for x in ("pdfinfo","pdftotext")):
            self.skipTest("Optional Poppler tools not installed")
        stream=b"BT /F1 12 Tf 40 700 Td (Troubleshooting - test point - protection) Tj ET"
        objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R 6 0 R] /Count 2 >>",
                 b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
                 b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"\nendstream",
                 b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
                 b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>"]
        raw=b"%PDF-1.4\n";offsets=[0]
        for i,obj in enumerate(objects,1):
            offsets.append(len(raw));raw+=str(i).encode()+b" 0 obj\n"+obj+b"\nendobj\n"
        xref=len(raw);raw+=b"xref\n0 7\n0000000000 65535 f \n"
        raw+=b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets[1:])
        raw+=b"trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n"+str(xref).encode()+b"\n%%EOF\n"
        with TemporaryDirectory() as td:
            p=Path(td)/"test.pdf";p.write_bytes(raw)
            r=d.extract(p,"synthetic")
            self.assertEqual(r["page_count"],2)
            self.assertEqual(r["pages"][1]["text_chars"],0)
            self.assertEqual(r["pages"][1]["status"],"visual_review_required")
            self.assertEqual(r["source"]["sha256"],k.digest(raw))
            self.assertIn("measurement",[x["topic"] for x in r["pages"][0]["hits"]])
