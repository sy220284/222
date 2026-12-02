import tempfile,unittest
from contextlib import closing
from pathlib import Path
from hashlib import sha256
from alphastock import evidence,record_lake
from alphastock.workspace import Workspace
from alphastock.contracts import invoke

class RecordLakeTests(unittest.TestCase):
    def test_archive_pagination_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            value={"source":"fixture","as_of":"2024-03-31","rows":[
                {"symbol":"600519.SH","report_period":"2023-12-31","published_date":"2024-03-01","values":{"eps":2,"missing":None}},
                {"symbol":"000001.SZ","report_period":"2023-12-31","published_date":"2024-03-02","values":{"eps":1}},
                {"symbol":"600519.SH","report_period":"2024-03-31","published_date":None,"values":{"eps":None}}]}
            with closing(evidence.connect(w.path)) as db:
                ident=evidence.store(db,"financial-reconstruction",value)
                expected=sha256(evidence.canonical({"kind":"financial-reconstruction","value":value}).encode()).hexdigest()
                self.assertEqual(ident,expected)
                self.assertEqual(evidence.load(db,ident)["value"],value)
                self.assertEqual(evidence.store(db,"financial-reconstruction",value),ident)
                desc=evidence.loads(db.execute("SELECT body FROM evidence WHERE digest=?",(ident,)).fetchone()[0])
                self.assertEqual(desc["storage"],record_lake.STORAGE)
                self.assertNotIn("rows",desc["value"])
                args={"digest":ident,"section":"rows","symbol":"600519.SH","limit":1}
                first=invoke(w,"evidence-window",args)
                self.assertEqual(first["total"],2)
                self.assertEqual(first["next_offset"],1)
                second=invoke(w,"evidence-window",{**args,"offset":1})
                self.assertEqual(second["rows"][0]["ordinal"],2)
                self.assertIsNone(second["next_offset"])
                one=invoke(w,"evidence-window",{**args,"start":"2024-03-01"})
                self.assertEqual(one["rows"][0]["record"],value["rows"][2])
                file=next(Path(record_lake.root_for(db,"financial-reconstruction")).rglob("*.parquet"))
                file.write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError,"完整性"):
                    invoke(w,"evidence-window",args)
                with self.assertRaisesRegex(ValueError,"完整性"):evidence.load(db,ident)

    def test_legacy_and_multiple_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            value={"candidates":[{"expression":"close","train_rank_ic":.1}],"selected":[]}
            with closing(evidence.connect(w.path)) as db,db:
                raw=evidence.canonical({"kind":"factor-lab","value":value})
                ident=sha256(raw.encode()).hexdigest()
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(ident,"factor-lab","legacy",raw))
                old=record_lake.query(db,ident,"candidates")
                self.assertEqual(old["rows"][0]["record"],value["candidates"][0])
                new=evidence.store(db,"factor-lab",{**value,"source":"new"})
                self.assertEqual(record_lake.query(db,new,"selected")["rows"],[])
                self.assertEqual(evidence.load(db,new)["value"],{**value,"source":"new"})

    def test_explicit_migration_preserves_old_research_receipt_and_is_idempotent(self):
        import sqlite3
        from alphastock import journal
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            value={"symbol":"600519.SH","as_of":"2024-03-31","rows":[{"day":"2024-03-01","title":"fixture"}]}
            kind="corporate-events"
            raw=evidence.canonical({"kind":kind,"value":value})
            digest=sha256(raw.encode()).hexdigest()
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(digest,kind,"legacy",raw))
                request=journal.begin(db,kind,{"ticker":"600519.SH"})
                db.execute("INSERT INTO research_run(action,started_at,finished_at,status,request_digest,result_digest) VALUES(?,?,?,?,?,?)",
                           (kind,journal.now(),journal.now(),"completed",request,digest))
            before=invoke(w,"run-detail",{"id":1})
            self.assertEqual(invoke(w,"storage-status",{})["structured"]["legacy_inline"],1)
            with patch("alphastock.record_lake.read",side_effect=ValueError("校验失败")):
                with self.assertRaisesRegex(ValueError,"校验失败"):invoke(w,"storage-migrate",{},desktop=True)
            with closing(evidence.connect(w.path)) as db:
                self.assertEqual(db.execute("SELECT body FROM evidence WHERE digest=?",(digest,)).fetchone()[0],raw)
                with self.assertRaises(sqlite3.IntegrityError):db.execute("UPDATE evidence SET body='{}' WHERE digest=?",(digest,))
            result=invoke(w,"storage-migrate",{},desktop=True)
            self.assertTrue(result["complete"])
            self.assertEqual(result["structured_migrated"],1)
            self.assertEqual(invoke(w,"run-detail",{"id":1}),before)
            self.assertEqual(invoke(w,"evidence-window",{"digest":digest,"section":"rows"})["rows"][0]["record"],value["rows"][0])
            again=invoke(w,"storage-migrate",{},desktop=True)
            self.assertEqual(again["structured_migrated"],0)
            self.assertEqual(again["structured_verified"],1)

    def test_roster_envelope_date_is_observation_not_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            value={"source":"BaoStock:query_all_stock","as_of":"2024-06-28","rows":[{"symbol":"600519.SH","name":"example"}]}
            with closing(evidence.connect(w.path)) as db,db:
                for kind in ("historical-roster","cached_data"):
                    ident=evidence.store(db,kind,value)
                    for start,end,count in (("2024-06-28","2024-06-28",1),("2024-06-29","2024-06-29",0)):
                        self.assertEqual(record_lake.query(db,ident,"rows",start=start,end=end)["total"],count)
                raw=evidence.canonical({"kind":"historical-roster","value":value})
                legacy=sha256(raw.encode()).hexdigest()
                # Re-create old inline format in a fresh evidence database.
            other=Workspace(tmp+"/legacy")
            with closing(evidence.connect(other.path)) as db,db:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(legacy,"historical-roster","legacy",raw))
                self.assertEqual(record_lake.query(db,legacy,"rows",start="2024-06-28",end="2024-06-28")["total"],1)
                self.assertEqual(record_lake.query(db,legacy,"rows",start="2024-06-29")["total"],0)
                # A financial row without a date must remain unknown.
                ident=evidence.store(db,"financial-reconstruction",value)
                self.assertEqual(record_lake.query(db,ident,"rows",start="2024-06-28")["total"],0)
