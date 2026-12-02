"""Shared A-share simulated execution fees and quantities.

All money is Decimal, rounded to cents. Minute partial fills of a single
order accumulate the same commission minimum and rounded tax/transfer.
Different daily orders are independent.
"""
from dataclasses import dataclass
from decimal import Decimal
from .rules import money,stamp_rate,transfer_rate,buy_quantity,quantity_grid

ZERO=Decimal("0")
@dataclass(frozen=True)
class Fees:
    commission:Decimal
    stamp:Decimal
    transfer:Decimal
    @property
    def total(self):return self.commission+self.stamp+self.transfer
    def payload(self):
        return {"commission":float(self.commission),"stamp":float(self.stamp),"transfer":float(self.transfer),"fee":float(self.total)}

def cumulative_fees(ticker,day,side,gross,commission=.0003,stamp=None,transfer=None):
    if side not in ("buy","sell") or not isinstance(gross,Decimal) or not gross.is_finite() or gross<0:
        raise ValueError("成交金额或方向无效")
    rates=[Decimal(str(v)) for v in (commission,stamp,transfer) if v is not None]
    if any(not x.is_finite() or not ZERO<=x<1 for x in rates):raise ValueError("费用费率无效")
    if gross==0:return Fees(ZERO,ZERO,ZERO)
    tax=money(gross*(Decimal(str(stamp)) if stamp is not None else stamp_rate(day))) if side=="sell" else ZERO
    tr=money(gross*(Decimal(str(transfer)) if transfer is not None else transfer_rate(ticker,day)))
    return Fees(max(Decimal("5"),money(gross*Decimal(str(commission)))),tax,tr)

def fill_fees(ticker,day,side,quantity,price,commission=.0003,stamp=None,transfer=None,prior_gross=ZERO):
    if type(quantity) is not int or quantity<=0 or not isinstance(price,Decimal) or not price.is_finite() or price<=0:
        raise ValueError("成交数量或价格无效")
    old=cumulative_fees(ticker,day,side,prior_gross,commission,stamp,transfer)
    new=cumulative_fees(ticker,day,side,prior_gross+quantity*price,commission,stamp,transfer)
    return Fees(new.commission-old.commission,new.stamp-old.stamp,new.transfer-old.transfer)

def affordable_buy(ticker,requested,cash,price,fee):
    """Binary search the legal quantity grid; no one-share decrement loops."""
    if cash<0 or price<=0:return 0
    q=buy_quantity(ticker,min(requested,int(cash/price)))
    minimum,step=quantity_grid(ticker)
    if q<minimum:return 0
    low,high=0,(q-minimum)//step
    best=0
    while low<=high:
        mid=(low+high)//2;n=minimum+mid*step
        if n*price+fee(n).total<=cash:best=n;low=mid+1
        else:high=mid-1
    return best
