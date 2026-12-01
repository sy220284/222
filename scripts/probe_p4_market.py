from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from functools import lru_cache
import json,sys
from alphastock.providers import calendar
from alphastock.p4market import session,cycle,theme_reasons,theme_tree
from alphastock.p1data import daily_package
from alphastock.marketdata import _pool_raw
from alphastock.p4_ths import session as ths_session,pool as ths_pool,reasons_from_session
today=datetime.now(ZoneInfo("Asia/Shanghai")).date()
days=calendar(today-timedelta(days=30),today-timedelta(days=1))
end=days[-1]
if sys.argv[1]=="themes":
    r=theme_reasons(end)
    assert r["reasons"]
    print(json.dumps({"day":str(end),"count":len(r["reasons"]),"note":r["note"]},ensure_ascii=False))
else:
    package=lru_cache(maxsize=8)(daily_package)
    rows=[]
    ths=sys.argv[1]=="market-ths"
    loader=lru_cache(maxsize=48)(ths_pool)
    for d in days[-5:]:
        r=ths_session(d,package_loader=package,pool_loader=loader) if ths else session(d,package_loader=package)
        assert r["evidence"] and all(e["declared_total"]==e["verified_rows"] for e in r["evidence"] if e["status"]=="verified")
        assert all(e["status"]=="verified" or (e["endpoint"]=="getTopicDTPool" and e["status"]=="historical_empty_date_unverified") for e in r["evidence"])
        print(json.dumps({"day":str(d),"limit_up":r["limit_up_count"],"broken":r["broken_count"],"limit_down":r["limit_down_count"],"limit_down_status":r["limit_down_status"],"return_coverage":r["return_coverage"],"breadth":r["breadth"]},ensure_ascii=False),flush=True)
        rows.append(r)
    print(json.dumps(cycle(rows),ensure_ascii=False))
    r=theme_tree(rows[-1],reasons_from_session(rows[-1]),reasons_from_session(rows[-1],True)) if ths else theme_tree(rows[-1],theme_reasons(end),theme_reasons(days[-2]));assert r["rows"] and r["coverage"]["sample"]>0
    print(json.dumps({"theme_coverage":r["coverage"],"themes":len(r["rows"]),"focus":r["weighted_focus"]},ensure_ascii=False))
