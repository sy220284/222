import unittest
from datetime import date,timedelta
from importlib.util import find_spec
from alphastock.domain import Bar,Series
from alphastock.wave_research import hierarchy,validate_targets
from alphastock.model_tournament import rank_ic,tournament
from test_providers_learning import sample

class TestWaveResearch(unittest.TestCase):
    def test_causal_hierarchy(self):
        prices=[100,110,103,120,112,130,118,145,132,155,130,100,115,90,110,85,120]*5
        bars=tuple(Bar(date(2024,1,1)+timedelta(days=i),p,p,p,p,1000) for i,p in enumerate(prices))
        s=Series("600519.SH","hfq",bars[-1].day,"fixture",bars)
        out=hierarchy(s)
        self.assertTrue(out["segments"])
        for seg in out["segments"]:
            self.assertTrue(all(p["confirmed_at"]<=seg["known_at"] for p in seg["children"]))
        r=validate_targets(s,.05,5)
        for event in r["events"]:
            if event["status"]=="evaluated":self.assertGreater(event["end"],event["known_at"])
    def test_rank_ic(self):
        rows=[{"day":date(2024,1,1),"y":x} for x in (1,2,3)]
        self.assertAlmostEqual(rank_ic(rows,[3,2,1])["mean"],-1)

@unittest.skipUnless(find_spec("lightgbm") and find_spec("sklearn"),"optional quant dependencies not installed")
class TestTournament(unittest.TestCase):
    def test_four_segments(self):
        s=sample("600519.SH");b=sample("000001.SZ",3)
        model,r=tournament([s,b],5,s.bars[110].day,s.bars[155].day,s.bars[200].day,s.as_of)
        self.assertEqual(len(r["selection"]["candidates"]),5)
        self.assertEqual(r["split"]["selection_end"],str(s.bars[155].day))
        self.assertTrue(r["split"]["test_samples"]>=20)
