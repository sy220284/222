"""Rule-based Elliott structure families over *confirmed* pivots.
Multiple valid interpretations are retained; no discretionary count is asserted.
"""
from .analysis import swings
from statistics import mean

def classify(points):
    if len(points) not in (4,6,8): return []
    if any(points[i]["kind"]==points[i-1]["kind"] for i in range(1,len(points))): return []
    sign=1 if points[0]["kind"]=="low" else -1
    p=[sign*v["price"] for v in points];out=[]
    if len(p)==6:
        a,b,c,d,e,f=p
        moves=[b-a,d-c,f-e]
        if min(moves)>0 and a<c<b and d>b and b<e<d and f>d and moves[1]>=min(moves[0],moves[2]):
            out.append(("impulse","standard",["1","2","3","4","5"]))
        if min(moves)>0 and a<c<b and d>b and c<e<b and f>d and moves[1]>=min(moves[0],moves[2]):
            # Wedge geometry requires converging or expanding opposing pivot lines.
            widths=[b-a,d-c,f-e]
            if widths[0]>widths[1]>widths[2]:
                out.append(("diagonal","contracting",["1","2","3","4","5"]))
            elif widths[0]<widths[1]<widths[2]:
                out.append(("diagonal","expanding",["1","2","3","4","5"]))
        # A-B-C-D-E alternation. A and C and E on same side, B and D opposite.
        if b>a and c<b and d>c and e<d and f>e and a<c<e and b>d>f:
            out.append(("triangle","contracting",["A","B","C","D","E"]))
        elif b>a and c<b and d>c and e<d and f>e and a>c>e and b<d<f:
            out.append(("triangle","expanding",["A","B","C","D","E"]))
    elif len(p)==4:
        a,b,c,d=p
        if b>a and a<c<b and d>b:
            out.append(("zigzag","simple",["A","B","C"]))
        if b>a and c<=a+(b-a)*.1 and d>c:
            # Flat B retraces approximately 90% or more. Distinguish C vs A end.
            ratio=(b-c)/(b-a)
            if .9<=ratio<=1.05 and abs(d-b)<=.35*(b-a):
                out.append(("flat","regular",["A","B","C"]))
            elif ratio>1.05 and d>b:
                out.append(("flat","expanded",["A","B","C"]))
            elif ratio>1.05 and c<d<b:
                out.append(("flat","running_candidate",["A","B","C"]))
    else:
        # W-X-Y combination = two independently valid ABC families separated by X.
        w=classify(points[:4]);y=classify(points[4:])
        if w and y and points[3]["kind"]!=points[4]["kind"] and (p[7]-p[4])*(p[3]-p[0])>0:
            out.append(("combination","double_three_candidate",["W:A","W:B","W:C","X","Y:A","Y:B","Y:C"]))
    return [{"family":f,"subtype":t,"labels":labels,"direction":"up" if sign==1 else "down",
             "points":points,"known_at":points[-1]["confirmed_at"]} for f,t,labels in out]

def analyze(series,thresholds=(.025,.05,.1,.2),lookback=30):
    if not 3<=lookback<=100 or not thresholds: raise ValueError("浪型搜索参数无效")
    degrees=[]
    for t in thresholds:
        pivots=swings(series,t);recent=pivots[-lookback:];out=[]
        bars={b.day.isoformat():b for b in series.bars}
        for n in (4,6,8):
            for i in range(len(recent)-n+1):
                part=recent[i:i+n]
                for c in classify(part):
                    x=[q["price"] for q in part]
                    span=abs(x[-1]-x[0]);sign=1 if c["direction"]=="up" else -1
                    c["retrace_geometry"]=sorted([x[-1]-sign*span*r for r in (.382,.618)])
                    c["pivot_volume"]=[bars[q["pivot_date"]].volume for q in part]
                    c["confirmed"] = True
                    out.append(c)
        degrees.append({"threshold":t,"confirmed_pivots":len(pivots),"patterns":sorted(out,key=lambda c:(c["known_at"],len(c["points"])),reverse=True)[:20],
                        "latest_confirmed":pivots[-1] if pivots else None})
    return {"degrees":degrees,"warning":"规则候选识别；不同浪级可能冲突，复杂组合、浪级嵌套及实证误差仍需验证。"}
