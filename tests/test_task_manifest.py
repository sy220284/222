import unittest,tempfile
from unittest.mock import patch
from contextlib import closing
from alphastock import research_job,evidence
from alphastock.workspace import Workspace
from alphastock.mcp import dispatch
from test_workbench import sample

class TestTaskManifest(unittest.TestCase):
    def test_single_task_manifest_excludes_unrelated_symbols(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            w.save([sample("600519.SH","hfq"),sample("000001.SZ","hfq")])
            with patch("alphastock.research_job._start",side_effect=lambda path,ident:{"id":ident}):
                ident=w.dispatch("task-submit",{"action":"analyze","arguments":{"ticker":"600519.SH"}})["id"]
            task=w.dispatch("task-status",{"id":ident})
            with closing(evidence.connect(w.path)) as db:
                refs=evidence.load(db,task["input_digest"])["value"]["input_series"]
            self.assertEqual([r["symbol"] for r in refs],["600519.SH"])
            self.assertEqual(w.dispatch("task-list",{})["rows"][0]["action"],"analyze")
    def test_agent_data_permission_is_explicit(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            def names(w):
                return {x["name"] for x in dispatch(w,{"id":1,"method":"tools/list"})["result"]["tools"]}
            self.assertIn("historical-universe",names(w))
            self.assertNotIn("fetch_daily",names(w))
            self.assertNotIn("import_csv",names(w))
            self.assertIn("fetch_daily",names(Workspace(root,allow_data_mcp=True)))
            self.assertNotIn("deepseek-research",names(Workspace(root,allow_data_mcp=True)))

    def test_invalid_task_arguments_rejected_before_enqueue(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            cases=[("analyze",{}),("analyze",{"ticker":True}),
                   ("analyze",{"ticker":"600519.SH","unexpected":1}),
                   ("deepseek-research",{"ticker":"600519.SH"}),
                   ("factor-research",{"expressions":["rate(close,5)"],"horizon":True})]
            for action,args in cases:
                with self.subTest(action=action,args=args),self.assertRaises(ValueError):
                    w.dispatch("task-submit",{"action":action,"arguments":args})
            self.assertEqual(w.dispatch("task-list",{})["rows"],[])
            from alphastock.contracts import tools_for,task_tools
            action=next(t for t in tools_for(w) if t["name"]=="task-submit")
            self.assertEqual(set(action["inputSchema"]["properties"]["action"]["enum"]),
                             {t["name"] for t in task_tools()})
