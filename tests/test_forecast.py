import unittest
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.forecast import historical_distribution
from alphastock.evaluation import connect,record,persist_outcome,list_predictions,review_outcomes
from alphastock.vibe import query,agent_config

class TestForecast(unittest.TestCase):
    def setUp(self):
        bars=tuple(Bar(date(2023,1,1)+timedelta(days=i),10+i*.01,10+i*.01,10+i*.01,10+i*.01,100) for i in range(140))
        self.s=Series("600519.SH","hfq",bars[-1].day,"fixture",bars)
    def test_forecast_and_outcome(self):
        initial=self.s.prefix(self.s.bars[124].day)
        forecast=historical_distribution(initial,5)
        self.assertEqual(forecast["samples"],24)
        db=connect(":memory:")
        try:
            ident=record(db,**{k:forecast[k] for k in ("ticker","as_of","horizon","reference","lower","upper","direction","basis","model","evidence")})
            out=persist_outcome(db,ident,self.s)
            self.assertEqual(out["status"],"evaluated")
            self.assertEqual(out["classification"],"historical_research")
            self.assertEqual(list_predictions(db)[0]["id"],ident)
            self.assertEqual(db.execute("SELECT count(*) FROM outcome").fetchone()[0],1)
            latest=persist_outcome(db,ident,self.s)
            review=review_outcomes(db)
            self.assertEqual(review["rows"][0]["outcome_id"],latest["outcome_id"])
            self.assertEqual(review["rows"][0]["actual_direction"],"up")
            self.assertEqual(review["summary"][0]["count"],1)
            self.assertEqual(review["summary"][0]["classification"],"historical_research")
            self.assertAlmostEqual(review["summary"][0]["baseline_mae"],.05)
        finally: db.close()
    def test_no_write_tool(self):
        with self.assertRaises(ValueError): query("run_swarm",{})
        self.assertEqual(agent_config("test.csv","hfq","2024-01-01")["mcpServers"]["alphastock"]["command"],"alphastock")
