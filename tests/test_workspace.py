import unittest,tempfile,json,threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from alphastock.workspace import Workspace
from alphastock.web import make_handler
from test_workbench import sample

class TestWorkspace(unittest.TestCase):
    def test_persistent_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            w=Workspace(td)
            self.assertEqual(w.catalog(),[])
            s=sample("600519.SH","hfq")
            w.save([s])
            w=Workspace(td)
            self.assertEqual(w.catalog()[0]["bars"],80)
            self.assertIn("evidence_digest",w.dispatch("analyze",{"ticker":s.ticker}))
            self.assertEqual(w.dispatch("predictions",{})["records"],[])
            with self.assertRaises(ValueError):w.dispatch("__dict__",{})
    def test_http_actions(self):
        with tempfile.TemporaryDirectory() as td,ThreadingHTTPServer(("127.0.0.1",0),make_handler(Workspace(td))) as server:
            thread=threading.Thread(target=server.serve_forever);thread.start()
            try:
                base="http://127.0.0.1:"+str(server.server_port)
                with urlopen(base+"/api/session") as f:token=json.load(f)["token"]
                def post(action,args,auth=token):
                    req=Request(base+"/api/action",json.dumps({"action":action,"args":args}).encode(),headers={"Content-Type":"application/json","X-AlphaStock-Token":auth})
                    with urlopen(req) as f:return json.load(f)
                with self.assertRaises(HTTPError) as ctx:post("catalog",{},"bad")
                self.assertEqual(ctx.exception.code,403)
                content="symbol,trade_date,open,high,low,close,volume\n600519.SH,2024-01-02,10,10,10,10,100\n"
                post("import_csv",{"content":content,"basis":"hfq","as_of":"2024-01-02"})
                self.assertEqual(post("catalog",{})[0]["symbol"],"600519.SH")
            finally:server.shutdown();thread.join()
