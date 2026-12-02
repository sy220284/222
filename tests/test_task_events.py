import json,tempfile,unittest
from contextlib import closing
from threading import Thread
from time import monotonic,sleep
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from alphastock import evidence,research_job
from alphastock.asgi import bind,server_for
from alphastock.workspace import Workspace
from alphastock.contracts import invoke
from test_workbench import sample

class TaskEventsTests(unittest.TestCase):
    def test_persisted_events_resume_and_authorized_stream(self):
        with tempfile.TemporaryDirectory() as root,bind() as sock:
            w=Workspace(root);w.save([sample("600519.SH","hfq")])
            with patch("alphastock.research_job._start",side_effect=lambda path,ident:{"id":ident}):
                ident=w.dispatch("task-submit",{"action":"analyze","arguments":{"ticker":"600519.SH"}})["id"]
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("UPDATE research_task SET state='running' WHERE id=?",(ident,))
            research_job._finish(w.path,ident,"completed",result={"verified":True})
            page=invoke(w,"task-events",{"id":ident,"limit":1})
            self.assertTrue(page["has_more"])
            self.assertEqual(page["rows"][0]["state"],"queued")
            cursor=page["cursor"]
            remaining=invoke(Workspace(root),"task-events",{"id":ident,"after":cursor})
            self.assertEqual([row["state"] for row in remaining["rows"]],["running","completed"])
            self.assertTrue(remaining["terminal"])
            server=server_for(w,sock)
            thread=Thread(target=server.run,kwargs={"sockets":[sock]});thread.start()
            try:
                deadline=monotonic()+10
                while not server.started and monotonic()<deadline:sleep(.02)
                self.assertTrue(server.started)
                url=f"http://127.0.0.1:{sock.getsockname()[1]}"
                with urlopen(url+"/api/session",timeout=5) as response:token=json.load(response)["token"]
                path=url+f"/api/tasks/{ident}/events"
                with self.assertRaises(HTTPError) as err:urlopen(path,timeout=5)
                self.assertEqual(err.exception.code,403)
                req=Request(path,headers={"X-AlphaStock-Token":token,"Last-Event-ID":str(cursor)})
                with urlopen(req,timeout=5) as response:
                    self.assertIn("text/event-stream",response.headers["Content-Type"])
                    actual=[json.loads(line[6:]) for line in response.read().decode().splitlines() if line.startswith("data: ")]
                self.assertEqual(actual,remaining["rows"])
            finally:
                server.should_exit=True;thread.join(10)
                self.assertFalse(thread.is_alive())
