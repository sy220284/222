"""Official BSE roster transport; strict pagination and bounded transient recovery."""
import json,re
from time import sleep
from datetime import date

URL="https://www.bse.cn/nqxxController/nqxxCnzq.do"
REFERER="https://www.bse.cn/nq/listedcompany.html"

class ResponseError(RuntimeError):pass

def decode_page(text):
    text=text.strip().lstrip("\ufeff").strip()
    if not text:raise ResponseError("北交所名录返回空响应")
    if text.startswith("["):payload=text
    else:
        m=re.fullmatch(r"[A-Za-z_$][\w.$]*\s*\(\s*(\[.*\])\s*\)\s*;?",text,re.S)
        if not m:raise ResponseError("北交所名录响应不是约定的JSON或JSONP")
        payload=m.group(1)
    try:data=json.loads(payload)
    except json.JSONDecodeError as exc:raise ResponseError("北交所名录JSON不完整") from exc
    if not isinstance(data,list) or len(data)!=1 or not isinstance(data[0],dict):
        raise ValueError("北交所名录响应结构变化")
    p=data[0]
    if type(p.get("totalPages")) is not int or not 1<=p["totalPages"]<=100 or not isinstance(p.get("content"),list):
        raise ValueError("北交所名录分页字段无效")
    if not p["content"]:raise ResponseError("北交所名录分页为空")
    return p

def official_rows(session=None,*,attempts=3,sleeper=sleep):
    import requests
    if type(attempts) is not int or not 1<=attempts<=5:raise ValueError("请求次数无效")
    own=session is None
    session=requests.Session() if own else session
    headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
             "Referer":REFERER,"Accept":"application/json, text/javascript, */*; q=0.01"}
    def get(page):
        payload={"page":str(page),"typejb":"T","xxfcbj[]":"2","xxzqdm":"","sortfield":"xxzqdm","sorttype":"asc"}
        for attempt in range(attempts):
            try:
                r=session.post(URL,data=payload,headers=headers,timeout=(8,15))
                r.raise_for_status()
                return decode_page(r.text)
            except requests.HTTPError as exc:
                if exc.response is None or exc.response.status_code not in (408,429,500,502,503,504) or attempt+1==attempts:raise
            except (requests.ConnectionError,requests.Timeout,ResponseError):
                if attempt+1==attempts:raise
            sleeper(2**attempt)
        raise AssertionError("unreachable")
    try:
        first=get(0);pages=first["totalPages"];total=first.get("totalElements")
        if total is not None and (type(total) is not int or total<1):raise ValueError("名录总数无效")
        rows=[];seen=set()
        for page in range(pages):
            p=first if page==0 else get(page)
            if p["totalPages"]!=pages or p.get("totalElements")!=total:
                raise ValueError("分页期间北交所名录总数变化")
            if "number" in p and p["number"]!=page:raise ValueError("北交所返回错误页码")
            for r in p["content"]:
                t=str(r["xxzqdm"]).zfill(6)
                if t in seen:raise ValueError("北交所名录分页证券重复")
                seen.add(t)
                rows.append({"证券代码":t,"证券简称":r["xxzqjc"],"上市日期":r["fxssrq"]})
        if total is not None and len(rows)!=total:raise ValueError("北交所名录未完整下载")
        return rows
    finally:
        if own:session.close()
