import unittest,tempfile
from importlib.util import find_spec
from test_providers_learning import sample
from alphastock.qlib_runtime import train_qlib
from alphastock.learning import predict

@unittest.skipUnless(find_spec("qlib") and find_spec("lightgbm"),"optional Qlib dependencies not installed")
class TestQlib(unittest.TestCase):
    def test_actual_qlib(self):
        s=sample("600519.SH");b=sample("000001.SZ",3)
        with tempfile.TemporaryDirectory() as temp:
            model,report=train_qlib([s,b],5,s.bars[119].day,s.bars[179].day,s.as_of,temp)
            self.assertGreater(report["split"]["test_samples"],20)
            self.assertTrue(report["artifact"]["sha256"])
            self.assertGreater(predict(model,s,report)["upper"],0)
