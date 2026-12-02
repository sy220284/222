import unittest,json,tempfile,csv,threading
from datetime import date,timedelta
from pathlib import Path
from urllib.request import urlopen
from http.server import ThreadingHTTPServer
from alphastock.domain import Series,Bar
from alphastock.service import Workbench
from alphastock.mcp import dispatch
from alphastock.web import make_handler
from alphastock.data import csv_universe

def sample(ticker,basis):
    bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),10+i/100,10+i/100,10+i/100,10+i/100,1000,False,12,8) for i in range(80))
    return Series(ticker,basis,bars[-1].day,"fixture",bars)

class TestWorkbench(unittest.TestCase):
    def setUp(self):
        self.a=sample("600519.SH","hfq")
        self.w=Workbench({self.a.ticker:self.a},{self.a.ticker:sample(self.a.ticker,"raw")})
    def test_shared_dispatch(self):
        a=self.w.analyze(self.a.ticker)
        r=dispatch(self.w,{"id":1,"method":"tools/call","params":{"name":"analyze","arguments":{"ticker":self.a.ticker}}})
        self.assertEqual(json.loads(r["result"]["content"][0]["text"]),a)
        self.assertTrue(dispatch(self.w,{"id":1,"method":"tools/call","params":{"name":"__dict__"}})["result"]["isError"])
        self.assertEqual(self.w.screen()["eligible"],1)
        self.assertTrue(self.w.backtest(self.a.ticker)["orders"])
        self.assertAlmostEqual(self.w.portfolio({self.a.ticker:1})["total_return"],.079)
    def test_http(self):
        with ThreadingHTTPServer(("127.0.0.1",0),make_handler(self.w)) as server:
            thread=threading.Thread(target=server.serve_forever);thread.start()
            try:
                base="http://127.0.0.1:"+str(server.server_port)
                with urlopen(base+"/api/analyze?ticker=600519.SH") as f: self.assertEqual(json.load(f)["symbol"],self.a.ticker)
                with urlopen(base+"/") as f: self.assertIn("AlphaStock",f.read().decode())
            finally: server.shutdown();thread.join()
    def test_csv(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"data.csv";p.write_text("symbol,trade_date,open,high,low,close,volume\n600519.SH,2024-01-01,10,10,10,10,100\n600519.SH,2024-01-02,11,11,11,11,100\n")
            data=csv_universe(p,"hfq",date(2024,1,1))
            self.assertEqual(len(data[self.a.ticker].bars),1)
