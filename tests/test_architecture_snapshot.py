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
