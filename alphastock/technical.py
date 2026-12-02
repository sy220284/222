"""P2: shared-contract adapter for the unmodified upstream factor engine."""
from dataclasses import asdict
from math import isfinite
from statistics import stdev
from .analysis import indicators,ema
from .domain import Series

UPSTREAM="ZhuLinsen/daily_stock_analysis@ff704a7e28b85d27172b851527d3f75f681d1ef8"

def technical_snapshot(s:Series,raw:Series|None=None):
    try:
        import pandas as pd
        from .vendor.dsa_quant_factors import compute_quant_factors
    except ImportError as exc:
        raise RuntimeError("量化技术引擎依赖未安装，请安装 alphastock-222[technical]") from exc
    n=len(s.bars)
    frame=pd.DataFrame([{"date":b.day,"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume} for b in s.bars])
    q=asdict(compute_quant_factors(frame,s.ticker))
    if q["bars_analyzed"]!=n:raise RuntimeError("上游分析条数与已验证输入不一致")
    basic=indicators(s)
    basic.update({f"ema{p}":ema([b.close for b in s.bars],p)[-1] for p in (12,26)})
    # Upstream has neutral/zero defaults when its 20-bar gate is not met.
    # They are placeholders, not measured factors. Preserve availability explicitly.
    meta={"code","bars_analyzed","current_price","sufficient_data"}
    if n<20:
        for k in q:
            if k not in meta:q[k]=None
    else:
        for k,min_n in {"prev_boll_bandwidth_pct":21,"boll_squeeze_prior":21,"boll_squeeze_breakout":21,
                         "donchian_high_20":21,"donchian_low_20":21,"atr_trailing_stop_long":21,
                         "atr_trailing_stop_breached":21,"adx_14":28,"plus_di_14":28,"minus_di_14":28,
                         "adx_regime":28,"adx_direction":28,"roc_20_pct":21,"roc_60_pct":61,
                         "hv_20_annualized_pct":21,"vcp_contraction_ratio":31,"max_drawdown_60_pct":60,
                         "dist_from_high_60_pct":60,"sharpe_60":60}.items():
            if n<min_n:q[k]=None
        if not any(b.volume>0 for b in s.bars):
            for k in ("obv","obv_ma20","obv_trend","obv_divergence","vwap_20","vwap_bias_pct","mfi_14","mfi_status"):q[k]=None
        if not any(b.volume>0 for b in s.bars[-20:]):
            for k in ("obv_trend","obv_divergence","vwap_20","vwap_bias_pct"):q[k]=None
        if q["mfi_14"] is None:q["mfi_status"]=None
        if n>=60:
            tail=s.bars[-60:]
            rets=[b.close/a.close-1 for a,b in zip(tail,tail[1:])]
            if stdev(rets)<=1e-12:q["sharpe_60"]=None
        if n<61 or q["mfi_14"] is None or q["adx_14"] is None or q["obv_trend"] is None:
            q["quant_composite_score"]=None
    for k,v in q.items():
        if isinstance(v,float) and not isfinite(v):q[k]=None
    # Upstream's daily typical-price weighted proxy is not turnover-derived VWAP.
    q["vwap_typical_proxy20"]=q.pop("vwap_20")
    exact=None;status="missing_raw_amount_or_volume"
    r=s if s.basis=="raw" else raw
    if r is not None:
        if r.ticker!=s.ticker or r.basis!="raw" or r.as_of!=s.as_of:raise ValueError("原始行情与研究行情证券、截止日或口径不一致")
        tail=r.bars[-20:]
        if n<20 or len(tail)<20:status="insufficient_history"
        elif [b.day for b in tail]!=[b.day for b in s.bars[-20:]]:status="unaligned_sessions"
        elif all(b.amount is not None for b in tail) and sum(b.volume for b in tail)>0:
            total_amount=sum(b.amount for b in tail)
            if total_amount<=0 or any((b.volume==0 and b.amount>0) or (b.volume>0 and b.amount==0) for b in tail):
                status="inconsistent_raw_amount_or_volume"
            else:
                exact=total_amount/sum(b.volume for b in tail);status="available"
    from .go_stock import candle_patterns,rsi_sma,UPSTREAM as pattern_version
    basic["rsi14_sma_go_stock"]=rsi_sma([b.close for b in s.bars])[-1]
    return {"candle_patterns":candle_patterns(s.bars),"pattern_algorithm":pattern_version,"symbol":s.ticker,"as_of":str(s.as_of),"last_bar":str(s.bars[-1].day),"basis":s.basis,
            "source":s.source,"dataset_version":s.dataset_version,"algorithm":UPSTREAM,
            "basic":basic,"factors":q,"raw_vwap20":{"value":exact,"status":status,"unit":"CNY/share","basis":"raw"},
            "units":{"volume":"share","amount":"CNY","roc_pct":"percent","price":"CNY/share in stated basis",
                     "upstream_atr":"EMA first-TR seed; basic ATR uses SMA seed","upstream_kdj":"partial-window seed; basic KDJ starts at nine bars","rsi14":"Wilder; rsi14_sma_go_stock is original rolling SMA convention"},
            "warnings":["上游综合评分为规则启发式，未校准为概率","筹码估算单独读取原始价供应商数据，不能由OHLCV冒充真实持仓",
                        "复权序列典型价加权代理与原始成交额VWAP不混用"],
            "missing_suspended_sessions":[str(d) for d in s.missing_suspended_sessions]}
