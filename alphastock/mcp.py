"""Read-only STDIO MCP server. Configure files at startup, not in tool arguments."""
import json,sys
from . import __version__

def _schema(properties,required=()):
    return {"type":"object","properties":properties,"required":list(required),"additionalProperties":False}
S={"type":"string"}
I={"type":"integer"}
TOOLS=[
 {"name":"forecast","description":"历史非重叠收益区间基准预测；不是校准概率","inputSchema":_schema({"ticker":S,"as_of":S,"horizon":I},["ticker"])},
 {"name":"catalog","description":"查看可研究证券、行情截止日期及复权口径","inputSchema":_schema({})},
 {"name":"analyze","description":"技术指标、因果波段、候选浪型、股性及基准共振","inputSchema":_schema({"ticker":S,"as_of":S,"benchmark":S,"sector":S},["ticker"])},
 {"name":"screen","description":"对已加载的股票池进行价格因子筛选","inputSchema":_schema({"as_of":S,"limit":I})},
 {"name":"backtest","description":"研究用均线次日开盘回测，需明确原始行情及成交证据","inputSchema":_schema({"ticker":S,"as_of":S,"short":I,"long":I},["ticker"])},
 {"name":"walkforward","description":"独立滚动样本外检验","inputSchema":_schema({"ticker":S,"as_of":S,"train":I,"test":I},["ticker"])},
 {"name":"portfolio","description":"复权价格组合风险研究","inputSchema":_schema({"weights":{"type":"object","additionalProperties":{"type":"number"}},"as_of":S,"benchmark":S},["weights"])}
]

def dispatch(workbench,req):
    if "id" not in req: return None
    response={"jsonrpc":"2.0","id":req["id"]}
    method=req.get("method");params=req.get("params",{})
    try:
        if method=="initialize":
            result={"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"alphastock-222","version":__version__}}
        elif method=="ping": result={}
        elif method=="tools/list": result={"tools":TOOLS}
        elif method=="tools/call":
            try:
                payload=workbench.dispatch(params["name"],params.get("arguments",{}))
                result={"content":[{"type":"text","text":json.dumps(payload,ensure_ascii=False,allow_nan=False)}],"isError":False}
            except (TypeError,ValueError,KeyError,ArithmeticError) as e:
                result={"content":[{"type":"text","text":str(e)}],"isError":True}
        else: return {**response,"error":{"code":-32601,"message":"Method not found"}}
        return {**response,"result":result}
    except (TypeError,ValueError,KeyError) as e:
        return {**response,"error":{"code":-32602,"message":str(e)}}

def serve(workbench):
    for line in sys.stdin:
        try: req=json.loads(line)
        except ValueError:
            print(json.dumps({"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}),flush=True);continue
        response=dispatch(workbench,req)
        if response is not None: print(json.dumps(response,ensure_ascii=False,allow_nan=False),flush=True)
