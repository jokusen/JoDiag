import unittest,tempfile,json,zlib,base64
from pathlib import Path
from jodiag import icarsoft_history as h,icarsoft_import as i
from test_icarsoft_history import SAMPLE,VIN,encoded

def pack(obj):return base64.b64encode(zlib.compress(json.dumps(obj).encode())).rstrip(b"=")
class ImportTests(unittest.TestCase):
    def test_multi_brand_missing_optional(self):
        raw=encoded(SAMPLE.replace("VIN="+VIN+"\n","").replace("VIN_Select=1\n","")+"\n[Check_INFO]\nExample=1\n")
        with self.assertRaises(ValueError):h.decode(raw)
        r=h.decode(raw,multi_brand=True)
        self.assertEqual(r["vin"],VIN)
        self.assertTrue(r["vin_from_vehicle_fields"])
        self.assertFalse(r["vehicle_identity_verified"])
        self.assertEqual(r["uninterpreted_sections"],["Check_INFO"])
        with self.assertRaises(ValueError):h.decode(encoded(SAMPLE+"\n[02_SYSTEM]\nName=Unknown\n"),multi_brand=True)
    def test_batch_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"a.log").write_bytes(encoded(SAMPLE));(p/"b.log").write_bytes(encoded(SAMPLE))
            r=i.batch(p);self.assertEqual((r["report_count"],r["duplicates"],r["dtc_observation_count"]),(1,1,1))
            self.assertFalse(r["knowledge"][0]["meaning_verified"])
    def test_stream_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"datastream_data_name.dat").write_bytes(pack([{"id":1,"dataName":"Sensor"}]))
            (p/"data").mkdir()
            (p/"data"/"datastream_data_1.dat").write_bytes(pack([{"time":"00:00","frameList":[{"id":1,"uStr":"V","vStr":"1.2"}]},{"time":"00:01","frameList":[{"id":1,"uStr":"V","vStr":"Unknown"}]}]))
            (p/"datastream_data_2.dat").write_bytes(b"")
            (p/"datastream_info.dat").write_text(json.dumps({"recordTotal":2}))
            r=i.stream(p);self.assertTrue(r["count_matches"]);self.assertEqual(i.series(r)[0].points,((0,1.2),(1,None)))
    def test_csv_and_display(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.csv";p.write_text("Time,Voltage,State\nsec,V,\n00:00,1.1,On\n00:01,1.2,Off\n")
            r=i.csv_record(p);self.assertEqual(len(i.series(r)),1);self.assertEqual(r["frames"][0]["channels"][1]["raw_value"],"On")
            p=p.with_name("dtc_data.dat");p.write_bytes(pack([{"rowone":{"sBlkGrid":{"textContentString":"Synthetic"}}}]))
            p.with_name("dtc_info.dat").write_text('{"recordTotal":1}')
            self.assertTrue(i.table(p)["count_matches"])
            with self.assertRaises(ValueError):i.array(b"not base64")

    def test_reference_summary_does_not_infer_motion(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"reference.csv"
            p.write_text("Time,Speed,RPM\nsec,km/h,rpm\n00:00,0,800\n00:01,15,1200\n00:01,16,1300\n00:04,,\n00:06,0,790\n")
            r=i.csv_record(p)
            a=i.reference_summary(r)
            self.assertIsNone(a["speed_observations"])
            self.assertEqual(a["duration_between_frames_s"],6)
            self.assertEqual(a["repeated_frame_timestamps"],1)
            self.assertEqual(a["channels"][0]["numeric_samples"],4)
            self.assertEqual(a["channels"][0]["missing_or_non_numeric"],1)
            self.assertEqual(a["channels"][0]["max_frame_gap_s"],5)
            b=i.reference_summary(r,speed_id=1)
            self.assertEqual(b["speed_observations"]["positive_samples"],2)
            self.assertEqual(b["speed_observations"]["unknown_frames"],1)
            self.assertFalse(b["road_qualified"])
            with self.assertRaises(ValueError):i.reference_summary(r,speed_id=2)

    def test_reference_summary_rejects_bad_time(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"reference.csv";p.write_text("Time,Speed\nsec,km/h\n00:00,0\n00:01,5\n")
            r=i.csv_record(p)
            r["frames"][1]["time_s"]=-1
            with self.assertRaises(ValueError):i.reference_summary(r)
