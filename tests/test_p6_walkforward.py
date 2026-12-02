import unittest
from dataclasses import replace
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.walkforward import walkforward
from alphastock.settlement import CorporateAction

def pair():
    d=date(2024,1,2);bars=tuple(Bar(d+timedelta(days=i),p,p,p,p,100000,False,p*1.2,p*.8,opening_volume=5000)
        for i,p in enumerate([10+i*.1 for i in range(90)]))
    a=Series("600519.SH","hfq",bars[-1].day,"fixture",bars)
    return replace(a,basis="raw"),a
class TestWalkforward(unittest.TestCase):
    def test_holdout_and_same_cost_baseline(self):
        r,a=pair()
        out=walkforward(r,a,train=20,test=10,holdout=10,parameters=[(2,5),(3,7)],expressions=["rate(close, 3)"],
                        execution={"capital":10000,"slippage":0,"max_open_participation":.5})
        self.assertEqual(len(out["folds"]),6)
        last=out["final_holdout"]
        self.assertEqual(last["test_start"],str(r.bars[80].day))
        self.assertEqual(last["train_end"],str(r.bars[79].day))
        self.assertEqual(last["strategy"]["orders"][0]["date"],last["test_start"])
        self.assertEqual(last["baseline"]["orders"][0]["date"],last["test_start"])
        self.assertEqual(last["net_excess_return"],last["test_return"]-last["baseline_return"])
        self.assertEqual(last["strategy"]["assumptions"],last["baseline"]["assumptions"])
        self.assertFalse(out["production_allowed"])
        new=tuple(replace(b,open=b.open*1.05,high=b.high*1.05,low=b.low*1.05,close=b.close*1.05) if i>=80 else b for i,b in enumerate(a.bars))
        a2=replace(a,bars=new);r2=replace(r,bars=new)
        changed=walkforward(r2,a2,train=20,test=10,holdout=10,parameters=[(2,5),(3,7)],expressions=["rate(close, 3)"],
                            execution={"capital":10000,"slippage":0,"max_open_participation":.5})
        self.assertEqual(out["folds"],changed["folds"])
        self.assertEqual(last["selection"],changed["final_holdout"]["selection"])
    def test_corporate_actions_carried_into_fold(self):
        r,a=pair();d=r.bars[25].day
        raw=replace(r,bars=tuple(replace(b,open=b.open/2,high=b.high/2,low=b.low/2,close=b.close/2,limit_up=b.limit_up/2,limit_down=b.limit_down/2) if b.day>=d else b for b in r.bars))
        ev=CorporateAction(d,0,2,"fixture")
        out=walkforward(raw,a,train=20,test=10,parameters=[(2,5)],actions=[ev],execution={"slippage":0})
        self.assertTrue(out["folds"][0]["strategy"]["corporate_actions"])
        with self.assertRaises(ValueError):walkforward(raw,a,train=20,test=10,parameters=[(2,5)])

    def test_unknown_session_keeps_last_confirmed_target_across_fold(self):
        from alphastock.daily_strategy import targets,last_confirmed_before
        r,a=pair()
        bars=tuple(replace(b,suspended=None) if i==19 else b for i,b in enumerate(a.bars))
        r=replace(r,bars=bars);a=replace(a,bars=bars)
        for kind,value,params in (("ma",(2,5),{"parameters":[(2,5)]}),
                                  ("dsl","rate(close, 3)",{"parameters":[],"expressions":["rate(close, 3)"]})):
            with self.subTest(kind=kind):
                sig=targets(a,kind,value)
                self.assertNotIn(bars[19].day,sig)
                self.assertEqual(last_confirmed_before(sig,bars[20].day),1)
                report=walkforward(r,a,train=20,test=10,holdout=10,execution={"slippage":0},**params)
                first=report["folds"][0]["strategy"]["orders"][0]
                self.assertEqual(first["date"],str(bars[20].day))
                self.assertEqual(first["side"],"buy")

    def test_single_backtest_and_rolling_share_dsl(self):
        from alphastock.service import Workbench
        from alphastock.backtest import run
        from alphastock.daily_strategy import targets
        from alphastock.contracts import invoke
        from alphastock.workspace import Workspace
        from tempfile import TemporaryDirectory
        r,a=pair()
        expression="rate(close, 3)"
        config={"expression":expression,"execution":{"slippage":0}}
        expected=run(r,a,targets(a,"dsl",expression),slippage=0)
        bench=Workbench({a.ticker:a},{r.ticker:r})
        direct=bench.backtest(a.ticker,configuration=config)
        self.assertEqual(direct["orders"],expected["orders"])
        self.assertEqual(direct["equity"],expected["equity"])
        self.assertEqual(direct["signal_definition"]["expression"],expression)
        with self.assertRaisesRegex(ValueError,"只能选择一种"):
            bench.backtest(a.ticker,configuration={**config,"conditions":[]})
        with TemporaryDirectory() as tmp:
            work=Workspace(tmp,{a.ticker:a},{r.ticker:r})
            via=invoke(work,"backtest",{"ticker":a.ticker,"configuration":config})
            self.assertEqual(via["orders"],direct["orders"])
            self.assertEqual(via["equity"],direct["equity"])

    def test_corporate_action_at_fold_boundary_validated_with_previous_day(self):
        r,a=pair();day=r.bars[20].day
        raw=replace(r,bars=tuple(replace(b,open=b.open/2,high=b.high/2,low=b.low/2,close=b.close/2,
                            limit_up=b.limit_up/2,limit_down=b.limit_down/2) if b.day>=day else b for b in r.bars))
        opts={"train":20,"test":10,"parameters":[(2,5)],"execution":{"slippage":0}}
        valid=CorporateAction(day,0,2,"fixture")
        result=walkforward(raw,a,actions=[valid],**opts)
        self.assertEqual(result["folds"][0]["test_start"],str(day))
        with self.assertRaisesRegex(ValueError,"复权因子不一致"):
            walkforward(raw,a,actions=[CorporateAction(day,0,1.5,"fixture")],**opts)
