import unittest,tempfile,copy
from pathlib import Path
from contextlib import closing
from alphastock import evidence
from alphastock.model_registry import record_cost_assessment,effective_admission,catalog
from datetime import date,timedelta
from dataclasses import replace
from alphastock.domain import Bar,Series
from alphastock.p5_cost import corporate_events,check_action_coverage,evaluate_lake
from alphastock.p5_validation import frozen_inputs,digest
from alphastock.evidence import series_payload
from alphastock.historical_batch import HistoricalBatch
from test_providers_learning import sample

class Model:
    def predict(self,x):return [row[0] for row in x]

class TestP5Cost(unittest.TestCase):
    def test_provider_evidence(self):
        days=[date(2026,6,1)+timedelta(days=i) for i in range(5)]
        t="600519.SH"
        raw=Series(t,"raw",days[-1],"fixture",tuple(Bar(d,p,p,p,p,100000,False,p*1.1,p*.9) for d,p in zip(days,[10,10,9,9,9])))
        adj=replace(raw,basis="hfq",bars=tuple(replace(b,open=10,high=10,low=10,close=10) for b in raw.bars))
        row={"symbol":t,"source":"issuer fixture","ex_date":str(days[2]),"action_type":"cash_dividend","cash_dividend":1,
             "payment_date":str(days[4]),"payment_source":"issuer fixture"}
        p={"dataset":"corporate_actions","start":str(days[0]),"as_of":str(days[-1]),"rows":[row]}
        events=corporate_events(p,t,days[0],days[-1]);check_action_coverage(raw,adj,events)
        with self.assertRaises(ValueError):check_action_coverage(raw,adj,[])
        with self.assertRaises(ValueError):corporate_events({**p,"rows":[{**row,"payment_source":None}]},t,days[0],days[-1])
    def test_frozen_full_pool_cost_integration(self):
        u=[sample("600519.SH"),sample("000001.SZ",2),sample("000858.SZ",4)]
        names=[s.ticker for s in u];d=u[0].bars;begin=d[209].day;end=u[0].as_of
        snaps=[{"index":"000300.SH","as_of":str(d[i].day),"effective_date":str(d[i].day),
                "source":"fixture","members":names,"expected_count":len(names)} for i in (210,230)]
        report={"coverage":{"mode":"dated_index_membership","membership_digest":digest(snaps),"minimum":1},
                "input_digests":{s.ticker:digest(series_payload(s)) for s in u},
                "split":{"valid_end":str(begin),"test_end":str(end),"test_samples":500},
                "test":{"mae":.02,"baseline_mae":.03,"direction_accuracy":.6,"ic":.1,
                        "interval_coverage":.9,"rank_ic":{"mean":.2,"dates":12}}}
        class Client:
            def __init__(self):self.calls=[]
            def execution_pair(self,ticker,start,end):
                self.calls.append(ticker);s=next(s for s in u if s.ticker==ticker)
                adj=replace(s,bars=tuple(b for b in s.bars if start<=b.day<=end))
                raw=replace(adj,basis="raw",source="CNEquity:daily_bars+trading_status+limit_prices",
                            bars=tuple(replace(b,suspended=False,limit_up=b.high*1.1,limit_down=b.low*.9) for b in adj.bars))
                return raw,adj
            def dataset(self,name,tickers,start,end):
                return {"dataset":name,"start":str(start),"as_of":str(end),"rows":[]}
        c=Client();cal={"source":"fixture","sessions":[str(b.day) for b in d[210:]]}
        archived=[]
        def archive(value):
            archived.append(value);return digest(value)
        r=evaluate_lake(c,Model(),report,u,snaps,cal,top_k=1,archive=archive)
        self.assertEqual(len(archived),len(names))
        self.assertTrue(r["execution_evidence"]["archived"])
        self.assertEqual(set(c.calls),set(names))
        self.assertEqual(r["decision_dates"],2)
        self.assertEqual(r["execution_evidence"]["symbols"],sorted(names))
        self.assertTrue(r["strategy"]["orders"])
        # Fixture-only regression: store the exact execution inputs, then verify
        # immutable model assessment propagation. No actual-provider claim.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);execution_db=root/"cost.sqlite"
            with closing(evidence.connect(root/"registry.sqlite3")) as db:
                ident=evidence.store(db,"trained_model",{"report":{**report,"backend":"ridge"},"artifact":{}})
            def persist(value):
                with closing(evidence.connect(execution_db)) as db:return evidence.store(db,"p5_execution_evidence",value)
            actual=evaluate_lake(c,Model(),report,u,snaps,cal,top_k=1,archive=persist)
            self.assertEqual(effective_admission(root,ident)["cost_validation"],"unverified")
            key=record_cost_assessment(root,ident,actual,execution_db)
            self.assertEqual(key,record_cost_assessment(root,ident,actual,execution_db))
            self.assertEqual(len(catalog(root)[0]["admission"]["cost_assessments"]),1)
            negative=copy.deepcopy(actual)
            negative["strategy"]["net_return"]=negative["equal_weight_baseline"]["net_return"]-.01
            negative["net_excess_return"]=negative["strategy"]["net_return"]-negative["equal_weight_baseline"]["net_return"]
            record_cost_assessment(root,ident,negative,execution_db)
            result=effective_admission(root,ident)
            self.assertEqual(result["status"],"rejected")
            self.assertEqual(result["cost_validation"],"failed")
            self.assertFalse(result["production_allowed"])
            self.assertEqual(catalog(root)[0]["admission"],result)
            bad=copy.deepcopy(actual);bad["evidence"]["raw_digests"][names[0]]="wrong"
            with self.assertRaises(ValueError):record_cost_assessment(root,ident,bad,execution_db)
            with closing(evidence.connect(root/"registry.sqlite3")) as db:
                self.assertNotIn("cost_benchmark",evidence.load(db,ident)["value"]["report"])

        with self.assertRaises(ValueError):frozen_inputs([replace(u[0],source="changed"),*u[1:]],snaps,report)
        with self.assertRaises(ValueError):frozen_inputs(u,snaps[:1],report)
    def test_offline_no_new_requests(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):HistoricalBatch(root,{},offline=True)
