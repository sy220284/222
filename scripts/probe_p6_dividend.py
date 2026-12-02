"""Real cash dividend with independently disclosed issuer terms."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
import argparse
from alphastock.historical_batch import HistoricalBatch
from alphastock.baostock_dividends import fetch_dividends
from alphastock.p6_market import daily_pair
from alphastock.backtest import run
from alphastock.portfolio_execution import rebalance
from alphastock.p5_validation import digest
from alphastock.rules import money
from alphastock.settlement import CorporateAction

T="000001.SZ";START=date(2025,6,3);END=date(2025,6,20)
EX=date(2025,6,12);RECORD=date(2025,6,11);CASH=.362
MANIFEST={"symbol":T,"start":str(START),"end":str(END),"ex":str(EX),"record":str(RECORD),"cash_per_share":CASH,
          "issuer":"https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=11161352&stockid=000001",
          "scope":"2024年度末期实施公告，实际原始/复权价与现金权益，模拟持有并次日卖出"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--checkpoint",required=True);args=p.parse_args()
    with HistoricalBatch(args.checkpoint,MANIFEST,log=lambda x:print(x,flush=True)) as batch:
        cal=batch.calendar(START,END);days=[date.fromisoformat(x) for x in cal["sessions"]]
        adj=batch.series(T,"hfq",START,END);life=batch.lifecycle(T)
        terms=CorporateAction(EX,CASH,1,MANIFEST["issuer"],EX,None,RECORD)
        actions,evidence=fetch_dividends(T,days,batch.session,issuer_terms=(terms,))
        print(json.dumps({"events":[{"day":str(a.day),"record_day":str(a.record_day),"payment_day":str(a.payment_day),
            "cash":a.cash_per_share,"share_multiplier":a.share_multiplier} for a in actions],"provider_digest":evidence["provider_digest"]},ensure_ascii=False),flush=True)
        if len(actions)!=1:raise ValueError("固定分派样本缺唯一公司行动")
        a=actions[0]
        if (a.day,a.record_day,a.payment_day,a.cash_per_share,a.share_multiplier)!=(EX,RECORD,EX,CASH,1):
            raise ValueError("BaoStock分派与公开实施公告不符")
        rows=batch.session.rows("query_history_k_data_plus","sz.000001",
                 "date,code,open,high,low,close,preclose,volume,amount,adjustflag,tradestatus,isST",
                 start_date=str(START),end_date=str(END),frequency="d",adjustflag="3")
        raw,receipt=daily_pair(T,rows,adj,days,life,actions)
    opts={"capital":100000,"slippage":0,"dividend_tax_mode":"cn_personal_cash_dividend"}
    s=run(raw,adj,{days[0]:1,RECORD:0},actions=actions,**opts)
    g=rebalance({T:raw},{T:adj},{days[0]:{T:1},RECORD:{}},actions={T:actions},**opts)
    buys=[o for o in s["orders"] if o["status"]=="filled" and o["side"]=="buy"]
    sells=[o for o in s["orders"] if o["status"]=="filled" and o["side"]=="sell"]
    if len(buys)!=1 or len(sells)!=1 or sells[0]["date"]!=str(EX) or buys[0]["shares"]!=sells[0]["shares"]:
        raise ValueError("实际行情模拟买卖未完成")
    q=buys[0]["shares"];gross=money(Decimal(q)*Decimal(str(CASH)));tax=money(gross*Decimal(".20"))
    assert s["dividend_tax_paid"]==float(tax) and g["dividend_tax_paid"]==float(tax)
    assert s["cash"]==g["cash"] and s["cash_receivable"]==0 and s["shares"]==0
    assert any(e["type"]=="cash_payment" and e["day"]==str(EX) and e["cash_credit"]==float(gross) for e in s["corporate_actions"])
    report={"manifest":MANIFEST,"days":len(days),"shares":q,"cash_dividend":float(gross),"dividend_tax":float(tax),
            "ending_cash":s["cash"],"net_return":s["net_return"],"events":s["corporate_actions"],
            "tax_records":s["dividend_tax_records"],"orders":s["orders"],"provider_digest":evidence["provider_digest"],"raw_receipt":receipt,
            "calendar_digest":digest(cal),"dividend_evidence":evidence,"production_allowed":False}
    (Path(args.checkpoint)/"report.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False),flush=True)
if __name__=="__main__":main()
