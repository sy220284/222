# SPDX-License-Identifier: Apache-2.0
# Extracted from simonlin1212/vibe-astock@8af0123ffd220f788f4444ac165c0c199dbaddfa; HTTP dependency injected by 222.
from __future__ import annotations
import re
from datetime import datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo
TZ_SH=ZoneInfo('Asia/Shanghai')
COVERAGE_PARTIAL=.9
def coverage(vals: list[float], expected: int) -> dict:
    """样本覆盖情况。expected = 本该拿到的只数。"""
    rate = round(len(vals) / expected, 3) if expected else None
    return {"sample": len(vals), "expected_sample": expected, "coverage_rate": rate,
            "partial": bool(rate is not None and rate < COVERAGE_PARTIAL)}


def _minmax(vals: list[float]) -> list[float]:
    """窗口内归一化到 0~1;全等时一律给 0.5(避免除零,也避免假装有差异)。"""
    lo, hi = min(vals), max(vals)
    return [0.5] * len(vals) if hi == lo else [(v - lo) / (hi - lo) for v in vals]


def _recent_trend(scores: list[float], eps: float = 0.03) -> str:
    """最近的走向 —— 只看尾部斜率,和「相对窗口低点的位置」是两回事(高位连续转弱时两者同时不成立)。"""
    if len(scores) < 3:
        return "样本不足"
    d1, d2 = scores[-1] - scores[-2], scores[-2] - scores[-3]
    if d1 > eps and d2 > eps:
        return "连续两日走强"
    if d1 < -eps and d2 < -eps:
        return "连续两日转弱"
    if d1 > eps:
        return "今日走强"
    if d1 < -eps:
        return "今日转弱"
    return "基本走平"


_GENERIC = {
    "国企改革", "央企改革", "破净", "低价股", "高送转", "摘帽", "壳资源",
    "小盘股", "微盘股", "次新股", "超跌反弹", "股权激励", "员工持股",
}
# 地方国资类(xx国资 / xx国企)也属于属性词,用后缀判
_GENERIC_SUFFIX = ("国资", "国企", "板块")

_MAX_TAGS = 4
_MAX_LEN = 40
_IWC_PAGE = 50
_IWC_PAGES = 10
_THS_URL = "https://data.10jqka.com.cn/dataapi/limit_up/limit_up_pool"
_THS_FIELDS = "199112,10,9001,330323,330324,330325,9002,330329,133971,133970,1968584,3475914,9003,9004"
_THS_PAGE = 200
_THS_PAGES = 20
_UA = "Mozilla/5.0"


def _is_generic(tag: str) -> bool:
    return tag in _GENERIC or tag.endswith(_GENERIC_SUFFIX)


def clean_reason(text: Any) -> str:
    """题材串清洗:统一分隔符,最多 4 个标签;超长时整个丢掉后面的标签,不截成半个词。"""
    s = str(text or "").replace("，", "+").replace(",", "+")
    out: list[str] = []
    for t in (p.strip() for p in s.split("+")):
        if not t:
            continue
        if out and len("+".join(out + [t])) > _MAX_LEN:
            break
        out.append(t[:_MAX_LEN])
        if len(out) >= _MAX_TAGS:
            break
    return "+".join(out)


def tags_of(reason: Any) -> list[str]:
    """题材串 → 事件标签。过滤纯属性词(国企改革 / 破净 / xx国资…)。"""
    return [t for t in (p.strip() for p in str(reason or "").split("+")) if t and not _is_generic(t)]


# ---------------------------------------------------------------- 涨停原因
def _ths_reasons(d8: str, http_json) -> tuple[dict[str, str], str]:
    """同花顺涨停揭秘:翻页拿全,逐行核对首次封板时间属于这一天(请求参数不算日期证据)。不含北交所。"""
    day = datetime.strptime(d8, "%Y%m%d").date()
    reasons: dict[str, str] = {}
    seen: set[str] = set()
    total: Optional[int] = None
    for page in range(1, _THS_PAGES + 1):
        env = http_json(_THS_URL, params={"page": page, "limit": _THS_PAGE, "field": _THS_FIELDS, "filter": "HS,GEM2STAR",
                                          "order_field": "330324", "order_type": "0", "date": d8},
                        headers={"User-Agent": _UA}, timeout=12)
        if env.get("status_code") != 0:
            raise ValueError("同花顺涨停揭秘没有成功返回")
        data = env.get("data") or {}
        rows = data.get("info") or []
        count = int((data.get("page") or {}).get("total") or 0)
        if total is not None and total != count:
            raise ValueError("翻页期间名单变了,请重试")
        total = count
        if not rows and len(seen) < total:
            raise ValueError("同花顺涨停揭秘分页缺失")
        for row in rows:
            code = str(row.get("code", ""))
            if not re.fullmatch(r"\d{6}", code) or code in seen:
                raise ValueError("同花顺涨停揭秘有重复或无效代码,分页不完整")
            seen.add(code)
            try:
                stamp = float(row["first_limit_up_time"])
                when = datetime.fromtimestamp(stamp, TZ_SH).date()
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                raise ValueError(f"{code} 缺少有效封板时间,核对不了是哪一天") from None
            if when != day:
                raise ValueError("同花顺返回的是别的交易日,未使用")
            reason = row.get("reason_type")
            if isinstance(reason, str) and reason.strip() and reason.strip() not in {"-", "暂无"}:
                reasons[code] = clean_reason(reason)
        if len(seen) >= total:
            if len(seen) != total:
                raise ValueError("同花顺涨停揭秘分页数量对不上")
            break
    else:
        raise ValueError("同花顺涨停揭秘翻页超过上限,不交半份名单")
    if not seen:
        raise ValueError(f"同花顺 {d8[:4]+'-'+d8[4:6]+'-'+d8[6:]} 没返回涨停记录,核对不了是哪一天")
    return reasons, (f"来源：同花顺涨停揭秘 {d8[:4]+'-'+d8[4:6]+'-'+d8[6:]}；原因覆盖 {len(reasons)}/{len(seen)} 只；封板时间逐行核对；"
                     "沪深主板 / 创业板 / 科创板，不含北交所；源站编辑归因非公司确认。")

def _state_of(grp: dict, has_prev: bool = True, prev_complete: bool = True) -> str:
    """题材状态标签。只由已发生的读数推出,不含对明天的判断。"""
    lu, hi = grp["limit_up"], grp["highest"]
    prev_n = grp["prev_members"]
    cont = grp["continuation_rate"]
    br = grp["broken_rate"] or 0
    if not has_prev:
        return "无昨日题材数据"
    if lu == 0 and prev_n:
        return "昨日题材未再涨停"
    if prev_n == 0:
        return "今日新出现" if prev_complete else "昨日覆盖样本未见"
    if cont is not None and cont <= 0.15 and lu <= 2:
        return "接力断档"
    if br >= 0.5:
        return "分歧加大"
    if lu >= 4 and grp["first_boards"] >= 2:
        return "扩散中"
    if hi >= 3 and lu <= 2:
        return "高标独活"
    if cont is not None and cont >= 0.5:
        return "延续"
    return "维持"


