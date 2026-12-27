import tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from aqualens import Reading, load_csv, detect_anomalies, summarize, write_report
class TestAquaLens(unittest.TestCase):
    def make(self, temperatures):
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        return [Reading(start+timedelta(hours=i),{"temperature_c":v,"ph":7.2,"tds_ppm":200.0}) for i,v in enumerate(temperatures)]
    def test_spike_after_constant_baseline(self):
        rows=self.make([25.0]*8+[28.0])
        flags=detect_anomalies(rows)
        self.assertEqual(len(flags),1);self.assertEqual(flags[0].baseline,25.0)
        self.assertEqual(flags[0].metric,"temperature_c")
    def test_warmup_and_missing(self):
        rows=self.make([30.0,None,25,25,25,25])
        self.assertEqual(detect_anomalies(rows),[])
        self.assertEqual(summarize(rows,[])["temperature_c"]["missing"],1)
    def test_noise_floor(self):
        self.assertEqual(detect_anomalies(self.make([25.0]*8+[25.1])),[])
    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):detect_anomalies([],4)
        with self.assertRaises(ValueError):detect_anomalies([],8,float("nan"))
    def test_csv_sort_and_reject_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"log.csv"
            header="timestamp,temperature_c,ph,tds_ppm\n"
            p.write_text(header+"2026-01-02T00:00:00Z,25,,200\n2026-01-01T00:00:00Z,24,7,201\n")
            rows=load_csv(p)
            self.assertLess(rows[0].timestamp,rows[1].timestamp)
            self.assertIsNone(rows[1].values["ph"])
            p.write_text(header+"2026-01-01T00:00:00Z,25,7,200\n2026-01-01T00:00:00+00:00,25,7,200\n")
            with self.assertRaisesRegex(ValueError,"duplicate"):load_csv(p)
    def test_nonfinite_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"log.csv"
            p.write_text("timestamp,temperature_c,ph,tds_ppm\n2026-01-01,inf,7,200\n")
            with self.assertRaises(ValueError):load_csv(p)
    def test_report(self):
        rows=self.make([25.0]*8+[28.0]);flags=detect_anomalies(rows)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"report.html"
            write_report(rows,flags,p,"<demo>",8,3.5,True)
            s=p.read_text()
            self.assertIn("SYNTHETIC DEMO",s);self.assertIn("&lt;demo&gt;",s);self.assertIn("Anomaly log",s)
            self.assertNotIn("<script",s)
if __name__=="__main__":unittest.main()
