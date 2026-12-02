from datetime import date
from tempfile import TemporaryDirectory
from alphastock.workspace import Workspace
with TemporaryDirectory() as d:
    w=Workspace(d)
    r=w.dispatch("financial-analysis",{"ticker":"600519.SH","as_of":"2025-12-31","years":3})
    assert r["evidence"] and r["calculations"]["revenue_cum"]["ttm_sum"]["status"]=="ok",r
    assert all(x["published_date"]<="2025-12-31" for x in r["evidence"])
    print("FINANCIAL",len(r["evidence"]),r["status"],r["calculations"]["revenue_cum"]["ttm_sum"]["value"])
    c=w.dispatch("industry-events",{"ticker":"300750.SZ","start":"2025-01-01","as_of":"2025-12-31"})
    assert c["scanned"]>0 and c["hits"],c
    assert all(x["id"].startswith("ev-") and x["link"] for x in c["hits"])
    print("INDUSTRY",c["scanned"],len(c["hits"]),c["by_category"])
