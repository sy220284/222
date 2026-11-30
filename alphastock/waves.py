"""Causal candidate detection for a standard, non-diagonal Elliott impulse.
This is a constrained candidate classifier, not a complete wave grammar.
"""
from .analysis import swings

def candidates(series,threshold=.05):
    pivots=swings(series,threshold)
    out=[]
    for i in range(len(pivots)-5):
        points=pivots[i:i+6]
        sign=1 if points[0]["kind"]=="low" else -1
        p=[x["price"]*sign for x in points]
        lengths=[p[1]-p[0],p[3]-p[2],p[5]-p[4]]
        if min(lengths)<=0 or not (p[0]<p[2]<p[1]<p[4]<p[3]<p[5]):
            continue
        if lengths[1]<min(lengths[0],lengths[2]):
            continue
        span=p[5]-p[0]
        targets=sorted((sign*(p[5]-.618*span),sign*(p[5]-.382*span)))
        out.append({"type":"standard_impulse_candidate","direction":"up" if sign==1 else "down",
                    "points":points,"known_at":points[-1]["confirmed_at"],"wave2_retracement":(p[1]-p[2])/lengths[0],
                    "wave3_extension":lengths[1]/lengths[0],"retracement_reference":targets,
                    "warning":"历史波段候选；目标为几何回撤参考，不是预测区间"})
    return out
