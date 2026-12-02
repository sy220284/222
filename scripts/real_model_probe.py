"""Real BaoStock history to native model train, test and persistence."""
from datetime import date
from tempfile import TemporaryDirectory
from alphastock.data import baostock_series
from alphastock.learning import train,predict
from alphastock.model_registry import register,infer
import json
end=date(2025,12,31)
series=[baostock_series(t,"hfq",date(2020,1,2),end) for t in ("600519.SH","000001.SZ","600036.SH","000858.SZ")]
assert all(len(s.bars)>1000 for s in series)
with TemporaryDirectory() as root:
    m,r=train(series,5,date(2022,12,30),date(2023,12,29),end,"lightgbm")
    ident=register(root,m,r)
    out=infer(root,ident,series[0])
    assert abs(out["predicted_return"]-predict(m,series[0],r)["predicted_return"])<1e-10
    print(json.dumps({"source":"BaoStock","counts":{s.ticker:len(s.bars) for s in series},"test":r["test"],"split":r["split"],"model":ident},ensure_ascii=False))
