"""Date-versioned cash-equity rules, separate from price observations.
Only supported, explicitly identified session types are derived. Official
per-session bands override the ordinary rule. No calendar-day IPO guesses.
"""
from datetime import date
from decimal import Decimal,ROUND_HALF_UP
from dataclasses import dataclass
from .domain import symbol

def money(x):
    return Decimal(str(x)).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)

def board(ticker):
    code,exchange=symbol(ticker).split(".")
    if exchange=="BJ": return "bse"
    if exchange=="SH" and code.startswith(("688","689")): return "star"
    if exchange=="SZ" and code.startswith(("300","301")): return "chinext"
    if (exchange=="SH" and code.startswith(("600","601","603","605"))) or (exchange=="SZ" and code.startswith(("000","001","002","003"))):
        return "main"
    raise ValueError("仅支持普通A股；指数/基金/CDR等应单独建立交易规则")

def quantity_grid(ticker):
    b=board(ticker)
    return (200,1) if b=="star" else (100,1) if b=="bse" else (100,100)

def buy_quantity(ticker,requested):
    minimum,step=quantity_grid(ticker)
    return minimum+(int(requested)-minimum)//step*step if requested>=minimum else 0

def sell_quantity(ticker,requested,available):
    if available<=0 or requested<=0: return 0
    if requested>=available: return available
    return buy_quantity(ticker,requested)

def stamp_rate(day):
    if day<date(2008,9,19):
        raise ValueError("2008-09-19以前印花税需提供显式历史费率")
    return Decimal("0.0005") if day>=date(2023,8,28) else Decimal("0.001")

def transfer_rate(ticker,day):
    """Both sides, on turnover; ChinaClear 2022-04-29 fee reduction."""
    if day>=date(2022,4,29):return Decimal("0.00001")
    b=board(ticker)
    if b=="bse" and day>=date(2021,11,15):return Decimal("0.000025")
    if b!="bse" and day>=date(2015,8,1):return Decimal("0.00002")
    raise ValueError("历史过户费需提供明确费率（2015-08-01以前口径不同）")

@dataclass(frozen=True)
class Band:
    upper: float|None
    lower: float|None
    unlimited: bool
    source: str

def derive_band(ticker,day,reference,*,risk_warning,session_kind):
    """reference is the exchange's price-limit reference, not yesterday's raw close.
    session_kind must come from dated listing/status/exception evidence.
    """
    b=board(ticker)
    if day<date(1996,12,16): raise ValueError("超出历史规则覆盖")
    if type(risk_warning) is not bool: raise ValueError("历史风险警示状态未知")
    if session_kind=="unlimited":
        return Band(None,None,True,"explicit exchange exception")
    if session_kind not in ("ordinary","delisting"):
        raise ValueError("未知交易阶段；老制新股等需要交易所实际限价")
    if reference is None or not Decimal(str(reference)).is_finite() or reference<=0:
        raise ValueError("缺少交易所限价参考价")
    if b=="bse":
        if day<date(2021,11,15): raise ValueError("北交所历史市场阶段不适用")
        rate=Decimal(".30")
    elif b=="star":
        if day<date(2019,7,22): raise ValueError("科创板尚未开市")
        rate=Decimal(".20")
    elif b=="chinext" and day>=date(2020,8,24):
        rate=Decimal(".20")
    else:
        rate=Decimal(".05") if risk_warning and session_kind=="ordinary" and day<date(2026,7,6) else Decimal(".10")
    ref=Decimal(str(reference))
    up=money(ref*(1+rate));down=money(ref*(1-rate))
    if up==ref: up=ref+Decimal(".01")
    if down==ref: down=max(Decimal(".01"),ref-Decimal(".01"))
    return Band(float(up),float(max(Decimal(".01"),down)),False,"dated ordinary board rule")
