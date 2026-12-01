"""Shared daily-bar contract. Dates denote completed China-market sessions."""
from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite
import re
from numbers import Real

def finite_number(x):
    return isinstance(x,Real) and not isinstance(x,bool) and isfinite(x)

def symbol(value: str) -> str:
    if not isinstance(value,str):raise ValueError("证券代码须为字符串")
    value = value.upper()
    if not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", value):
        raise ValueError("证券代码须为六位数字.交易所（SH/SZ/BJ）")
    return value

@dataclass(frozen=True)
class Bar:
    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    # Explicit execution evidence. None means unavailable.
    suspended: bool | None = None
    limit_up: float | None = None
    limit_down: float | None = None
    amount: float | None = None
    unlimited: bool = False
    opening_volume: float | None = None
    def __post_init__(self):
        if type(self.day) is not date:raise ValueError("日线日期必须为交易日日期")
        if self.suspended is not None and type(self.suspended) is not bool:raise ValueError("停牌状态必须为布尔或未知")
        if not all(finite_number(x) and x > 0 for x in (self.open,self.high,self.low,self.close)):
            raise ValueError("价格必须为有限正数")
        if self.high < max(self.open,self.close,self.low) or self.low > min(self.open,self.close):
            raise ValueError("OHLC 关系无效")
        if not finite_number(self.volume) or self.volume < 0:
            raise ValueError("成交量须为非负股数")
        if self.amount is not None and (not finite_number(self.amount) or self.amount < 0):
            raise ValueError("成交额须为非负元数")
        if type(self.unlimited) is not bool or (self.unlimited and (self.limit_up is not None or self.limit_down is not None)):
            raise ValueError("无涨跌幅状态与限价冲突")
        if self.opening_volume is not None and (not finite_number(self.opening_volume) or self.opening_volume<0):
            raise ValueError("开盘成交量无效")
        for value in (self.limit_up,self.limit_down):
            if value is not None and (not finite_number(value) or value <= 0):
                raise ValueError("涨跌停价无效")
        if self.limit_up is not None and self.limit_down is not None and self.limit_up < self.limit_down:
            raise ValueError("涨跌停价关系无效")

@dataclass(frozen=True)
class Series:
    ticker: str
    basis: str
    as_of: date
    source: str
    bars: tuple[Bar, ...]
    dataset_version: str = "unknown"
    missing_suspended_sessions: tuple[date,...] = ()
    asset_type: str = "stock"
    def __post_init__(self):
        object.__setattr__(self,"ticker",symbol(self.ticker))
        if type(self.as_of) is not date:raise ValueError("研究截至日必须为日期")
        if not isinstance(self.source,str) or not self.source.strip() or not isinstance(self.dataset_version,str) or not self.dataset_version.strip():raise ValueError("来源和版本须为非空字符串；未知版本明确标记 unknown")
        if not isinstance(self.bars,tuple) or any(not isinstance(b,Bar) for b in self.bars):raise ValueError("行情须为不可变Bar序列")
        if not isinstance(self.missing_suspended_sessions,tuple) or any(type(d) is not date for d in self.missing_suspended_sessions):raise ValueError("停牌缺失日期须为不可变日期序列")
        if self.asset_type not in ("stock","index") or (self.asset_type=="index" and self.basis!="raw"):
            raise ValueError("证券类别或指数价格口径无效")
        if self.basis not in ("raw","qfq","hfq"):
            raise ValueError("复权口径不支持")
        if not self.source or not self.bars:
            raise ValueError("无行情或来源")
        dates = [b.day for b in self.bars]
        gaps=list(self.missing_suspended_sessions)
        if gaps!=sorted(set(gaps)) or set(gaps)&set(dates) or any(d>self.as_of for d in gaps):
            raise ValueError("缺失停牌日期重复、越界或与行情重叠")
        if dates != sorted(set(dates)) or dates[-1] > self.as_of:
            raise ValueError("日期重复、乱序或超过研究截止日")
    def prefix(self, day: date):
        if type(day) is not date:raise ValueError("研究日期类型无效")
        if day > self.as_of:
            raise ValueError("研究截止日超出数据范围")
        if self.basis=="qfq" and day!=self.as_of:
            raise ValueError("前复权锚点不随切片自动重建；历史研究使用后复权或重新查询该日锚点")
        return Series(self.ticker,self.basis,day,self.source,tuple(b for b in self.bars if b.day <= day),self.dataset_version,tuple(d for d in self.missing_suspended_sessions if d<=day),self.asset_type)
