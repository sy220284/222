"""Causal geometric Elliott candidates. Subdivision/context is evaluated separately."""
from .analysis import swings

def classify(points):
    if len(points) not in (4,6,8,12):return []
    if any(points[i]["kind"]==points[i-1]["kind"] or points[i]["pivot_date"]<=points[i-1]["pivot_date"] or points[i]["confirmed_at"]<points[i-1]["confirmed_at"] for i in range(1,len(points))):return []
    sign=1 if points[0]["kind"]=="low" else -1
    p=[sign*v["price"] for v in points];out=[]
    if any((p[i]-p[i-1])*(1 if i%2 else -1)<=0 for i in range(1,len(p))):return []
    if len(p)==6:
        a,b,c,d,e,f=p
        moves=[b-a,d-c,f-e]
        base=a<c<b and d>b and moves[1]>=min(moves[0],moves[2])
        if base and b<e<d:
            if f>d:out.append(("impulse","standard",["1","2","3","4","5"]))
            elif e<f<=d:out.append(("impulse","truncated_fifth_candidate",["1","2","3","4","5"]))
        if base and c<e<b and f>d:
            # Require the opposing lines to converge/diverge in price per elapsed day.
            from datetime import date
            t=[(date.fromisoformat(v["pivot_date"])-date.fromisoformat(points[0]["pivot_date"])).days for v in points]
            hi_slope=(f-b)/(t[5]-t[1]);lo_slope=(e-a)/(t[4]-t[0])
            if moves[0]>moves[1]>moves[2] and lo_slope>hi_slope:
                out.append(("diagonal","contracting",["1","2","3","4","5"]))
            elif moves[0]<moves[1]<moves[2] and hi_slope>lo_slope:
                out.append(("diagonal","expanding",["1","2","3","4","5"]))
        if a<c<e and b>d>f:out.append(("triangle","contracting",["A","B","C","D","E"]))
        elif a>c>e and b<d<f:out.append(("triangle","expanding",["A","B","C","D","E"]))
        elif a<c<e and abs(d-b)<=.1*(b-a) and abs(f-b)<=.1*(b-a):out.append(("triangle","barrier_candidate",["A","B","C","D","E"]))
        elif c<a<e and b>d>f:out.append(("triangle","running_candidate",["A","B","C","D","E"]))
    elif len(p)==4:
        a,b,c,d=p
        ratio=(b-c)/(b-a)
        if a<c<b and d>b:out.append(("zigzag","simple",["A","B","C"]))
        if a<c<b and c<d<=b:out.append(("zigzag","shortened_c_candidate",["A","B","C"]))
        if .9<=ratio<=1.05 and abs(d-b)<=.35*(b-a):out.append(("flat","regular",["A","B","C"]))
        elif ratio>1.05 and d>b:out.append(("flat","expanded",["A","B","C"]))
        elif ratio>1.05 and c<d<b:out.append(("flat","running_candidate",["A","B","C"]))
    else:
        parts=[classify(points[i:i+4]) for i in range(0,len(points),4)]
        if all(any(c["family"] in ("zigzag","flat") for c in part) for part in parts):
            net=[p[i+3]-p[i] for i in range(0,len(p),4)]
            if all(v>0 for v in net):
                names=["W","Y","Z"][:len(parts)]
                labels=[]
                for i,name in enumerate(names):
                    if i:labels.append("X"+str(i))
                    labels.extend([name+":"+x for x in "ABC"])
                out.append(("combination","double_three_candidate" if len(parts)==2 else "triple_three_candidate",labels))
    return [{"family":f,"subtype":t,"labels":labels,"direction":"up" if sign==1 else "down","points":points,
             "known_at":points[-1]["confirmed_at"],"status":"geometry_candidate","context_required":f!="impulse" or t!="standard"} for f,t,labels in out]

