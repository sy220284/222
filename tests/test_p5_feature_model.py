import unittest,tempfile
from importlib.util import find_spec
from unittest.mock import patch
from alphastock.learning import FEATURES,features,feature_names
from alphastock.model_tournament import tournament
from alphastock.model_registry import register,infer
from test_providers_learning import sample

class TestFeatureModel(unittest.TestCase):
    def test_frozen_features(self):
        s=sample("600519.SH")
        specs=[{"expression":"rate(close,5)","sign":-1}]
        v=features(s,specs)
        self.assertEqual(len(v[-1][2]),len(FEATURES)+1)
        self.assertAlmostEqual(v[-1][2][-1],1-s.bars[-1].close/s.bars[-6].close)
        d=s.bars[180].day
        self.assertEqual(features(s.prefix(d),specs)[-1][2],next(x for i,day,x in v if day==d))
        with self.assertRaises(ValueError):feature_names([{"expression":"lag(close,-1)","sign":1}])

    @unittest.skipUnless(find_spec("lightgbm") and find_spec("sklearn"),"optional quant dependencies")
    def test_model_selection_registry_and_cutoff(self):
        u=[sample("600519.SH"),sample("000001.SZ",2),sample("000858.SZ",4)]
        s=u[0];bounds=tuple(s.bars[i].day for i in (159,189,219,259))
        names=[x.ticker for x in u]
        snapshots=[{"index":"000300.SH","as_of":str(b.day),"effective_date":str(b.day),
                    "source":"fixture","expected_count":len(names),"members":names}
                   for b in s.bars[120:255]]
        def discovery(prefix,train_end,selection_end,test_end,*args):
            self.assertIsNone(test_end)
            self.assertTrue(all(x.as_of==selection_end for x in prefix))
            self.assertTrue(all(row["as_of"]<=str(selection_end) for row in args[2]))
            return {"selected":[{"expression":"rate(close,5)","sign":1}]}
        with patch("alphastock.factor_lab.research",side_effect=discovery):
            model,r=tournament(u,5,*bounds,snapshots=snapshots,coverage_min=1,factor_budget=1)
        self.assertEqual(len(r["selection"]["candidates"]),10)
        self.assertEqual(tuple(r["features"]),feature_names(r["factor_specs"]))
        self.assertEqual({c["feature_count"] for c in r["selection"]["candidates"]},{len(FEATURES),len(FEATURES)+1})
        with tempfile.TemporaryDirectory() as root:
            ident=register(root,model,r)
            result=infer(root,ident,s)
            self.assertEqual(result["model"],ident)
