"""Validated condition and ranking rules over upstream intraday features."""
from math import isfinite
from operator import eq, ge, gt, le, lt, ne

from .vendor.tsp_intraday_features import INTRADAY_FEATURES

FIELDS = frozenset(INTRADAY_FEATURES) - {"pct_vs_prev_close"}
COMPARISONS = {">": gt, ">=": ge, "<": lt, "<=": le, "==": eq, "!=": ne}
CROSSES = {"cross_up", "cross_down"}


def conditions(value):
    if not isinstance(value, list) or len(value) > 12:
        raise ValueError("分钟条件须为最多12项的数组")
    result = []
    for item in value:
        if (not isinstance(item, dict) or set(item) != {"left", "op", "right"}
                or not isinstance(item["left"], str) or item["left"] not in FIELDS
                or not isinstance(item["op"], str) or item["op"] not in COMPARISONS.keys() | CROSSES):
            raise ValueError("分钟条件需要受支持的 left、op 和 right")
        right = item["right"]
        if type(right) in (int, float) and isfinite(right):
            result.append((item["left"], item["op"], right))
        elif isinstance(right, str) and right.startswith("field:") and right[6:] in FIELDS:
            result.append((item["left"], item["op"], right[6:]))
        else:
            raise ValueError("分钟条件右值须为有限数字或 field:特征")
    return result


def ranking(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"field", "direction", "limit"}:
        raise ValueError("买入排名需要 field、direction 和 limit")
    field, direction, limit = value["field"], value["direction"], value["limit"]
    if not isinstance(field, str) or field not in FIELDS or direction not in ("asc", "desc"):
        raise ValueError("买入排名字段或方向无效")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("每分钟买入数量上限须为1—100")
    return field, direction, limit


def matches(rule, previous, current):
    for left, op, right in rule:
        a = current[left]
        b = current[right] if isinstance(right, str) else right
        if a is None or b is None:
            return False
        if op in COMPARISONS:
            if not COMPARISONS[op](a, b):
                return False
            continue
        if previous is None:
            return False
        before_a = previous[left]
        before_b = previous[right] if isinstance(right, str) else right
        if before_a is None or before_b is None:
            return False
        # tick-stock-panel custom_signals.py uses inclusive previous and strict current comparisons.
        if op == "cross_up" and not (before_a <= before_b and a > b):
            return False
        if op == "cross_down" and not (before_a >= before_b and a < b):
            return False
    return bool(rule)
