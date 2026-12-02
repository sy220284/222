import unittest,tempfile
from datetime import date,timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from alphastock.baostock_session import BaoStockSession,ProviderError
from alphastock.historical_batch import HistoricalBatch

class Result:
    def __init__(self,rows,fail=False,code="0",msg=""):
        self.rows=rows;self.fields=list(rows[0]) if rows else ["value"]
        self.i=-1;self.fail=fail;self.error_code=code;self.error_msg=msg
    def next(self):
        self.i+=1
        if self.fail and self.i==1:
            self.error_code="100";self.error_msg="网络接收错误。";return False
        return self.i<len(self.rows)
    def get_row_data(self):return list(self.rows[self.i].values())

class SDK:
    __version__="fixture"
    def __init__(self):self.logins=0;self.logouts=0;self.requests=0
    def login(self):self.logins+=1;return SimpleNamespace(error_code="0")
    def logout(self):self.logouts+=1;return SimpleNamespace(error_code="0")
    def query_trade_dates(self,start_date,end_date):
        self.requests+=1
        a,b=date.fromisoformat(start_date),date.fromisoformat(end_date)
        rows=[{"calendar_date":str(a+timedelta(days=i)),"is_trading_day":"1"} for i in range((b-a).days+1)]
        return Result(rows,fail=self.requests==1)

class TestBatch(unittest.TestCase):
    def test_recovery_discards_partial_and_reuses_session(self):
        sdk=SDK();log=[]
        with BaoStockSession(sdk,log=log.append,sleeper=lambda x:None) as s:
            for _ in range(2):
                rows=s.rows("query_trade_dates",start_date="2024-01-02",end_date="2024-01-04")
                self.assertEqual(len(rows),3)
            self.assertEqual(sdk.logins,2);self.assertEqual(sdk.requests,3)
            self.assertEqual(len(log),1)
        self.assertEqual(sdk.logouts,2)
    def test_checkpoint_resume_and_manifest(self):
        sdk=SDK();a=date(2024,1,2);b=date(2024,1,4)
        with tempfile.TemporaryDirectory() as root:
            with BaoStockSession(sdk,sleeper=lambda x:None) as s:
                with HistoricalBatch(root,{"scope":"test"},session=s) as batch:
                    value=batch.calendar(a,b);self.assertEqual(batch.count(),1)
                with HistoricalBatch(root,{"scope":"test"},session=s) as batch:
                    self.assertEqual(batch.calendar(a,b),value)
                    self.assertEqual(sdk.requests,2)
                with self.assertRaises(ValueError):HistoricalBatch(root,{"scope":"other"},session=s)
    def test_permanent_error_not_retried(self):
        sdk=SDK();sdk.query_trade_dates=Mock(return_value=Result([],code="7",msg="参数错误"))
        with BaoStockSession(sdk,sleeper=lambda x:None) as s:
            with self.assertRaises(ProviderError):s.rows("query_trade_dates")
            self.assertEqual(sdk.query_trade_dates.call_count,1)
    def test_incomplete_calendar_not_saved(self):
        sdk=SDK();sdk.query_trade_dates=Mock(return_value=Result([{"calendar_date":"2024-01-02","is_trading_day":"1"},{"calendar_date":"2024-01-04","is_trading_day":"1"}]))
        with tempfile.TemporaryDirectory() as root:
            with BaoStockSession(sdk,sleeper=lambda x:None) as s:
                with HistoricalBatch(root,{"scope":"test"},session=s) as batch:
                    with self.assertRaises(ValueError):batch.calendar(date(2024,1,2),date(2024,1,4))
                    self.assertEqual(batch.count(),0)
