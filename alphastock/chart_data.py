"""Single price-chart indicator contract for full series and bounded windows."""
from .analysis import sma

AVERAGES=(5,20,60)
LOOKBACK=max(AVERAGES)-1

def with_averages(rows):
    closes=[row["close"] for row in rows]
    lines={n:sma(closes,n) for n in AVERAGES}
    return [{**row,**{f"ma{n}":line[i] for n,line in lines.items()}}
            for i,row in enumerate(rows)]

def series_rows(series):
    return with_averages([{"day":v.day.isoformat(),"open":v.open,"high":v.high,
                          "low":v.low,"close":v.close,"volume":v.volume}
                         for v in series.bars])
