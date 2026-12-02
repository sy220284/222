import unittest,tempfile,json
from threading import Thread
from time import monotonic,sleep
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from alphastock.asgi import bind,server_for
from alphastock.workspace import Workspace
from alphastock.mcp import dispatch
from test_workbench import sample

class TestProductionTransport(unittest.TestCase):
    def test_loopback_shared_contract_and_strict_input(self):
        with tempfile.TemporaryDirectory() as root,bind() as sock:
            w=Workspace(root);w.save([sample("600519.SH","hfq")])
            server=server_for(w,sock)
            t=Thread(target=server.run,kwargs={"sockets":[sock]});t.start()
            try:
                deadline=monotonic()+10
                while not server.started and monotonic()<deadline:sleep(.02)
                self.assertTrue(server.started)
                url=f"http://127.0.0.1:{sock.getsockname()[1]}"
                with urlopen(url+"/api/session",timeout=5) as response:token=json.load(response)["token"]
                with urlopen(url+"/api/contracts",timeout=5) as response:
                    actions={a["name"]:a for a in json.load(response)["actions"]}
                self.assertIn("minute-strategy",actions)
                def post(body):
                    request=Request(url+"/api/action",body,headers={"Content-Type":"application/json","X-AlphaStock-Token":token})
                    with urlopen(request,timeout=5) as response:return json.load(response)
                args={"ticker":"600519.SH","basis":"hfq"}
                agent=dispatch(w,{"id":1,"method":"tools/call","params":{"name":"analyze","arguments":args}})
                result=json.loads(agent["result"]["content"][0]["text"])
                self.assertEqual(post(json.dumps({"action":"analyze","args":args}).encode())["evidence_digest"],result["evidence_digest"])
                for body in (b'{"action":"catalog","action":"analyze"}',b'{"action":"history","args":{"limit":true}}'):
                    with self.assertRaises(HTTPError) as ctx:post(body)
                    self.assertEqual(ctx.exception.code,400)
            finally:
                server.should_exit=True;t.join(10)
                self.assertFalse(t.is_alive())
