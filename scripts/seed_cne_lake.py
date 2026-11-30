"""Bounded real-data interoperability probe; not the full CNEquity acquisition test."""
from pathlib import Path
from datetime import date,datetime,timezone
import polars as pl
from cnequity.config import Config
from cnequity.storage.layout import init_data_layout
from cnequity.storage.lake_write import publish_frames
from cnequity.domain.schemas import validate_dataframe,with_provenance
from alphastock.data import baostock_series

root=Path("cne-probe-lake").resolve()
cfg=Config(data_root=root)
init_data_layout(cfg)
s=baostock_series("600519.SH","raw",date(2024,1,2),date(2024,1,31))
assert len(s.bars)>=20
frame=pl.DataFrame([{"symbol":s.ticker,"trade_date":b.day,"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":int(b.volume),"amount":b.amount,"pre_close":None} for b in s.bars],schema_overrides={"pre_close":pl.Float64})
frame=validate_dataframe(with_provenance(frame,source="baostock",data_version="v2"),"daily_bars")
publish_frames(cfg,{"daily_bars":frame},run_id="real-baostock-probe",message="Actual BaoStock raw price records")
p=Path("configs/cnequity.probe.toml");p.parent.mkdir(exist_ok=True)
p.write_text('[data]\nroot = "'+root.as_posix()+'"\n[tdx_protocol]\nenabled = false\nallow_mock = false\n')
print("Published actual BaoStock records:",len(s.bars))
