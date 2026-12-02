# SPDX-License-Identifier: MIT
# Port of Vibe-Research@bc2923981ea675d8310e59f2f0f07f1973fac7e9 orchestrator/src/finance/chokepoint.ts.
# Preserve keyword semantics, negation, new-action rule and cross-source de-duplication.
import re,json
from importlib.resources import files
def load_table():
    t=json.loads(files("alphastock").joinpath("vendor/seeds/chokepoint_keywords.json").read_text(encoding="utf-8"))
    def strs(a,empty=False):
        return isinstance(a,list) and (empty or bool(a)) and all(isinstance(x,str) and x.strip() for x in a) and len({x.strip() for x in a})==len(a)
    if not strs(t["scan_fields"]) or not t["categories"]:raise ValueError("卡口分类表无效")
    for k,v in t["categories"].items():
        if not strs(v["keywords"]) or not strs(v.get("negatives",[]),True) or not v["decision_hint"].strip():raise ValueError("卡口分类无效:"+k)
        for w in v["keywords"]+v.get("negatives",[]):
            if w.startswith("re:"):re.compile(w[3:],re.I)
    return t
def kw_hit(text,kw):
    if kw.startswith("re:"):return bool(re.search(kw[3:],text,re.I))
    if re.fullmatch(r"[a-z0-9 .-]+",kw,re.I):return bool(re.search(r"(?<![a-z0-9])"+re.escape(kw)+r"(?![a-z0-9])",text,re.I))
    return kw.lower() in text.lower()
def split_clauses(text):
    return [v.strip() for v in re.split(r"[;；,，。|]+",text) if v.strip()]
def last_index_of_any(text,words):
    best=-1
    for w in words:
        if w.startswith("re:"):
            for m in re.finditer(w[3:],text,re.I):best=max(best,m.end())
        else:
            i=text.lower().rfind(w.lower())
            if i>=0:best=max(best,i+len(w))
    return best
def new_action_allows(clause,definition):
    end=last_index_of_any(clause,definition.get("negatives",[]))
    if end<0:return False
    after=clause[end:];m=re.search(r"(启动|重启|新增|新建|另行|重新)",after)
    return bool(m and any(kw_hit(after[m.end():],k) for k in definition["keywords"]))
def classify_text(text,table):
    clauses=split_clauses(text)
    return [cat for cat,d in table["categories"].items() if any(any(kw_hit(c,k) for k in d["keywords"]) and (not any(kw_hit(c,n) for n in d.get("negatives",[])) or new_action_allows(c,d)) for c in clauses)]
def norm_title(s,table):
    m=re.match(r"^([^：:]{2,12})[：:]\s*(?=关于|公告|H股|第|20\d\d)",s)
    if m and not classify_text(m.group(1),table):s=s[m.end():]
    return re.sub(r"""[\s，,。．.、:：;；()（）【】\[\]《》"'“”‘’·\-—]""","",s).lower()
def scan_chokepoints(evidence,table):
    hits=[];seen={};scanned=0;scripts=[]
    for e in evidence:
        if e["field"] not in table["scan_fields"] or not isinstance(e["value"],str):continue
        if e["script"] not in scripts:scripts.append(e["script"])
        scanned+=1;cats=classify_text(e["value"],table)
        if not cats:continue
        key=norm_title(e["value"],table)
        if key in seen:
            prev=seen[key];prev["duplicates"].append(e["id"])
            prev["categories"]=list(dict.fromkeys(prev["categories"]+cats))
            continue
        h={"id":e["id"],"script":e["script"],"field":e["field"],"date":e["date"],"title":e["value"][:200],"categories":cats,"link":e["link"],"duplicates":[]}
        seen[key]=h;hits.append(h)
    hits.sort(key=lambda h:h["id"]);hits.sort(key=lambda h:h["date"],reverse=True)
    counts={}
    for h in hits:
        for c in h["categories"]:counts[c]=counts.get(c,0)+1
    return {"scanned":scanned,"hits":hits,"by_category":counts,"hints":{k:v["decision_hint"] for k,v in table["categories"].items()},"scripts":scripts}
