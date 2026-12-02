# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright (c) 2026 jundizhou. Commercial use of easy-stock requires prior written permission from the copyright holder.
# Python port of easy-stock backend/internal/httpapi/market_emotion.go @ d0f3ce03561aad3035e92ca847f4a58f7a83cadf.
from collections import Counter

def weighted_focus(rows):
    weights=Counter()
    for r in rows:
        theme=r.get("theme")
        if not theme:continue
        confidence=r.get("confidence",.5)
        if confidence<=0:confidence=.5
        weights[theme]+=max(r["boards"],1)**2*(.7+.3*confidence)
    total=sum(weights.values())
    return {"dominant":max(weights,key=weights.get) if weights else None,"focus":max(weights.values())/total if total else None,
            "weights":dict(weights)}

def leader_gap(boards):
    h=sorted(boards.values(),reverse=True)
    return h[0]-(h[1] if len(h)>1 else 0) if h else 0

def ladder_continuity(boards):
    h=max(boards.values(),default=0)
    return len({v for v in boards.values() if v>=2})/(h-1) if h>1 else 0.
