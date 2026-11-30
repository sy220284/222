import unittest
from importlib.util import find_spec
from test_providers_learning import sample
from alphastock.learning import train,predict

@unittest.skipUnless(find_spec("lightgbm") and find_spec("sklearn"),"optional quant dependencies not installed")
class TestModelRuntime(unittest.TestCase):
    def test_training(self):
        universe=[sample("600519.SH"),sample("000001.SZ",3)]
        s=universe[0]
        for backend in ("lightgbm","ridge"):
            model,report=train(universe,5,s.bars[119].day,s.bars[179].day,s.as_of,backend)
            self.assertGreater(report["split"]["test_samples"],20)
            self.assertTrue(0<=report["test"]["interval_coverage"]<=1)
            p=predict(model,s,report)
            self.assertGreater(p["upper"],p["lower"])
