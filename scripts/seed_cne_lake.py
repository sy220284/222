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
# Explicitly synthetic contract-boundary fixture, isolated from actual bars.
from cnequity.domain.pit import normalize_pit_storage_columns
def vintage(d,value,kind):
    ts=datetime.combine(d,datetime.min.time(),tzinfo=timezone.utc)
    return {"symbol":"000001.SZ","report_period":"2024Q1","statement_type":"income","item_code":"revenue","item_value":value,
            "announce_date":d,"consolidation":"consolidated","vintage_kind":kind,"evidence":2,
            "source":"p1_contract_fixture","data_version":"v2","fetched_at":ts,"available_at":ts,"source_published_at":ts,"observed_at":ts}
pit=pl.DataFrame([vintage(date(2024,4,20),100.,"original"),vintage(date(2025,3,15),90.,"correction")])
pit=validate_dataframe(normalize_pit_storage_columns(pit,"financial_statement_items"),"financial_statement_items")
publish_frames(cfg,{"daily_bars":frame,"financial_statement_items":pit},run_id="real-baostock-probe",message="Actual BaoStock raw bars plus separate PIT contract fixture")
p=Path("configs/cnequity.probe.toml");p.parent.mkdir(exist_ok=True)
p.write_text('[data]\nroot = "'+root.as_posix()+'"\n[tdx_protocol]\nenabled = false\nallow_mock = false\n')
print("Published actual BaoStock records:",len(s.bars))
