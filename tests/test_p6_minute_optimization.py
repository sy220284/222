import copy,importlib.util,unittest
from datetime import datetime,timedelta
from tempfile import TemporaryDirectory
from alphastock.minute_strategy import run
from alphastock.minute_optimization import optimize
from alphastock.workspace import Workspace
from test_upstream_workflows import mcp_call

@unittest.skipUnless(importlib.util.find_spec("polars"),"intraday extra unavailable")
class TestMinuteOptimization(unittest.TestCase):
    def payload(self):
        days=["2024-03-26","2024-03-27","2024-03-28","2024-03-29"]
        bars=[]
        for day in days:
            for start in ("09:30","13:00"):
                base=datetime.fromisoformat(day+"T"+start+":00+08:00")
                for i in range(120):
                    a=base+timedelta(minutes=i);b=a+timedelta(minutes=1)
                    p=10+(i%5)*.1
                    bars.append({"ticker":"000001.SZ","start":a.isoformat(),"end":b.isoformat(),
                        "open":p,"high":p,"low":p,"close":p,"volume":10000,"amount":p*10000,
                        "suspended":False,"limit_up":12,"limit_down":8,"source":"fixture"})
        baseline={"quantity":100}
        second={"quantity":100,"buy_conditions":[{"left":"price","op":">","right":"field:vwap"}]}
        return {"bars":bars,"strategy":baseline,"parameters":{"participation":.1,"slippage":0},
                "optimization":{"sessions":days,"train":2,"test":1,"holdout":1,"candidates":[baseline,second]}}
    def test_frozen_holdout_and_shared_contract(self):
        p=self.payload();out=run(p)
        self.assertEqual(len(out["folds"]),1)
        self.assertEqual(out["final_holdout"]["train_end"],"2024-03-28")
        self.assertEqual(out["final_holdout"]["test_start"],"2024-03-29")
        changed=copy.deepcopy(p)
        for b in changed["bars"][-240:]:
            for k in ("open","high","low","close"):b[k]+=1
            b["amount"]=b["close"]*b["volume"]
        other=run(changed)
        self.assertEqual(out["folds"],other["folds"])
        self.assertEqual(out["final_holdout"]["selection"],other["final_holdout"]["selection"])
        self.assertNotEqual(out["final_holdout"]["test_input_digest"],other["final_holdout"]["test_input_digest"])
        for fold in out["folds"]+[out["final_holdout"]]:
            self.assertTrue(fold["strategy"]["fills"])
            signals={s["order_id"]:s["known_at"] for s in fold["strategy"]["signals"]}
            self.assertTrue(all(signals[f["id"]]<f["time"] for f in fold["strategy"]["fills"]))
        with TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            direct=w.dispatch("minute-strategy",p);agent=mcp_call(w,"minute-strategy",p)
            self.assertEqual(direct["evidence_digest"],agent["evidence_digest"])
    def test_incomplete_and_duplicate_inputs_rejected(self):
        p=self.payload()
        with self.assertRaisesRegex(ValueError,"完整240"):
            optimize({**p,"bars":p["bars"][:-1]})
        with self.assertRaisesRegex(ValueError,"网格"):
            optimize({**p,"bars":[p["bars"][0],*p["bars"][:-1]]})
        with self.assertRaisesRegex(ValueError,"重复"):
            optimize({**p,"optimization":{**p["optimization"],"candidates":[p["strategy"]]*2}})
