"""Daily cross-sectional rank correlation with per-day and cross-day sample gates.

Independent implementation: per-day Pearson correlation of the merged rank
columns, computed group-wise, then averaged over qualifying days.
"""
from __future__ import annotations

import math

DEFAULT_MIN_PAIRS_PER_DAY = 20
DEFAULT_MIN_SAMPLE_DAYS = 5


def daily_rank_corr(
    left,
    right,
    *,
    min_pairs_per_day=DEFAULT_MIN_PAIRS_PER_DAY,
    min_sample_days=DEFAULT_MIN_SAMPLE_DAYS,
):
    """Correlate two factor panels day by day.

    Each input is a DataFrame with columns ``trade_date``, ``symbol`` and
    ``rank_pct``. Returns ``(mean_daily_correlation, qualifying_days)`` or
    ``None`` when the sample gates are not met.
    """
    import numpy as np
    import pandas as pd

    if min_pairs_per_day < 2 or min_sample_days < 1:
        raise ValueError("Invalid daily correlation sample limits")
    keys = ["trade_date", "symbol"]
    joined = left[keys + ["rank_pct"]].merge(
        right[keys + ["rank_pct"]], on=keys, how="inner", suffixes=("_x", "_y"),
    )
    joined["rank_pct_x"] = pd.to_numeric(joined["rank_pct_x"], errors="coerce")
    joined["rank_pct_y"] = pd.to_numeric(joined["rank_pct_y"], errors="coerce")
    joined = joined.replace([np.inf, -np.inf], np.nan).dropna(
        subset=["rank_pct_x", "rank_pct_y"]
    )
    if joined.empty:
        return None

    def _pearson(group):
        x = group["rank_pct_x"].to_numpy(dtype="float64")
        y = group["rank_pct_y"].to_numpy(dtype="float64")
        xc = x - x.mean()
        yc = y - y.mean()
        denom = math.sqrt(float(xc @ xc) * float(yc @ yc))
        if denom <= 0.0:
            return np.nan
        return float(xc @ yc) / denom

    per_day = joined.groupby("trade_date", sort=False).filter(lambda g: len(g) >= min_pairs_per_day)
    if per_day.empty:
        return None
    daily = per_day.groupby("trade_date", sort=False).apply(_pearson, include_groups=False)
    daily = daily.replace([np.inf, -np.inf], np.nan).dropna()
    if len(daily) < min_sample_days:
        return None
    value = float(daily.mean())
    if not math.isfinite(value):
        return None
    return max(-1.0, min(1.0, value)), int(len(daily))
