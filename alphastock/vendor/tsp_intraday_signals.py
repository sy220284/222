# SPDX-License-Identifier: MIT
"""Extracted from tick-stock-panel backend/app/strategy/custom_signals.py.
Pinned a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f; see LICENSE.tick-stock-panel.
Adaptations: fail closed on invalid compilation and partition edges by verified
continuous execution segments, in addition to upstream symbol and date.
"""
from __future__ import annotations
import polars as pl
from .tsp_intraday_features import INTRADAY_FEATURES
TIMEFRAME_INTRADAY = "intraday"
INTRADAY_PREFIX = "csgi_"
_EDGE_GROUP = ["symbol", "date", "edge_segment"]
_OP_BUILDERS = {
    ">":   lambda c, v: c > v,
    ">=":  lambda c, v: c >= v,
    "<":   lambda c, v: c < v,
    "<=":  lambda c, v: c <= v,
    "==":  lambda c, v: c == v,
    "!=":  lambda c, v: c != v,
    # literal=True: 右值按字面量匹配, 不当正则编译 (用户输入含 .* 等也安全)
    "contains": lambda c, v: c.cast(pl.Utf8).str.contains(v, literal=True),
}

def intraday_column_name(signal_id: str) -> str:
    """盘中信号 id → 分钟帧列名(加 csgi_ 前缀)。"""
    return f"{INTRADAY_PREFIX}{signal_id}"


def _parse_right_intraday(right: object) -> tuple[str, object]:
    """盘中条件的右值: ('const', float) 或 ('field', 特征名)。"""
    if isinstance(right, (int, float)):
        return ("const", float(right))
    if not isinstance(right, str):
        raise ValueError(f"非法右值: {right!r}")
    if right.startswith("field:"):
        col = right[len("field:"):]
        if col not in INTRADAY_FEATURES:
            raise ValueError(f"盘中右值字段不在白名单: {col}")
        return ("field", col)
    try:
        return ("const", float(right))
    except ValueError:
        pass
    if right in INTRADAY_FEATURES:
        return ("field", right)
    raise ValueError(f"非法盘中右值(应为 field:特征 或数字): {right!r}")

def build_intraday_expressions(signals: list[dict]) -> dict[str, pl.Expr]:
    """把盘中信号编译为特征帧上的「条件」表达式(AND 组合, 未做上升沿)。

    表达式在 intraday_features.build_feature_frame 产出的帧上求值;
    上升沿须通过 apply_intraday_edges 在 DataFrame 层两步计算 —
    对已含 .over() 窗口的组合表达式直接 shift().over() 是窗口嵌套,
    Polars 会返回全 null。编译失败直接抛出异常。
    """
    out: dict[str, pl.Expr] = {}
    for sig in signals:
        if sig.get("enabled") is False or sig.get("timeframe") != TIMEFRAME_INTRADAY:
            continue
        parts: list[pl.Expr] = []
        for c in sig["conditions"]:
            left = pl.col(c["left"])
            kind, val = _parse_right_intraday(c["right"])
            op = c["op"]
            if op == "cross_up":
                # 前一根 bar 未满足 且 当前 bar 满足; 右值为常量时不 shift 字面量
                if kind == "field":
                    prev_ok = left.shift(1).over(_EDGE_GROUP) <= pl.col(val).shift(1).over(_EDGE_GROUP)
                    cur_ok = left > pl.col(val)
                else:
                    prev_ok = left.shift(1).over(_EDGE_GROUP) <= val
                    cur_ok = left > val
                parts.append(prev_ok & cur_ok)
            elif op == "cross_down":
                if kind == "field":
                    prev_ok = left.shift(1).over(_EDGE_GROUP) >= pl.col(val).shift(1).over(_EDGE_GROUP)
                    cur_ok = left < pl.col(val)
                else:
                    prev_ok = left.shift(1).over(_EDGE_GROUP) >= val
                    cur_ok = left < val
                parts.append(prev_ok & cur_ok)
            else:
                right = pl.col(val) if kind == "field" else val
                parts.append(_OP_BUILDERS[op](left, right))
        combined = parts[0]
        for p in parts[1:]:
            combined = combined & p
        out[intraday_column_name(sig["id"])] = combined
    return out

def apply_intraday_edges(frame: pl.DataFrame, exprs: dict[str, pl.Expr]) -> pl.DataFrame:
    """对特征帧求值盘中信号: 先算条件列, 再取「当日条件上升沿」为布尔列。

    上升沿: 条件 false→true 的那根 bar 为 true; 首根 bar(前值为 null)不触发;
    条件含 null(特征不足)视为 false。四条消费路径(监控/实盘/回测/回放)
    必须共用本函数, 保证口径一致。
    """
    if frame.is_empty() or not exprs:
        return frame
    df = frame.with_columns([e.fill_null(False).alias(n) for n, e in exprs.items()])
    return df.with_columns([
        (
            pl.col(n)
            & ~pl.col(n).shift(1).over(_EDGE_GROUP).fill_null(True)
        ).cast(pl.Boolean).alias(n)
        for n in exprs
    ])
