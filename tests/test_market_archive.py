import importlib.util
import tempfile
import unittest
from pathlib import Path
from datetime import date

spec=importlib.util.spec_from_file_location("archive",Path(__file__).resolve().parents[1]/"scripts/collect_market_archive.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class FakeSession:
    def rows(self, method, *args, **kwargs):
        if method=="query_history_k_data_plus":
            return [{"date":"2024-01-02","code":args[0],"open":"10","high":"11","low":"9",
                "close":"10","volume":"1000","amount":"10000","preclose":"9.5","tradestatus":"1",
                "turn":"1","pctChg":"5.26","isST":"0"},
                {"date":"2024-01-03","code":args[0],"open":"","high":"","low":"","close":"",
                 "volume":"0","amount":"0","tradestatus":"0","preclose":"10","turn":"","pctChg":"","isST":"0"}]
        if method=="query_adjust_factor":
            return [{"code":args[0],"dividOperateDate":"2024-01-02","foreAdjustFactor":"1",
                "backAdjustFactor":"1.2","adjustFactor":"1.2"}]
        raise AssertionError(method)

class ArchiveTest(unittest.TestCase):
    def test_collection(self):
        item={"symbol":"600519.SH","provider_code":"sh.600519","asset_type":"stock","list_date":"2024-01-02","delist_date":None}
        days=[date(2024,1,i) for i in (2,3,4)]
        rows,factors,report=m.collect_symbol(FakeSession(),item,days[-1],days)
        self.assertEqual(len(rows),2)
        self.assertTrue(rows[1]["suspended"])
        self.assertIsNone(rows[1]["close"])
        self.assertEqual(report["unknown_sessions"],["2024-01-04"])
        self.assertEqual(factors[0]["backward_factor"],1.2)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            path=m.archive(root,"test",{"identity":{"x":1},"errors":[]},rows,factors)
            storage=m.Storage(root)
            self.assertEqual(m.completed(storage,"test",{"x":1})[0],path)
            self.assertIsNone(m.completed(storage,"test",{"x":2}))
            with path.open("ab") as f:f.write(b"corrupt")
            with self.assertRaises(ValueError):m.inspect(path)

    def test_duplicate_date(self):
        with self.assertRaises(ValueError):
            m.require_dates([{"date":"2024-01-02"}]*2,"date",date(2024,1,1),date(2024,1,3))

    def test_empty_parquet(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            path=m.archive(root,"empty",{"errors":[]},[],[])
            self.assertEqual(set(m.inspect(path)["files"]),{"daily.parquet","factors.parquet"})
