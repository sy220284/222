"""Explicit complete-pool inputs for short-term sentiment. No missing-as-zero."""
from dataclasses import dataclass
from datetime import date
from math import isfinite
from .domain import symbol

@dataclass(frozen=True)
class Pool:
    day: date
    boards: dict[str,int]
    broken: frozenset[str]
    complete: bool
    source: str
    def __post_init__(self):
        if not self.source or any(not isinstance(v,int) or v<1 for v in self.boards.values()):
            raise ValueError("涨停池数据不合法")
        for key in set(self.boards)|self.broken: symbol(key)
        if set(self.boards)&self.broken: raise ValueError("封板和炸板池重叠")

def sentiment(previous,current,returns):
    if previous.day>=current.day or not(previous.complete and current.complete):
        raise ValueError("需要前后两个完整、按交易日顺序的涨停池")
    if any(not isfinite(v) for v in returns.values()):
        raise ValueError("收益必须为有限数值")
    cohorts={}
    for code,count in previous.boards.items():
        cohorts.setdefault(count,[]).append(code)
    promotion={str(n):sum(current.boards.get(c,0)==n+1 for c in codes)/len(codes) for n,codes in sorted(cohorts.items())}
    codes=set(previous.boards);connected=codes&returns.keys()
    premium_codes={c for c,n in previous.boards.items() if n>=2}
    def avg(cs):
        return sum(returns[c] for c in cs)/len(cs) if cs and cs<=returns.keys() else None
    max_board=max(current.boards.values(),default=0)
    return {"date":current.day.isoformat(),"source":[previous.source,current.source],"promotion":promotion,
            "limit_up_count":len(current.boards),"broken_count":len(current.broken),
            "broken_rate":len(current.broken)/(len(current.boards)+len(current.broken)) if current.boards or current.broken else None,
            "highest_board":max_board,"missing_ladder":sorted(set(range(1,max_board+1))-set(current.boards.values())),
            "previous_limit_up_return":avg(codes),"consecutive_premium":avg(premium_codes),
            "return_coverage":len(connected)/len(codes) if codes else None}