def analyze(series,thresholds=(.025,.05,.1,.2),lookback=30):
    if not 3<=lookback<=100 or not thresholds: raise ValueError("浪型搜索参数无效")
    if list(thresholds)!=sorted(set(thresholds)) or any(not 0<t<1 for t in thresholds):raise ValueError("浪级阈值须严格递增")
    degrees=[];levels=[swings(series,t) for t in thresholds]
    for degree,t in enumerate(thresholds):
        pivots=levels[degree];recent=pivots[-lookback:];out=[]
        bars={b.day.isoformat():b for b in series.bars}
        for n in (4,6,8,12):
            for i in range(len(recent)-n+1):
                part=recent[i:i+n]
                for c in classify(part):
                    x=[q["price"] for q in part]
                    span=abs(x[-1]-x[0]);sign=1 if c["direction"]=="up" else -1
                    c["retrace_geometry"]=sorted([x[-1]-sign*span*r for r in (.382,.618)])
                    c["pivot_volume"]=[bars[q["pivot_date"]].volume for q in part]
                    c["confirmed"] = True
                    out.append(c)
        selected=sorted(out,key=lambda c:(c["known_at"],len(c["points"])),reverse=True)[:20]
        for c in selected:c["subdivision"]=assess_subdivision(c,levels,degree)
        degrees.append({"threshold":t,"confirmed_pivots":len(pivots),"patterns":selected,
                        "latest_confirmed":pivots[-1] if pivots else None})
    return {"degrees":degrees,"warning":"规则候选识别；不同浪级可能冲突，几何候选必须结合子浪、前后文和历史检验；不强制唯一数浪。"}

def assess_subdivision(candidate,levels,index):
    """Assess every leg against the grammar of its assigned role.
    Confirmed fine pivots must share exact endpoints and be known at parent confirmation.
    An unmatched endpoint is unresolved, never invented.
    """
    known=candidate["known_at"];family=candidate["family"];subtype=candidate["subtype"]
    if family=="impulse":roles=["motive","corrective","motive","corrective","motive"]
    elif family=="diagonal":roles=["either","corrective","either","corrective","either"]
    elif family=="zigzag":roles=["motive","corrective","motive"]
    elif family=="flat":roles=["corrective","corrective","motive"]
    elif family=="triangle":roles=["corrective"]*5
    else:roles=["corrective"]*(len(candidate["points"])-1)
    legs=[]
    for a,b,role,label in zip(candidate["points"],candidate["points"][1:],roles,candidate["labels"]):
        fine=[p for p in levels[index-1] if a["pivot_date"]<=p["pivot_date"]<=b["pivot_date"] and p["confirmed_at"]<=known] if index>0 else []
        exact=bool(fine and fine[0]["pivot_date"]==a["pivot_date"] and fine[-1]["pivot_date"]==b["pivot_date"])
        candidates=classify(fine) if exact else []
        allowed={"impulse","diagonal"} if role=="motive" else {"zigzag","flat","triangle","combination"} if role=="corrective" else {"impulse","diagonal","zigzag","flat"}
        compatible=[c for c in candidates if c["family"] in allowed]
        sub=[]
        for c in compatible:
            detail={k:c[k] for k in ("family","subtype","labels","known_at")}
            detail["subdivision"]=assess_subdivision(c,levels,index-1) if index>1 else {"status":"lowest_observed_degree","legs":[]}
            sub.append(detail)
        status="compatible" if compatible else "geometry_conflict_at_observed_degree" if candidates else "unresolved"
        legs.append({"label":label,"role":role,"start":a["pivot_date"],"end":b["pivot_date"],"known_at":known,"fine_pivot_count":len(fine),"boundary_match":exact,"status":status,"alternatives":sub})
    status="observed_subdivision_compatible" if legs and all(x["status"]=="compatible" for x in legs) else "partially_resolved" if any(x["status"]=="compatible" for x in legs) else "unresolved"
    return {"status":status,"legs":legs}
