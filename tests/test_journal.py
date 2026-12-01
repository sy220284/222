import unittest,tempfile,sqlite3
from contextlib import closing
from alphastock.workspace import Workspace
from alphastock import evidence
from alphastock.mcp import dispatch
from test_workbench import sample

class TestJournal(unittest.TestCase):
    def test_trace_and_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp);s=sample("600519.SH","hfq");w.save([s])
            out=w.dispatch("analyze",{"ticker":s.ticker})
            detail=w.dispatch("run-detail",{"id":out["run_id"]})
            self.assertEqual(detail["result"]["symbol"],s.ticker)
            self.assertEqual(detail["request"]["input_series"][0]["symbol"],s.ticker)
            with self.assertRaises(KeyError):w.dispatch("analyze",{"ticker":"000001.SZ"})
            rows=w.dispatch("history",{})["rows"]
            self.assertEqual([r["status"] for r in rows],["failed","completed"])
            with closing(evidence.connect(w.path)) as db:
                with self.assertRaises(sqlite3.IntegrityError):db.execute("DELETE FROM research_run")
    def test_mcp_cannot_mutate(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            r=dispatch(w,{"id":1,"method":"tools/call","params":{"name":"import_csv","arguments":{}}})
            self.assertTrue(r["result"]["isError"])
            r=dispatch(w,{"id":2,"method":"tools/list"})
            self.assertIn("history",[t["name"] for t in r["result"]["tools"]])
            self.assertNotIn("record",[t["name"] for t in r["result"]["tools"]])
