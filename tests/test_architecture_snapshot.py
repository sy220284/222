import tempfile,unittest
from unittest.mock import patch
from dataclasses import replace
from contextlib import closing
from alphastock import evidence
from alphastock.workspace import Workspace
from test_workbench import sample

class TestSnapshotIndex(unittest.TestCase):
    def test_catalog_and_single_security_are_lazy(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            a=sample("600519.SH","hfq")
            b=sample("000001.SZ","hfq")
            w.save([a,b])
            with patch("alphastock.evidence.load",wraps=evidence.load) as load:
                self.assertEqual(len(w.catalog()),2)
                self.assertEqual(load.call_count,0)
                view=w.workbench()
                self.assertEqual(load.call_count,0)
                self.assertEqual(view._get(a.ticker),a)
                self.assertEqual(load.call_count,1)
                self.assertEqual(view._get(a.ticker),a)
                self.assertEqual(load.call_count,1)
    def test_snapshot_pinned_across_instances_and_migration(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            a=sample("600519.SH","hfq")
            w.save([a])
            view=w.workbench()
            other=Workspace(root)
            b=replace(a,source="new_source")
            other.save([b])
            self.assertEqual(view._get(a.ticker),a)
            self.assertEqual(w.workbench()._get(a.ticker),b)
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("DROP TABLE series_metadata")
            migrated=Workspace(root)
            self.assertEqual(migrated.catalog()[0]["source"],"new_source")
            self.assertEqual(migrated.workbench()._get(a.ticker),b)

    def test_sync_and_task_share_scoped_inputs(self):
        from alphastock import research_job
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            a=sample("600519.SH","hfq")
            w.save([a,sample("000001.SZ","hfq"),sample("600519.SH","raw")])
            args={"ticker":a.ticker}
            out=w.dispatch("analyze",args)
            request=w.dispatch("run-detail",{"id":out["run_id"]})["request"]
            self.assertEqual(request["input_series"],research_job.input_refs(w.path,"analyze",args))
            self.assertEqual({r["symbol"] for r in request["input_series"]},{a.ticker})

    def test_concurrent_write_does_not_block_or_change_frozen_read(self):
        from threading import Event,Thread
        from alphastock.service import Workbench
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            old=sample("600519.SH","hfq")
            new=replace(old,source="updated")
            w.save([old])
            entered,release,written=Event(),Event(),Event()
            observed=[];failures=[]
            original=Workbench.analyze
            def pause(workbench,*args,**kwargs):
                entered.set()
                if not release.wait(15):
                    raise RuntimeError("test release timeout")
                observed.append(workbench._get(old.ticker))
                return original(workbench,*args,**kwargs)
            def read():
                try:w.dispatch("analyze",{"ticker":old.ticker})
                except Exception as exc:failures.append(exc)
            def write():
                try:w.save([new]);written.set()
                except Exception as exc:failures.append(exc)
            with patch.object(Workbench,"analyze",pause):
                reader=Thread(target=read);writer=Thread(target=write)
                reader.start()
                try:
                    self.assertTrue(entered.wait(10))
                    writer.start()
                    self.assertTrue(written.wait(10),"纯计算不应占用工作区写锁")
                    self.assertEqual(w.workbench()._get(old.ticker),new)
                finally:
                    release.set();reader.join(20)
                    if writer.ident is not None:writer.join(20)
            self.assertFalse(reader.is_alive())
            self.assertFalse(writer.is_alive())
            self.assertEqual(failures,[])
            self.assertEqual(observed,[old])
            self.assertEqual(w.workbench()._get(old.ticker),new)

    def test_missing_security_reports_same_error_in_scoped_execution(self):
        from alphastock import series_store
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            w.save([sample("600519.SH","hfq")])
            args={"ticker":"000001.SZ"}
            with self.assertRaisesRegex(KeyError,"指定证券行情不存在"):
                w.dispatch("analyze",args)
            worker=Workspace(root)
            worker._active_snapshot=series_store.select_snapshot(series_store.snapshot(w.path),"analyze",args)
            with self.assertRaisesRegex(KeyError,"指定证券行情不存在"):
                worker._dispatch("analyze",args)
            row=w.dispatch("history",{})["rows"][0]
            self.assertEqual(row["error_type"],"KeyError")

    def test_local_domain_is_shared_by_direct_and_worker_dispatch(self):
        from alphastock import local_research,series_store
        from alphastock.contracts import task_tools
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            w.save([sample("600519.SH","hfq")])
            self.assertEqual({t["name"] for t in task_tools()},series_store.LOCAL_ACTIONS)
            args={"ticker":"600519.SH"}
            with patch("alphastock.local_research.execute",wraps=local_research.execute) as run:
                direct=w.dispatch("analyze",args)
                worker=Workspace(root)
                worker._active_snapshot=series_store.select_snapshot(series_store.snapshot(w.path),"analyze",args)
                frozen=worker._dispatch("analyze",args)
                self.assertEqual(run.call_count,2)
                self.assertEqual(frozen,{k:v for k,v in direct.items() if k not in ("run_id","evidence_digest")})
