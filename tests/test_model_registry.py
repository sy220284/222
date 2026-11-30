import unittest,tempfile
from datetime import date
from importlib.util import find_spec
from alphastock.learning import train,predict
from alphastock.model_registry import register,infer,catalog
from test_providers_learning import sample

@unittest.skipUnless(find_spec("lightgbm") and find_spec("sklearn"),"optional quant dependencies not installed")
class TestRegistry(unittest.TestCase):
    def test_roundtrip(self):
        s=sample("600519.SH")
        with tempfile.TemporaryDirectory() as root:
            for backend in ("lightgbm","ridge"):
                m,r=train([s],5,s.bars[119].day,s.bars[179].day,s.as_of,backend)
                ident=register(root,m,r);p=infer(root,ident,s)
                self.assertAlmostEqual(p["predicted_return"],predict(m,s,r)["predicted_return"],places=10)
            self.assertEqual(len(catalog(root)),2)
