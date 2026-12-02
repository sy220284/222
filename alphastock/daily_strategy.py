"""Shared causal target semantics for all daily strategy families."""
from .backtest import ma_cross

def targets(series,kind,value):
    if kind=="ma":
        return ma_cross(series,*value)
    if kind=="conditions":
        from .daily_signals import targets as condition_targets
        return condition_targets(series,value)
    if kind=="dsl":
        from .factors import compute
        if not isinstance(value,str) or not value.strip():
            raise ValueError("DSL候选表达式无效")
        if series.basis!="hfq" or series.missing_suspended_sessions:
            raise ValueError("历史策略要求后复权及完整停牌日期覆盖")
        values=compute(series,value)
        return {bar.day:int(v>0) for bar,v in zip(series.bars,values,strict=True)
                if v is not None and bar.suspended is False}
    raise ValueError("未知日线策略类型")

def last_confirmed_before(signals,day):
    """Unknown observations do not overwrite the previously confirmed target."""
    known=[d for d in signals if d<day]
    return signals[max(known)] if known else None
