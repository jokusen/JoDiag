import pathlib,tempfile,unittest
from jodiag.catalog import inspect,coverage
from jodiag.ddt_preview import german
from jodiag.rdks import sample
class CatalogTests(unittest.TestCase):
    def test_index_and_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)
            (p/"eculist.xml").write_text('<ecus><Function><Target href="test.xml"><Projects><x65/></Projects></Target></Function></ecus>')
            (p/"test.xml").write_text('<xml><Screen><Display DataName="Tension batterie"/><Label Text="Other label"/><Label Text="123"/><Label Text="::pic:abc"/></Screen></xml>')
            self.assertEqual(inspect(p/"eculist.xml")["targets"],1)
            r=coverage(p,"x65",german())
            self.assertEqual((r["screens"],r["unique_labels"],r["covered_labels"]),(1,2,1))
            self.assertEqual(r["untranslated"],[("Other label",1)])
    def test_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)
            (p/"eculist.xml").write_text('<ecus><Function><Target href="../test.xml"><Projects><x65/></Projects></Target></Function></ecus>')
            with self.assertRaises(ValueError):coverage(p,"x65",german())
    def test_rdks(self):
        row={"model":"Renault-0435R","id":"123abc","pressure_kPa":220,"temperature_C":12,"rssi":-70}
        self.assertEqual(sample(row)["id"],"123ABC")
        self.assertIsNone(sample({"decoded_json":row})["position"])
        with self.assertRaises(ValueError):sample({**row,"pressure_kPa":float("nan")})
        with self.assertRaises(ValueError):sample({**row,"id":"bad"})
