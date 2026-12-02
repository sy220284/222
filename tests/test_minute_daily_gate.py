import unittest,importlib.util
from datetime import date,datetime,timedelta
from dataclasses import replace
from tempfile import TemporaryDirectory
from alphastock.domain import Series,Bar
from alphastock.evidence import series_payload
from alphastock.minute_strategy import run
from alphastock.workspace import Workspace
from test_upstream_workflows import mcp_call

@unittest.skipUnless(importlib.util.find_spec("polars"),"intraday extra unavailable")
class MinuteDailyGateTests(unittest.TestCase):
    def test_previous_session_gate_before_ranking_and_prefix_invariance(self):
        dates=[date.fromisoformat(d) for d in ("2024-03-26","2024-03-27","2024-03-28","2024-03-29")]
        low,high="000001.SZ","600519.SH"
        def series(ticker,values):
            return Series(ticker,"hfq",dates[len(values)-1],"fixture",
                tuple(Bar(d,p,p,p,p,10000,False) for d,p in zip(dates,values)))
        a=series(low,[10,11,9,100]);b=series(high,[10,9,20,1])
        bars=[]
        for d in dates[2:]:
            start=datetime.fromisoformat(str(d)+"T09:30:00+08:00")
            for ticker,prices in ((low,(10,11,11)),(high,(10,12,12))):
                for i,p in enumerate(prices):
                    bars.append({"ticker":ticker,"start":(start+timedelta(minutes=i)).isoformat(),
                        "end":(start+timedelta(minutes=i+1)).isoformat(),"open":p,"high":p,"low":p,"close":p,
                        "volume":10000,"amount":10000*p,"suspended":False,"limit_up":15,"limit_down":5,"source":"fixture"})
        strategy={"quantity":100,"buy_conditions":[{"left":"price","op":"cross_up","right":"field:vwap"}],
                  "buy_daily_conditions":[{"left":"close","op":">","right":"field:close","rightDays":1}],
                  "buy_rank":{"field":"pct_from_open","direction":"desc","limit":1}}
        history={"calendar_source":"fixture","sessions":list(map(str,dates)),
                 "series":[series_payload(a),series_payload(b)]}
        payload={"bars":bars,"strategy":strategy,"daily_history":history,"parameters":{"slippage":0}}
        with TemporaryDirectory() as td:
            w=Workspace(td);result=mcp_call(w,"minute-strategy",payload)
            self.assertEqual(result["evidence_digest"],w.dispatch("minute-strategy",payload)["evidence_digest"])
        self.assertEqual([(s["symbol"],s["known_at"][:10]) for s in result["signals"]],
                         [(low,str(dates[2])),(high,str(dates[3]))])
        self.assertEqual([r["status"] for r in result["screening"] if r["symbol"]==high],
                         ["daily_filter_unmatched","selected"])
        prefix=run({**payload,"bars":bars[:6]})
        self.assertEqual(prefix["signals"],result["signals"][:1])
        changed={**history,"series":[series_payload(series(low,[10,11,100,1])),series_payload(series(high,[10,9,1,100]))]}
        modified=run({**payload,"bars":bars[:6],"daily_history":changed})
        self.assertEqual(prefix["signals"],modified["signals"])
        self.assertEqual(prefix["daily_filter"],modified["daily_filter"])
        missing={**history,"series":[series_payload(a.prefix(dates[1])),series_payload(b)]}
        incomplete=run({**payload,"daily_history":missing})
        self.assertEqual(next(r for r in incomplete["daily_filter"] if r["symbol"]==low and r["trade_date"]==str(dates[3]))["status"],"unknown")
        with self.assertRaisesRegex(ValueError,"前一交易日"):
            run({**payload,"daily_history":{**history,"sessions":list(map(str,dates[2:])),"series":[]}})
        with self.assertRaisesRegex(ValueError,"交易日缺口"):
            run({**payload,"daily_history":{**history,"series":[series_payload(replace(a,bars=(a.bars[0],*a.bars[2:]))),series_payload(b)]}})
        from alphastock.minute_daily_gate import frozen_window
        self.assertEqual(frozen_window(history,[dates[2]]),frozen_window(changed,[dates[2]]))
