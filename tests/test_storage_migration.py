import tempfile,unittest,sqlite3
from contextlib import closing
from hashlib import sha256
from dataclasses import replace
from unittest.mock import patch
from alphastock import evidence,series_store
from alphastock.workspace import Workspace
from alphastock.contracts import invoke
from test_workbench import sample

class TestStorageMigration(unittest.TestCase):
    def test_archived_and_active_migration_preserves_identity(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            old=sample("600519.SH","hfq")
            current=replace(old,source="current")
            payload=evidence.series_payload(old)
            body=evidence.canonical({"kind":"series","value":payload})
            digest=sha256(body.encode()).hexdigest()
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(digest,"series","legacy",body))
                db.execute("INSERT INTO active_series VALUES(?,?,?)",(old.ticker,old.basis,digest))
            w=Workspace(root)
            receipt=w.dispatch("analyze",{"ticker":old.ticker})
            w.save([current])
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("DELETE FROM series_metadata WHERE digest=?",(digest,))
                refs=[{"symbol":old.ticker,"basis":old.basis,"digest":digest}]
                self.assertEqual(series_store.frozen_snapshot(db,refs)[old.ticker,old.basis][0],digest)
            self.assertEqual(invoke(w,"storage-status",{})["legacy_inline"],1)
            with self.assertRaises(ValueError):invoke(w,"storage-migrate",{})
            before=w.dispatch("run-detail",{"id":receipt["run_id"]})
            out=invoke(w,"storage-migrate",{},desktop=True)
            self.assertEqual((out["migrated"],out["indexed"],out["verified"]),(1,1,2))
            self.assertTrue(out["complete"])
            self.assertEqual(w.dispatch("run-detail",{"id":receipt["run_id"]}),before)
            with closing(evidence.connect(w.path)) as db:
                self.assertEqual(evidence.load(db,digest)["value"],payload)
                self.assertEqual(evidence.store(db,"series",payload),digest)
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("UPDATE evidence SET body='{}' WHERE digest=?",(digest,))
            again=invoke(w,"storage-migrate",{},desktop=True)
            self.assertEqual(again["migrated"],0)
            self.assertEqual(again["verified"],2)
    def test_failed_publish_leaves_original_and_trigger(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            body=evidence.canonical({"kind":"series","value":evidence.series_payload(sample("600519.SH","hfq"))})
            digest=sha256(body.encode()).hexdigest()
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(digest,"series","legacy",body))
            with patch("alphastock.storage_migration.columnar_lake.read",side_effect=ValueError("校验失败")):
                with self.assertRaisesRegex(ValueError,"校验失败"):
                    invoke(w,"storage-migrate",{},desktop=True)
            with closing(evidence.connect(w.path)) as db:
                self.assertEqual(db.execute("SELECT body FROM evidence WHERE digest=?",(digest,)).fetchone()[0],body)
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("UPDATE evidence SET body='{}' WHERE digest=?",(digest,))
            self.assertTrue(invoke(w,"storage-migrate",{},desktop=True)["complete"])
