import unittest
try:
    import tkinter as tk
    from jodiag.gui import App
except ImportError:tk=None
from jodiag.telemetry import Series
from jodiag.ui_results import channel_rows

class ChannelTests(unittest.TestCase):
    def test_channel_stats(self):
        s=Series("Demo","V","Zeit [s]",((0,2),(1,None),(2,3),(3,None)))
        self.assertEqual(channel_rows([s])[0],("Demo","V","3","2","3","4","2","Zeit [s]"))

@unittest.skipIf(tk is None,"Tk unavailable")
class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        try:self.root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.app=App(self.root)
        self.root.update_idletasks()
    def test_navigation_search_and_filter(self):
        a=self.app
        self.assertEqual(a.page_title.get(),"Start")
        a.navigate("Renault");self.root.update_idletasks()
        self.assertTrue(a.filter_frame.winfo_ismapped())
        a.navigate("Werkstatt");self.root.update_idletasks()
        self.assertFalse(a.filter_frame.winfo_ismapped())
        a.search.set("lambda")
        self.assertEqual(a.search_labels,["Lambda-Auswertung"])
        a.search.set("kein-treffer")
        self.assertEqual(a.search_labels,[])
        a.search.set("Schnittstellen")
        a.open_search()
        self.assertEqual(a.page_title.get(),"Diagnose")
        self.assertIn("write_supported",a.out.get("1.0","end"))
    def test_results_and_metrics(self):
        a=self.app
        a.series=[Series("Demo","V","Zeit [s]",((0,1),(1,None)))]
        a.show({"kind":"simulation","checks":[{"step":"Prüfung","note":"Beispiel"}]})
        self.assertEqual(a.metric_values[3].get(),"1")
        self.assertEqual(len(a.results.channels.get_children()),1)
        self.assertEqual(a.results.tree.item(a.results.tree.get_children()[0],"text"),"Datenherkunft")
        self.assertIn('"kind": "simulation"',a.out.get("1.0","end"))
        self.assertIn("Kein Nachweis einer aktiven Verbindung",a.status.get())
    def test_expand_result_space(self):
        a=self.app;a.navigate("Renault");self.root.update_idletasks()
        a.toggle_actions();self.root.update_idletasks()
        self.assertFalse(a.tabs.winfo_ismapped())
        self.assertFalse(a.filter_frame.winfo_ismapped())
        a.navigate("Messwerte");self.root.update_idletasks()
        self.assertTrue(a.tabs.winfo_ismapped())
        self.assertFalse(a.filter_frame.winfo_ismapped())
    def test_brand_icon_loaded(self):
        self.assertIsNotNone(self.app.brand_icon)
        self.assertEqual(self.app.brand_icon.width(),40)
        self.assertEqual(self.app.window_icon.width(),64)
