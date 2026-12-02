"""Application layer: CLI, local Web and MCP all use the same implementations."""
from datetime import date
from .analysis import report
from .waves import candidates
from .screening import screen
from .backtest import run,ma_cross
from .walkforward import walkforward
from .market import Pool,sentiment
from .portfolio import risk

class Workbench:
    def __init__(self,adjusted,raw=None,benchmarks=None):
        if not adjusted: raise ValueError("没有研究数据")
        self.adjusted=adjusted;self.raw=raw or {};self.benchmarks=benchmarks or {}
    def catalog(self):
        return [{"symbol":k,"as_of":s.as_of.isoformat(),"last_bar":s.bars[-1].day.isoformat(),"basis":s.basis,
                 "source":s.source,"bars":len(s.bars),"raw_available":k in self.raw} for k,s in sorted(self.adjusted.items())]
    def _get(self,ticker,as_of=None):
        s=self.adjusted[ticker.upper()]
        return s.prefix(date.fromisoformat(as_of)) if as_of else s
    def _benchmark(self,ticker,as_of=None):
        if ticker.upper() in self.benchmarks:
            s=self.benchmarks[ticker.upper()]
            return s.prefix(date.fromisoformat(as_of)) if as_of else s
        return self._get(ticker,as_of)
    def analyze(self,ticker,as_of=None,benchmark=None,sector=None):
        s=self._get(ticker,as_of);b=self._benchmark(benchmark,s.as_of.isoformat()) if benchmark else None
        out=report(s,b)
        out["wave_candidates"]=candidates(s)
        from .multiscale import analyze_scales
        out["multi_scale"]=analyze_scales(s,b,self._benchmark(sector,s.as_of.isoformat()) if sector else None)
        from .go_stock import divergence
        from .analysis import rsi,ema
        prices=[v.close for v in s.bars];days=[v.day for v in s.bars]
        out["divergences"]={"rsi":divergence(prices,rsi(prices),days),"macd_dif":divergence(prices,[u-v if u is not None and v is not None else None for u,v in zip(ema(prices,12),ema(prices,26))],days)}
        out["chart"]=[{"day":v.day.isoformat(),"open":v.open,"high":v.high,"low":v.low,"close":v.close,"volume":v.volume} for v in s.bars]
        return out
    def technical(self,ticker,as_of=None):
        from .technical import technical_snapshot
        s=self._get(ticker,as_of)
        raw=self.raw.get(s.ticker)
        return technical_snapshot(s,raw.prefix(s.as_of) if raw is not None else None)
    def screen(self,as_of=None,limit=20,conditions=None):
        pool=[self._get(t,as_of) for t in self.adjusted]
        result=screen(pool,limit if conditions is None else 1000)
        if conditions is not None:
            from .daily_signals import evaluate
            evaluated=evaluate(pool,conditions)
            latest={r['symbol']:r for r in evaluated['rows'] if r['day']==result['as_of']}
            result['picks']=[r for r in result['picks'] if latest.get(r['symbol'],{}).get('matched')][:limit]
            result['conditions']=conditions;result['condition_algorithm']=evaluated['algorithm']
        return result
    def daily_signals(self,ticker,conditions,as_of=None):
        from .daily_signals import evaluate
        return evaluate([self._get(ticker,as_of)],conditions)
    def _pair(self,ticker,as_of):
        s=self._get(ticker,as_of)
        raw=self.raw.get(s.ticker)
        if raw is None: raise ValueError("没有用于成交的原始行情")
        return raw.prefix(s.as_of),s
    def backtest(self,ticker,as_of=None,short=5,long=20,configuration=None):
        from .settlement import CorporateAction
        cfg=dict(configuration or {})
        if not set(cfg)<={"actions","execution","conditions"}:raise ValueError("未知回测配置")
        opts=dict(cfg.get("execution",{}))
        if not set(opts)<={"capital","commission","stamp","slippage","max_open_participation","transfer","dividend_tax_mode"}:raise ValueError("未知撮合参数")
        raw,s=self._pair(ticker,as_of)
        from .daily_signals import targets
        signal=targets(s,cfg["conditions"]) if "conditions" in cfg else ma_cross(s,short,long)
        result=run(raw,s,signal,actions=[CorporateAction.from_payload(e) for e in cfg.get("actions",[])],**opts)
        if "conditions" in cfg:
            from .daily_signals import UPSTREAM
            result["signal_definition"]={"algorithm":UPSTREAM,"conditions":cfg["conditions"]}
        return result
    def walkforward(self,ticker,as_of=None,train=120,test=30,configuration=None):
        from .settlement import CorporateAction
        cfg=dict(configuration or {})
        if not set(cfg)<={"actions","execution","parameters","expressions","holdout"}:raise ValueError("未知滚动回测配置")
        cfg["actions"]=[CorporateAction.from_payload(e) for e in cfg.get("actions",[])]
        raw,s=self._pair(ticker,as_of)
        return walkforward(raw,s,train,test,**cfg)
    def portfolio(self,weights,as_of=None,benchmark=None):
        return risk({t:self._get(t,as_of) for t in weights},weights,self._benchmark(benchmark,as_of) if benchmark else None)

    def forecast(self,ticker,as_of=None,horizon=5):
        from .forecast import historical_distribution
        return historical_distribution(self._get(ticker,as_of),horizon)
    def dispatch(self,name,arguments):
        # No arbitrary methods, file paths, subprocesses or order submission.
        methods={"catalog":self.catalog,"daily-signals":self.daily_signals,"analyze":self.analyze,"technical":self.technical,"screen":self.screen,"backtest":self.backtest,
                 "walkforward":self.walkforward,"portfolio":self.portfolio,"forecast":self.forecast}
        if name not in methods: raise ValueError("未知或未授权工具")
        return methods[name](**arguments)
