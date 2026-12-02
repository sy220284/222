"""Explicit native Tivelo snapshot interop; no TSP application startup."""
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import os
import re
from .domain import Bar, Series, symbol
from . import evidence, providers, p1data

CN = ZoneInfo("Asia/Shanghai")

def _digest(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("Tivelo 快照摘要无效")
    return value

def read_snapshot(root, snapshot_id, instrument_id, ticker, basis, start, as_of, sessions):
    """Consume the original Tivelo reader and keep the complete native evidence."""
    from tivelo_data import DataEngine
    from tivelo_contracts.data import BarQuery, HistoryQuery
    ticker = symbol(ticker)
    _digest(snapshot_id)
    if basis not in {"raw", "hfq"} or start > as_of:
        raise ValueError("Tivelo 历史快照只支持原始价或后复权；日期须递增")
    if not isinstance(instrument_id, str) or not instrument_id:
        raise ValueError("必须指定原生证券标识")
    root = Path(root).expanduser().resolve()
    if not (root / "index.sqlite3").is_file():
        raise ValueError("指定 Tivelo 数据湖没有已发布的索引")
    begin = datetime.combine(start, time.min, CN)
    end = datetime.combine(as_of + timedelta(days=1), time.min, CN)
    cutoff = end - timedelta(microseconds=1)
    with DataEngine(root).open_reader(snapshot_id) as reader:
        if reader.manifest.snapshot_id != snapshot_id:
            raise ValueError("原生快照标识冲突")
        versions = [v for v in reader.datasets if v.contents.record_type == "bar"
                    and v.contents.price_basis == basis and v.contents.scope is not None
                    and instrument_id in v.contents.scope.instrument_ids
                    and v.contents.scope.market_id == "cn.equity"
                    and v.contents.scope.asset_class == "equity"
                    and "1d" in v.contents.scope.timeframes]
        if len(versions) != 1:
            raise ValueError("快照缺少唯一的 A 股日线数据版本")
        version = versions[0]
        instruments = []
        for moment in (begin, cutoff):
            result = reader.instruments(HistoryQuery(instrument_ids=(instrument_id,),
                                                     effective_at=moment, as_of=moment))
            if len(result) != 1:
                raise ValueError("缺少原生证券历史身份，拒绝猜测代码映射")
            ins = result[0]
            if (ins.instrument_id != instrument_id or ins.display_symbol != ticker
                    or ins.market_id != "cn.equity" or ins.asset_class != "equity"
                    or ins.quote_currency != "CNY" or ins.timezone != "Asia/Shanghai"):
                raise ValueError("Tivelo 证券身份或市场口径不一致")
            instruments.append(ins.model_dump(mode="json"))
        native = reader.bars(BarQuery(instrument_ids=(instrument_id,), timeframe="1d",
                                      start=begin, end=end, as_of=cutoff, price_basis=basis))
        rows = []
        for b in native:
            if (b.instrument_id != instrument_id or b.timeframe != "1d"
                    or b.price_basis != basis or b.quantity_unit != "share"
                    or b.quote_currency != "CNY" or not b.is_final
                    or not start <= b.trading_date <= as_of
                    or b.bar_end > cutoff or b.available_at > cutoff
                    or b.source_id not in version.contents.source_ids):
                raise ValueError("Tivelo 原生行情标识、时点或单位冲突")
            rows.append(Bar(b.trading_date, float(b.open), float(b.high),
                            float(b.low), float(b.close), float(b.volume),
                            amount=None if b.turnover is None else float(b.turnover)))
        if not rows:
            raise ValueError("原生快照在指定历史截至日没有可见日线")
        series = Series(ticker, basis, as_of, "Tivelo Data:" + ",".join(version.contents.source_ids),
                        tuple(sorted(rows, key=lambda row: row.day)), version.version_id)
        coverage = p1data.series_coverage(series, start, as_of, sessions)
        scope = version.contents.scope
        historical_identity = any(v.contents.record_type == "instrument"
                                  and v.contents.knowledge_basis == "historical_versions"
                                  and v.contents.coverage.status == "complete"
                                  for v in reader.datasets)
        timely = all(b.available_at.astimezone(CN).date() <= b.trading_date for b in native)
        eligible = (version.contents.knowledge_basis == "historical_versions"
                    and historical_identity and timely and version.contents.coverage.status == "complete"
                    and scope.start <= begin and scope.end >= end
                    and coverage["status"] == "complete_calendar_coverage")
        receipt = {"snapshot": reader.manifest.model_dump(mode="json"),
                   "dataset": version.model_dump(mode="json"), "instruments": instruments,
                   "rows": [b.model_dump(mode="json") for b in native],
                   "coverage": coverage, "same_session_availability": timely,
                   "historical_identity": historical_identity,
                   "eligible_for_activation": eligible,
                   "execution_evidence": "not_supplied"}
    return series, receipt

def execute(workspace, args):
    root = os.environ.get("ALPHASTOCK_TIVELO_ROOT")
    if not root:
        raise ValueError("启动时尚未配置 ALPHASTOCK_TIVELO_ROOT")
    if not (Path(root).expanduser() / "index.sqlite3").is_file():
        raise ValueError("指定 Tivelo 数据湖没有已发布的索引")
    try:
        import tivelo_data
        import tivelo_contracts
    except ModuleNotFoundError as exc:
        raise ImportError("请安装固定 TSP 源码内的 Tivelo Data 和 Contracts") from exc
    start, end = date.fromisoformat(args["start"]), date.fromisoformat(args["as_of"])
    providers._completed(end)
    if start > end:
        raise ValueError("日期范围无效")
    sessions = providers.calendar(start, end)
    series, receipt = read_snapshot(root, args["snapshot_id"], args["instrument_id"],
                                    args["ticker"], args["basis"], start, end, sessions)
    with closing(evidence.connect(workspace.path)) as db:
        native_digest = evidence.store(db, "tivelo-native-snapshot", receipt)
        series_digest = evidence.store(db, "series", evidence.series_payload(series))
    activate = args.get("activate", False) and receipt["eligible_for_activation"]
    catalog = workspace.save([series]) if activate else workspace.catalog()
    return {"catalog": catalog, "activated": activate,
            "eligible_for_activation": receipt["eligible_for_activation"],
            "status": "available" if activate else "archived_not_activated",
            "coverage": receipt["coverage"], "native_snapshot_id": args["snapshot_id"],
            "native_dataset_version": series.dataset_version, "native_evidence_digest": native_digest,
            "series_digest": series_digest, "execution_evidence": "not_supplied"}
