# SPDX-License-Identifier: MIT
"""MIT upstream compiler extracted from tick-stock-panel backend/app/strategy/custom_signals.py.
Pinned a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f. See LICENSE.tick-stock-panel.
Adaptation: numeric fields are limited to the local materialized panel; validation is strict.
"""
from __future__ import annotations
import polars as pl
from math import isfinite

FIELDS=frozenset({"open","high","low","close","volume","amount","prev_close","change_pct","amplitude",
                  "ma5","ma10","ma20","ma30","ma60","ema5","ema10","ema20","ema30","ema60",
                  "macd_dif","macd_dea","macd_hist","rsi_6","rsi_14","rsi_24","atr_14","vol_ma5","vol_ma10"})
OPS={">",">=","<","<=","==","!="}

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
def _string_ext_fields():
    return frozenset()

def _parse_right(right,*,string_mode=False):
    if isinstance(right,str) and right.startswith("field:") and right[6:] in FIELDS:
        return ("field",right[6:])
    if type(right) in (int,float) and isfinite(right):
        return ("const",float(right))
    raise ValueError("右值须为有限数值或已支持的 field:字段")

def _col(name: str, days: int = 0) -> pl.Expr:
    """构造列表达式; days>0 时取 N 个交易日前的值 (按 symbol 分组 shift)。"""
    expr = pl.col(name)
    if days > 0:
        expr = expr.shift(days).over("symbol")
    return expr

def validate_conditions(conditions):
    if not isinstance(conditions,list) or not 1<=len(conditions)<=8:
        raise ValueError("日线条件须为1—8条")
    for c in conditions:
        if not isinstance(c,dict) or not {"left","op","right"}<=set(c) or set(c)-{"left","op","right","leftDays","rightDays"}:
            raise ValueError("日线条件字段无效")
        if c["left"] not in FIELDS or c["op"] not in OPS:
            raise ValueError("日线条件字段或运算符不支持")
        kind,_=_parse_right(c["right"])
        for key in ("leftDays","rightDays"):
            n=c.get(key,0)
            if type(n) is not int or not 0<=n<=60:
                raise ValueError("日期偏移须为0—60的整数")
        if kind=="const" and c.get("rightDays",0):
            raise ValueError("常量右值不支持日期偏移")

def build_overlay_expr(conditions: list[dict]) -> pl.Expr | None:
    """把叠加条件编译成一条 AND 组合的布尔表达式 (无 csg_ 前缀, 不落盘)。

    与 build_expressions 同一套编译件 (_OP_BUILDERS/_parse_right/_col);
    日期偏移 (leftDays/rightDays) 与自定义信号同口径, 按 symbol 分组 shift。
    条件已被 validate_overlay_conditions 拦过一遍, 这里编译失败直接抛
    ValueError (fail-closed, 不静默跳过 — 静默跳过等于悄悄放宽过滤,
    与硬过滤语义冲突)。
    null 语义: 表达式不做 fill, 由调用方统一 fill_null(False)
    (缺数据日不入选)。
    """
    if not conditions:
        return None
    string_fields = _string_ext_fields()
    parts: list[pl.Expr] = []
    for c in conditions:
        left, op = c["left"], c["op"]
        is_str = left in string_fields
        kind, val = _parse_right(c["right"], string_mode=is_str)
        left_days = int(c.get("leftDays", 0) or 0)
        right_days = int(c.get("rightDays", 0) or 0)
        right_expr = _col(val, right_days) if kind == "field" else val
        parts.append(_OP_BUILDERS[op](_col(left, left_days), right_expr))
    combined = parts[0]
    for p in parts[1:]:
        combined = combined & p
    return combined

def overlay_missing_columns(conditions: list[dict], columns) -> list[str]:
    """叠加条件引用、且不在 columns 里的根字段 (供 fail-closed 检查)。"""
    if not conditions:
        return []
    missing: list[str] = []
    have = set(columns)
    for c in conditions:
        left = str(c.get("left", ""))
        if left and left not in have and left not in missing:
            missing.append(left)
        right = c.get("right")
        if isinstance(right, str) and right.startswith("field:"):
            col = right[len("field:"):]
            if col and col not in have and col not in missing:
                missing.append(col)
    return missing
