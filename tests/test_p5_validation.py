import unittest
from datetime import timedelta
from dataclasses import replace
from alphastock.p5_validation import dated_dataset,decision_rows,cost_benchmark
from alphastock.universe import membership_map
from alphastock.model_registry import admission
from test_providers_learning import sample

class RankModel:
    def predict(self,x):
        return [row[0] for row in x]

class TestP5(unittest.TestCase):
    def setUp(self):
        self.u=[sample("600519.SH"),sample("000001.SZ",2),sample("000858.SZ",4)]
        self.s=self.u[0]
        self.names=[s.ticker for s in self.u]
    def snaps(self,days,names=None):
        names=self.names if names is None else names
        return [{"index":"000300.SH","as_of":str(d),"effective_date":str(d),
                 "members":names,"expected_count":len(names),"source":"fixture"} for d in days]
    def test_dated_dataset_purges_and_reports(self):
        b=self.s.bars
        bounds=tuple(b[i].day for i in (109,159,209,259))
        dates=[b[i].day for i in range(60,259)]
        segments,audit=dated_dataset(self.u,5,self.snaps(dates),bounds,1)
        self.assertTrue(all(len(s)>=30 for s in segments))
        self.assertEqual(audit["mode"],"dated_index_membership")
        self.assertTrue(any(not d["included"] for d in audit["cross_sections"]))
        for rows,end in zip(segments,bounds,strict=True):
            self.assertTrue(all(r["label_end"]<=end for r in rows))
        with self.assertRaises(ValueError):
            dated_dataset(self.u,5,self.snaps(dates,self.names+["600036.SH"]),bounds,1)
    def test_decision_not_filtered_by_future(self):
        day=self.s.bars[-1].day
        a=decision_rows(self.u,membership_map(self.snaps([day])))
        self.assertEqual(len(a[day]),3)
    def test_cost_same_calendar_and_fees(self):
        start=self.s.bars[210].day;end=self.s.as_of
        snaps=self.snaps([start,self.s.bars[230].day])
        raw={s.ticker:replace(s,basis="raw",bars=tuple(replace(b,suspended=False,limit_up=b.open*1.1,limit_down=b.open*.9) for b in s.bars)) for s in self.u}
        cal={"source":"fixture","sessions":[str(b.day) for b in self.s.bars[210:]]}
        r=cost_benchmark(RankModel(),self.u,raw,snaps,self.s.bars[209].day,end,cal,coverage_min=1,top_k=1)
        self.assertEqual(r["decision_dates"],2)
        for key in ("strategy","equal_weight_baseline"):
            self.assertTrue(r[key]["orders"])
            self.assertEqual(r[key]["orders"][0]["day"],str(start+timedelta(days=1)))
            self.assertGreater(sum(x.get("fee",0) for x in r[key]["orders"]),0)
        self.assertAlmostEqual(r["net_excess_return"],r["strategy"]["net_return"]-r["equal_weight_baseline"]["net_return"])
        with self.assertRaises(ValueError):
            cost_benchmark(RankModel(),self.u,{},snaps,self.s.bars[209].day,end,cal)
        bad=dict(raw);bad[self.names[0]]=replace(raw[self.names[0]],bars=tuple(replace(b,limit_up=None) for b in raw[self.names[0]].bars))
        with self.assertRaises(ValueError):
            cost_benchmark(RankModel(),self.u,bad,snaps,self.s.bars[209].day,end,cal)
    def test_negative_rank_and_cost_rejected(self):
        report={"test":{"mae":.02,"baseline_mae":.03,"direction_accuracy":.6,"ic":.1,
                        "interval_coverage":.9,"rank_ic":{"mean":-.1,"dates":20}},
                "split":{"test_samples":500},"coverage":{"mode":"dated_index_membership"},
                "cost_benchmark":{"net_excess_return":-.01}}
        self.assertEqual(admission(report)["status"],"rejected")
        self.assertEqual(len(admission(report)["reasons"]),2)
