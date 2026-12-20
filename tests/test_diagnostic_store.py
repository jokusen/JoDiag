import tempfile,unittest,sqlite3
from contextlib import closing
from pathlib import Path
from jodiag import diagnostic_store as s
from test_icarsoft_history import SAMPLE,encoded
class StoreTests(unittest.TestCase):
    def test_import_incremental_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);hist=root/"hist";hist.mkdir();db=root/"store.sqlite3"
            (hist/"a.log").write_bytes(encoded(SAMPLE))
            (hist/"b.log").write_bytes(encoded(SAMPLE.replace("Brand=0x00","Brand=0x01")))
            r=s.import_reports(hist,db)
            self.assertEqual((r["reports"],r["dtc_observations"],r["inserted_reports"]),(2,2,2))
            r=s.import_reports(hist,db);self.assertEqual((r["inserted_reports"],r["already_present"]),(0,2))
            rows=s.search("0x00","ab",p=db)["matches"];self.assertEqual(len(rows),1)
            self.assertFalse(rows[0]["meaning_verified"])
            self.assertEqual(s.search("0x01","ab",p=db)["matches"][0]["brand"],"0x01")
            self.assertFalse(s.search("0x00","ab",system="wrong",p=db)["matches"])
            self.assertEqual(s.backup(root/"backup.sqlite3",db),s.summary(db))
            with self.assertRaises(FileExistsError):s.backup(root/"backup.sqlite3",db)
    def test_recording_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);db=p/"store.sqlite3";f=p/"x.csv";f.write_text("Time,Voltage\nsec,V\n00:00,1\n")
            self.assertEqual(s.import_recordings(p,db)["inserted_recordings"],1)
            self.assertEqual(s.import_recordings(p,db)["already_present"],1)
            self.assertEqual(s.summary(db)["recordings"],1)
    def test_unknown_database_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"other.sqlite3"
            with closing(sqlite3.connect(p)) as db:
                db.execute("CREATE TABLE unrelated(a)");db.commit()
            with self.assertRaises(ValueError):
                with s.connection(p):pass
            with closing(sqlite3.connect(p)) as db:self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],0)
