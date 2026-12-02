import unittest
from dataclasses import replace
from datetime import timedelta
from test_providers_learning import sample
from alphastock.kronos_validation import evaluate

class TestKronosValidation(unittest.TestCase):
    def setUp(self):
        s=sample("600519.SH")
        self.s=replace(s,bars=tuple(replace(b,suspended=False,amount=b.close*b.volume) for b in s.bars))
        self.cal={"source":"calendar fixture","sessions":[str(b.day) for b in s.bars]}
        self.origins=[self.s.bars[i].day for i in (190,205,230)]
        self.calls=[]
    def predictor(self,s,days,paths):
        self.calls.append((s.as_of,s.bars[-1].day,days))
        ref=s.bars[-1].close
        return {"symbol":s.ticker,"basis":s.basis,"as_of":str(s.as_of),
                "paths":[[ref]*len(days) for _ in range(paths)],
                "distribution":[{"day":str(d),"p10":ref*.9,"median":ref,"p90":ref*1.1} for d in days]}
    def test_comparison_is_causal_and_has_all_cases(self):
        out=evaluate([self.s],self.cal,self.origins,self.predictor,horizon=5,paths=3)
        self.assertEqual(out["cases"],3)
        self.assertEqual(out["summary"]["kronos"]["mae_return"],out["summary"]["persistence"]["mae_return"])
        self.assertEqual(out["summary"]["kronos"]["interval_coverage"],1)
        self.assertFalse(out["production_allowed"])
        self.assertEqual(len(out["rows"]),len(self.calls))
        for origin,last,days in self.calls:
            self.assertEqual(origin,last)
            self.assertGreater(days[0],origin)
    def test_rejects_overlap_and_missing_execution_observation(self):
        with self.assertRaises(ValueError):
            evaluate([self.s],self.cal,[self.origins[0],self.origins[0]+timedelta(days=1)],self.predictor)
        missing=replace(self.s,bars=tuple(b for b in self.s.bars if b.day!=self.origins[0]+timedelta(days=1)))
        with self.assertRaises(ValueError):evaluate([missing],self.cal,self.origins,self.predictor)
        self.assertEqual(self.calls,[])
    def test_rejects_invalid_distribution_identity(self):
        def wrong(s,days,paths):
            return {**self.predictor(s,days,paths),"as_of":"1999-01-01"}
        with self.assertRaises(ValueError):evaluate([self.s],self.cal,self.origins,wrong)
