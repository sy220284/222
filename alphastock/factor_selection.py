"""Factor admission: daily cross-sectional rank correlation, no test leakage."""
from .vendor.quantmind_rank_corr import daily_rank_corr

def select_diverse(candidates,panels,top_k,threshold=.85,min_pairs=20,min_days=10):
    """Select only on pre-test panels. Unknown overlap blocks a redundancy claim."""
    if not 0<threshold<=1 or type(top_k) is not int or top_k<1:
        raise ValueError("因子去重参数无效")
    import pandas as pd
    frames={}
    for expr,rows in panels.items():
        frame=pd.DataFrame(rows,columns=["trade_date","symbol","value"])
        if frame.duplicated(["trade_date","symbol"]).any():
            raise ValueError("因子面板日期与证券重复")
        frame["rank_pct"]=frame.groupby("trade_date")["value"].rank(pct=True)
        frames[expr]=frame[["trade_date","symbol","rank_pct"]]
    selected=[];audit=[]
    for row in sorted(candidates,key=lambda r:(-r["selection_rank_ic"],r["expression"])):
        expr=row["expression"]
        if row["selection_rank_ic"]<=0:
            audit.append({"expression":expr,"status":"rejected","reason":"nonpositive_selection_rank_ic"})
            continue
        if len(selected)>=top_k:
            audit.append({"expression":expr,"status":"not_selected","reason":"budget_reached"})
            continue
        comparisons=[];reason=None
        for prev in selected:
            other=prev["expression"]
            corr=daily_rank_corr(frames[expr],frames[other],min_pairs_per_day=min_pairs,min_sample_days=min_days)
            comparisons.append({"with":other,"correlation":corr[0] if corr else None,"days":corr[1] if corr else 0})
            if corr is None:reason="insufficient_overlap"
            elif abs(corr[0])>=threshold and reason is None:reason="redundant"
        audit.append({"expression":expr,"status":"rejected" if reason else "selected",
                      "reason":reason,"comparisons":comparisons})
        if reason is None:selected.append(row)
    return selected,{"method":"QuantMind daily_rank_corr","threshold":threshold,
                     "min_pairs_per_day":min_pairs,"min_sample_days":min_days,
                     "audit":audit,"scope":"selection segment only"}
