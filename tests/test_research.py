import unittest,tempfile
from pathlib import Path
from test_providers_learning import sample
from alphastock.service import Workbench
from alphastock.research import build,synthesize
from alphastock.evidence import connect,load

class TestResearch(unittest.TestCase):
    def test_evidence(self):
        s=sample("600519.SH");w=Workbench({s.ticker:s})
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"r.sqlite"
            out=build(w,s.ticker,db_path=path)
            db=connect(path)
            try: self.assertEqual(load(db,out["input_digest"])["value"]["ticker"],s.ticker)
            finally: db.close()
        with self.assertRaises(ValueError): build(w,s.ticker,extra={"news":{"as_of":"2026-12-01"}})
        with self.assertRaises(ValueError): synthesize(out,"http://example.org/api","test")
