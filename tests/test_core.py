import tempfile
import unittest
import pathlib
import zipfile
import xml.etree.ElementTree as ET
from jodiag.database import load, compare
from jodiag.translate import Translator
SAMPLE=b'<ecus><Function Name="Example"><Target href="fixture.xml"><Projects><demo/></Projects><AutoIdents><AutoIdent DiagVersion="1" Supplier="ABC" Soft="0001" Version="0002"/></AutoIdents></Target></Function></ecus>'
class TestCore(unittest.TestCase):
    def setUp(self):
        self.root=ET.fromstring(SAMPLE)
        self.ids=["1","ABC","0001","0002"]
    def test_exact(self):
        self.assertTrue(compare(self.root,"Example",self.ids,"demo")[0]["exact"])
    def test_mismatch(self):
        self.assertFalse(compare(self.root,"Example",self.ids[:3]+["0003"])[0]["exact"])
    def test_group(self):
        self.assertEqual(compare(self.root,"Other",self.ids),[])
    def test_project(self):
        self.assertFalse(compare(self.root,"Example",self.ids,"other")[0]["project_match"])
    def test_empty(self):
        with self.assertRaises(ValueError): compare(self.root,"Example",["","","",""])
    def test_zip(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"db.zip"
            with zipfile.ZipFile(p,"w") as z: z.writestr("ecus/eculist.xml",SAMPLE)
            self.assertEqual(load(p).tag,"ecus")
    def test_ambiguous_zip(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"db.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("a/eculist.xml",SAMPLE);z.writestr("b/eculist.xml",SAMPLE)
            with self.assertRaises(ValueError): load(p)
    def test_dtd(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"index.xml";p.write_bytes(b'<!DOCTYPE ecus><ecus/>')
            with self.assertRaises(ValueError): load(p)
    def test_translation(self):
        t=Translator({"Regime moteur":"Motordrehzahl"})
        self.assertEqual(t.translate("R\u00e9gime moteur"),"Motordrehzahl")
        self.assertEqual(t.translate("10C0"),"10C0")
    def test_conflict(self):
        with self.assertRaises(ValueError): Translator({"Regime":"A","R\u00e9gime":"B"})
