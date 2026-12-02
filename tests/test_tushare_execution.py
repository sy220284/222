import unittest
from datetime import date
from dataclasses import replace
from alphastock.domain import Bar,Series
from alphastock.tushare_execution import attach_limits,dividend_rows,EXECUTION_SOURCE
from alphastock.p5_cost import corporate_events,check_action_coverage

D1=date(2026,6,1);D2=date(2026,6,2);D3=date(2026,6,3);D4=date(2026,6,4)
T="600519.SH"
def series():
    raw=Series(T,"raw",D4,"BaoStock:daily",tuple(Bar(d,p,p,p,p,1000,False) for d,p in zip((D1,D2,D3,D4),(10,10,9,9))))
    adj=replace(raw,basis="hfq",bars=tuple(replace(b,open=10,high=10,low=10,close=10) for b in raw.bars))
    limits=[{"ts_code":T,"trade_date":d.strftime("%Y%m%d"),"pre_close":p,"up_limit":p*1.1,"down_limit":p*.9} for d,p in zip((D1,D2,D3,D4),(10,10,9,9))]
    return raw,adj,limits
def action():
    return {"ts_code":T,"div_proc":"实施","stk_div":0,"stk_bo_rate":0,"stk_co_rate":0,"cash_div_tax":1,"record_date":"20260602","ex_date":"20260603","pay_date":"20260604","div_listdate":None,"imp_ann_date":"20260601"}

class TestTushareExecution(unittest.TestCase):
    def test_actual_bands_attached(self):
        raw,adj,limits=series()
        out=attach_limits(raw,adj,limits,D1,D4)
        self.assertEqual(out.source,EXECUTION_SOURCE)
        self.assertAlmostEqual(out.bars[-1].limit_up,9.9)
        self.assertTrue(all(b.suspended is False for b in out.bars))
        for bad in (limits[1:],limits+[limits[0]],[{**limits[0],"up_limit":None}]+limits[1:],[{**limits[0],"ts_code":"000001.SZ"}]+limits[1:]):
            with self.assertRaises(ValueError):attach_limits(raw,adj,bad,D1,D4)
        bad_adj=replace(adj,bars=(replace(adj.bars[0],volume=1),*adj.bars[1:]))
        with self.assertRaises(ValueError):attach_limits(raw,bad_adj,limits,D1,D4)

    def test_actions_match_actual_dates_and_adjustment(self):
        rows=dividend_rows([action()],T,D1,D4,(D1,D2,D3,D4))
        p={"dataset":"corporate_actions","start":str(D1),"as_of":str(D4),"rows":rows}
        ev=corporate_events(p,T,D1,D4,"BaoStock+Tushare")
        self.assertEqual(ev[0].payment_day,D4)
        self.assertEqual(ev[0].record_day,D2)
        self.assertEqual(ev[0].cash_per_share,1)
        raw,adj,limits=series()
        check_action_coverage(raw,adj,ev)
        with self.assertRaises(ValueError):check_action_coverage(raw,adj,[])
        for bad in ({**action(),"pay_date":None},{**action(),"record_date":"20260601"},{**action(),"div_proc":"预案"},{**action(),"stk_div":.1}):
            with self.assertRaises(ValueError):dividend_rows([bad],T,D1,D4,(D1,D2,D3,D4))

    def test_stock_listing_is_explicit(self):
        r={**action(),"cash_div_tax":0,"stk_div":.1,"stk_bo_rate":.1,"div_listdate":"20260604"}
        rows=dividend_rows([r],T,D1,D4,(D1,D2,D3,D4))
        self.assertEqual(rows[0]["share_listing_date"],str(D4))
        with self.assertRaises(ValueError):dividend_rows([{**r,"div_listdate":None}],T,D1,D4,(D1,D2,D3,D4))

    def test_record_date_preserved_and_conflicting_dates_rejected(self):
        rows=dividend_rows([action()],T,D1,D4,(D1,D2,D3,D4))
        p={"dataset":"corporate_actions","start":str(D1),"as_of":str(D4),"rows":rows}
        raw,adj,_=series()
        incorrect={**rows[0],"record_date":str(D1)}
        with self.assertRaises(ValueError):
            check_action_coverage(raw,adj,corporate_events({**p,"rows":[incorrect]},T,D1,D4))
        bonus={**rows[0],"action_type":"bonus","bonus_ratio":.1,"share_listing_date":str(D4),
               "share_listing_source":"fixture","record_date":str(D1)}
        with self.assertRaises(ValueError):
            corporate_events({**p,"rows":[*rows,bonus]},T,D1,D4)
