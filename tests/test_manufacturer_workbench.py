import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import manufacturer_workbench as w,diagnostic_store as s
from test_icarsoft_history import SAMPLE,encoded

class ManufacturerWorkbenchTests(unittest.TestCase):
    def test_scoped_history_and_empty_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);db=p/'store.sqlite3';(p/'a.log').write_bytes(encoded(SAMPLE.replace('Synthetic ECU','ABS')));(p/'b.log').write_bytes(encoded(SAMPLE.replace('Synthetic ECU','Airbag').replace('Brand=0x00','Brand=0x01')))
            s.import_reports(p,db);r=w.build(p,store=db)
            self.assertEqual(r['historical_store']['reports'],2)
            self.assertEqual(len(w.select(r,'category','brakes')['historical_observations']),1)
            self.assertEqual(len(w.select(r,'category','restraint')['historical_observations']),1)
            self.assertFalse(r['automatic_reads_authorized']);self.assertFalse(r['write_authorized'])
            self.assertEqual(w.build(p,store=p/'missing')['historical_store'],None)
    def test_rdks_ring_not_unique(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.jsonl';sample={'model':'Renault-0435R','id':'123ABC','pressure_kPa':220,'temperature_C':20,'rssi':-50}
            event={'kind':'rx_snapshot','observed_at':'2026-01-01T10:00:00+00:00','data':{'receiver':{'tpms_messages':[sample]}}}
            p.write_text('\n'.join(json.dumps(event) for _ in range(2)))
            r=w.rdks_files([p,p]);self.assertEqual(len(r['files']),1);self.assertEqual(r['records'],2);self.assertEqual(r['decoded_sensor_samples'],0);self.assertEqual(r['receiver_ring_appearances'],2);self.assertFalse(r['files'][0]['ring_appearances_are_unique_transmissions']);self.assertIsNone(r['files'][0]['receiver_ring_sensors']['123ABC']['position'])
    def test_identity_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'eculist.xml';p.write_text('<Ecus><Function Name="ABS" Address="1"><Target href="a.xml"><Protocol>KWP2000</Protocol><Projects><x65/></Projects><AutoIdents><AutoIdent DiagVersion="01" Supplier="ABC" Soft="02" Version="03"/></AutoIdents></Target></Function></Ecus>')
            with patch('jodiag.renault_reads.identity_frame',return_value='recorded'),patch('jodiag.renault_reads.identifiers',return_value=('01','ABC','02','03')):
                r=w.identity_review([p,p],'x65','ABS','01','unused');self.assertEqual(r['exact_candidates'],1);self.assertEqual(len(r['sources']),1);self.assertFalse(r['identity_verified'])
                self.assertEqual(w.identity_review([p],'x10','ABS','01','unused')['exact_candidates'],0)
                self.assertEqual(w.identity_review([p],'x65','ABS','02','unused')['exact_candidates'],0)
    def test_gui(self):
        try:
            import tkinter as tk
            from jodiag.manufacturer_workbench_gui import ManufacturerDialog
            root=tk.Tk()
        except (ImportError,RuntimeError) as exc:self.skipTest(str(exc))
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as d:
            dlg=ManufacturerDialog(root,d,Path(d)/'missing');root.update_idletasks();dlg.nav.selection_set('cat:tpms');dlg.select();self.assertIn('RDKS',dlg.results.raw.get('1.0','end'))
