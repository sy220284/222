import unittest,tempfile,sqlite3,json,threading
from dataclasses import replace
from datetime import date,datetime
from contextlib import closing
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from alphastock.domain import Bar,Series
from alphastock.data import csv_text
from alphastock.provenance import loads,runtime_identity
from alphastock.evidence import connect,store,load,series_payload
from alphastock.workspace import Workspace,restore
from alphastock.mcp import dispatch
from alphastock.web import make_handler
from test_workbench import sample

class TestP0Contract(unittest.TestCase):
    def test_types_and_immutable(self):
        s=sample("600519.SH","hfq")
        self.assertEqual(replace(s,ticker="600519.sh").ticker,s.ticker)
        for kwargs in ({"volume":True},{"open":float("nan")},{"suspended":"false"},{"day":datetime(2024,1,1)}):
            with self.assertRaises(ValueError):replace(s.bars[0],**kwargs)
        for kwargs in ({"bars":list(s.bars)},{"source":" "},{"dataset_version":None},{"as_of":datetime(2024,1,1)}):
            with self.assertRaises(ValueError):replace(s,**kwargs)
        p=series_payload(s);self.assertEqual(restore(p),s)
        with self.assertRaises(ValueError):restore({**p,"volume_unit":"lot"})
    def test_csv_and_json(self):
        head="symbol,trade_date,open,high,low,close,volume"
        row="600519.SH,2024-01-02,10,10,10,10,100"
        for content in (head+",volume\n"+row+",100",head+"\n"+row+",extra",head+"\n"+row.rsplit(",",1)[0]):
            with self.assertRaises(ValueError):csv_text(content,"hfq",date(2024,1,2))
        for payload in ('{"a":1,"a":2}','{"a":NaN}','{"a":Infinity}'):
            with self.assertRaises(ValueError):loads(payload)
    def test_snapshot_and_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            w=Workspace(td);s=sample("600519.SH","hfq");w.save([s])
            first=w.dispatch("analyze",{"ticker":s.ticker})
            receipt=w.dispatch("run-detail",{"id":first["run_id"]})
            runtime=receipt["request"]["runtime"]
            self.assertEqual(len(runtime["code_sha256"]),64)
            self.assertEqual(runtime,runtime_identity())
            d=receipt["request"]["input_series"][0]["digest"]
            w.save([replace(s,source="new")])
            with closing(connect(w.path)) as db:
                self.assertEqual(load(db,d)["value"]["source"],s.source)
                self.assertEqual(store(db,"sample",{"x":1}),store(db,"sample",{"x":1}))
            with self.assertRaises(ValueError):w.save([s,s])
    def test_protocol_errors(self):
        with tempfile.TemporaryDirectory() as td:
            w=Workspace(td)
            self.assertEqual(dispatch(w,[])["error"]["code"],-32600)
            self.assertEqual(dispatch(w,{"id":1,"method":"ping","params":[]})["error"]["code"],-32602)
            r=dispatch(w,{"id":1,"method":"tools/call","params":{"name":"history","arguments":{"limit":True}}})
            self.assertTrue(r["result"]["isError"])
            with ThreadingHTTPServer(("127.0.0.1",0),make_handler(w)) as server:
                thread=threading.Thread(target=server.serve_forever);thread.start()
                try:
                    base="http://127.0.0.1:"+str(server.server_port)
                    with urlopen(base+"/api/session") as f:token=json.load(f)["token"]
                    for body in (b"[]",b'{"action":"catalog","action":"history"}',b'{"action":"catalog","args":[]}'):
                        req=Request(base+"/api/action",body,headers={"Content-Type":"application/json","X-AlphaStock-Token":token})
                        with self.assertRaises(HTTPError) as ctx:urlopen(req)
                        self.assertEqual(ctx.exception.code,400)
                    with urlopen(base+"/api/catalog") as f:self.assertEqual(json.load(f),[])
                finally:server.shutdown();thread.join()
