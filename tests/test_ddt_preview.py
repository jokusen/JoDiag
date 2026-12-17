import unittest
from jodiag.ddt_preview import german,apply_label,wrap
class Label:
    def __init__(self,s):
        self.s=s
        self.tip="Original tooltip"
    def text(self):return self.s
    def setText(self,s):self.s=s
    def toolTip(self):return self.tip
    def setToolTip(self,t):self.tip=t
class PreviewTests(unittest.TestCase):
    def test_dictionary(self):
        t=german()
        self.assertEqual(t.translate("Régime moteur"),"Motordrehzahl")
        self.assertEqual(t.translate("Température eau"),"Kühlmitteltemperatur")
        self.assertEqual(t.translate("Effectuer une lecture de DTCs"),"Fehlerspeicher auslesen")
    def test_unknown(self):
        t=german()
        for x in ("NO DATA","10C0","11.90 V","::pic:test","ECUReset"):
            self.assertEqual(t.translate(x),x)
    def test_original_tooltip(self):
        label=Label("Regime moteur")
        apply_label(label,german())
        self.assertEqual(label.text(),"Motordrehzahl")
        self.assertEqual(label.toolTip(),"Original tooltip\nOriginal: Regime moteur")
    def test_wrapper_keeps_data(self):
        class Widget:
            def initXML(self,data):
                self.request=data
                self.qlabel=Label(data["name"])
                self.value=Label("11.90 V")
                return "sentinel"
        t=german()
        wrap(Widget,"initXML","qlabel",t)
        wrap(Widget,"initXML","qlabel",t)
        data={"name":"Tension batterie","request":"2101"}
        w=Widget()
        self.assertEqual(w.initXML(data),"sentinel")
        self.assertIs(w.request,data)
        self.assertEqual(data,{"name":"Tension batterie","request":"2101"})
        self.assertEqual(w.qlabel.text(),"Batteriespannung")
        self.assertEqual(w.value.text(),"11.90 V")
        self.assertEqual(w.qlabel.toolTip().count("Original:"),1)
