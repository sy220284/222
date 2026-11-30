"""Final holdout comparison using actual history; no success threshold waived."""
from datetime import date
from tempfile import TemporaryDirectory
from alphastock.data import baostock_series
from alphastock.model_tournament import tournament
from alphastock.model_registry import register,admission
import json
end=date(2025,12,31)
series=[baostock_series(t,"hfq",date(2018,1,2),end) for t in ("600519.SH","000001.SZ","600036.SH","000858.SZ","600030.SH","000333.SZ")]
assert all(len(s.bars)>1500 for s in series)
with TemporaryDirectory() as root:
    m,r=tournament(series,5,date(2021,12,31),date(2022,12,30),date(2023,12,29),end)
    ident=register(root,m,r)
    print(json.dumps({"model_id":ident,"counts":{s.ticker:len(s.bars) for s in series},"split":r["split"],"selection":r["selection"],"test":r["test"],"admission":admission(r)},ensure_ascii=False))
