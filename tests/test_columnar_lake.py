import tempfile,unittest
from contextlib import closing
from pathlib import Path
from hashlib import sha256
from alphastock import evidence,columnar_lake
from alphastock.workspace import Workspace
from test_workbench import sample

class TestColumnarLake(unittest.TestCase):
    def test_durable_parquet_exact_evidence_and_range(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root);s=sample("600519.SH","hfq")
            w.save([s])
            value=evidence.series_payload(s)
            digest=sha256(evidence.canonical({"kind":"series","value":value}).encode()).hexdigest()
            with closing(evidence.connect(w.path)) as db:
                body=db.execute("SELECT body FROM evidence WHERE digest=?",(digest,)).fetchone()[0]
                descriptor=evidence.loads(body)
                self.assertEqual(descriptor["storage"],"parquet-v1")
                self.assertNotIn("bars",descriptor["value"])
                self.assertEqual(evidence.load(db,digest)["value"],value)
                lake=columnar_lake.root_for(db)
                rows=columnar_lake.window(lake,digest,descriptor,s.bars[1].day,s.bars[3].day)
                self.assertEqual(len(rows),3)
                self.assertAlmostEqual(rows[0]["close"],s.bars[1].close)
                self.assertEqual(evidence.store(db,"series",value),digest)
                file=next(Path(lake).rglob("*.parquet"))
                file.write_bytes(b"broken")
                with self.assertRaisesRegex(ValueError,"完整性"):
                    evidence.load(db,digest)
    def test_legacy_inline_receipt_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root);s=sample("600519.SH","hfq")
            body=evidence.canonical({"kind":"series","value":evidence.series_payload(s)})
            digest=sha256(body.encode()).hexdigest()
            with closing(evidence.connect(w.path)) as db,db:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?)",(digest,"series","legacy",body))
                self.assertEqual(evidence.load(db,digest)["value"],evidence.series_payload(s))
                self.assertEqual(evidence.store(db,"series",evidence.series_payload(s)),digest)
