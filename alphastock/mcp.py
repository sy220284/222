"""Read-only STDIO MCP server. Configure files at startup, not in tool arguments."""
import json,sys
from . import __version__
from .provenance import loads

def _schema(properties,required=()):
    return {"type":"object","properties":properties,"required":list(required),"additionalProperties":False}
S={"type":"string"}
I={"type":"integer"}
B={"type":"boolean"}
O={"type":"object"}
OBJ_LIST={"type":"array","items":O}
RESEARCH_FIELDS={"ticker":S,"as_of":S,"basis":S,"benchmark":S,"sector":S,"start":S,
                 "sources":{"type":"array","items":S},
                 "prediction_run_ids":{"type":"array","items":I},
                 "evidence_run_ids":{"type":"array","items":I}}
TOOLS=[
 {"name":"technical","description":"直接移植的量价因子与通道分析，原始VWAP独立","inputSchema":_schema({"ticker":S,"as_of":S},["ticker"])},
 {"name":"forecast","description":"历史非重叠收益区间基准预测；不是校准概率","inputSchema":_schema({"ticker":S,"as_of":S,"horizon":I},["ticker"])},
 {"name":"catalog","description":"查看可研究证券、行情截止日期及复权口径","inputSchema":_schema({})},
 {"name":"analyze","description":"技术指标、因果波段、候选浪型、股性及基准共振","inputSchema":_schema({"ticker":S,"as_of":S,"benchmark":S,"sector":S},["ticker"])},
 {"name":"screen","description":"对已加载的股票池进行价格因子筛选","inputSchema":_schema({"as_of":S,"limit":I})},
 {"name":"backtest","description":"研究用均线次日开盘回测，需明确原始行情及成交证据","inputSchema":_schema({"ticker":S,"as_of":S,"short":I,"long":I,"configuration":{"type":"object"}},["ticker"])},
 {"name":"walkforward","description":"独立滚动样本外检验","inputSchema":_schema({"ticker":S,"as_of":S,"train":I,"test":I,"configuration":{"type":"object"}},["ticker"])},
 {"name":"portfolio","description":"复权价格组合风险研究","inputSchema":_schema({"weights":{"type":"object","additionalProperties":{"type":"number"}},"as_of":S,"benchmark":S},["weights"])}
]

WORKSPACE_TOOLS=[
 {"name":"task-submit","description":"显式启动有时间预算的本地研究任务","inputSchema":_schema({"action":S,"arguments":O,"timeout_seconds":I},["action","arguments"])},
 {"name":"task-status","description":"读取研究任务进度、结果摘要或结果","inputSchema":_schema({"id":I,"include_result":B},["id"])},
 {"name":"task-cancel","description":"取消指定本地研究任务","inputSchema":_schema({"id":I},["id"])},
 {"name":"task-resume","description":"使用原冻结输入重新运行可恢复的任务","inputSchema":_schema({"id":I},["id"])},
 {"name":"portfolio-review","description":"基于已归档的组合或分钟回测对照持仓、权益及逐证券盈亏，提供 id 或 task_id","inputSchema":_schema({"id":I,"task_id":I})},
 {"name":"prediction-review","description":"按模型、周期及口径归因预测方向、区间误差并对照持平基准","inputSchema":_schema({"limit":I})},
 {"name":"valuation-calc","description":"Vibe-Research原生估值与财务公式（function与arguments）；包括PE、PEG、TTM、财报反应、技术指标、筹码","inputSchema":_schema({"function":S,"arguments":{"type":"object"}},["function","arguments"])},
 {"name":"financial-analysis","description":"真实累计财务、单季、TTM、同比和环比，独立核对披露日期","inputSchema":_schema({"ticker":S,"as_of":S,"years":I},["ticker","as_of"])},
 {"name":"industry-events","description":"上游产业卡口事件识别，保留公告、新闻来源与原始证据","inputSchema":_schema({"ticker":S,"start":S,"as_of":S},["ticker","start","as_of"])},
 {"name":"corporate-events","description":"上游公司事件与资金专项，机构调研可展开明细","inputSchema":_schema({"ticker":S,"start":S,"as_of":S,"kind":S,"detail":B},["ticker","start","as_of","kind"])},
 {"name":"macro-data","description":"上游宏观数据：pmi/social-financing/yield-curve/repo-fr/repo-fdr/lpr/calendar","inputSchema":_schema({"start":S,"as_of":S,"kind":S,"curve":S,"country":S,"min_importance":I},["start","as_of","kind"])},
 {"name":"ipo-calendar","description":"当前新股申购日历，含未来排期","inputSchema":_schema({"limit":I})},
 {"name":"research","description":"本地综合研判，按资料记录编号引用已归档的公司事件与宏观数据","inputSchema":_schema(RESEARCH_FIELDS,["ticker"])},
 {"name":"minute-strategy","description":"分钟预设或多条件策略。strategy 支持 buy_conditions、sell_conditions（left/op/right）、buy_rank（field/direction/limit）及 quantity，按共享资金模拟撮合","inputSchema":_schema({"bars":OBJ_LIST,"strategy":O,"actions":O,"parameters":O,"previous_closes":OBJ_LIST},["bars","strategy"])},
 {"name":"model-status","description":"查看模型配置状态，不显示密钥、不调用云端","inputSchema":_schema({})},
 {"name":"historical-industry","description":"按生效日查询申万历史分类","inputSchema":_schema({"ticker":S,"as_of":S},["ticker","as_of"])},
 {"name":"financial-reconstruction","description":"披露日期可核对的历史回填财务数据，非严格PIT","inputSchema":_schema({"ticker":S,"as_of":S,"years":I},["ticker","as_of"])},
 {"name":"industry-chain","description":"主营业务与产业标签证据图，不推测供应关系","inputSchema":_schema({"ticker":S,"as_of":S},["ticker","as_of"])},
 {"name":"flows","description":"资金流数据，明确区分东方财富与新浪口径","inputSchema":_schema({"ticker":S,"start":S,"as_of":S,"source":S},["ticker","start","as_of"])},
 {"name":"market-session","description":"历史涨停池、晋级率、炸板率及赚钱效应，需盘后证据","inputSchema":_schema({"as_of":S},["as_of"])},
 {"name":"market-window","description":"逐日前缀情绪周期与核验场次","inputSchema":_schema({"as_of":S,"days":I,"source":S},["as_of"])},
 {"name":"theme-session","description":"真实涨停原因题材树","inputSchema":_schema({"as_of":S,"source":S},["as_of"])},
 {"name":"wave-calibration","description":"固定时点隔离的历史波浪目标校准","inputSchema":_schema({"ticker":S,"as_of":S,"split":S,"horizon":I,"threshold":{"type":"number"},"min_samples":I},["ticker","split"])},
 {"name":"chip-model","description":"真实换手与成交量筹码估算，可返回逐日历史","inputSchema":_schema({"ticker":S,"start":S,"as_of":S,"bins":I,"include_history":B},["ticker","start","as_of"])},
 {"name":"wave-validation","description":"历史确认时点波浪目标核验","inputSchema":_schema({"ticker":S,"as_of":S,"start":S,"horizon":I,"threshold":{"type":"number"}},["ticker"])},
 {"name":"portfolio-backtest","description":"基于已有行情的组合模拟","inputSchema":_schema({"as_of":S,"targets":{"type":"object"},"parameters":{"type":"object"},"actions":{"type":"object"}},["targets"])},
 {"name":"model-cost-benchmark","description":"对已登记模型、冻结历史成分及行情执行实际数据湖成本对照，不重新训练","inputSchema":_schema({"model_run_id":I,"calendar_run_id":I,"provider":S,"parameters":{"type":"object"}},["model_run_id","calendar_run_id"])},
 {"name":"model-predict","description":"既有模型档案研究预测","inputSchema":_schema({"ticker":S,"as_of":S,"model_id":S},["ticker","model_id"])},
 {"name":"models","description":"列出模型及准入结果","inputSchema":_schema({})},
 {"name":"predictions","description":"读取预测统计","inputSchema":_schema({})},
 {"name":"history","description":"研究历史分页","inputSchema":_schema({"limit":I,"before":I})},
 {"name":"run-detail","description":"读取指定研究记录","inputSchema":_schema({"id":I},["id"])}
]
CLOUD_TOOLS=[
 {"name":"deepseek-research","description":"显式使用DeepSeek云端综合研判，发送已有研究证据并产生API费用","inputSchema":_schema({**RESEARCH_FIELDS,"mode":S},["ticker"])},
 {"name":"deepseek-text","description":"显式将输入金融文本发送DeepSeek分类，会产生API费用","inputSchema":_schema({"texts":{"type":"array","items":S},"mode":S},["texts"])}
]

def _matches(schema,value):
    kind=schema["type"]
    if kind=="array":
        return isinstance(value,list) and all(_matches(schema["items"],item) for item in value)
    if kind=="number":
        return type(value) in (int,float)
    return type(value) is {"integer":int,"boolean":bool,"string":str,"object":dict}[kind]

def dispatch(workbench,req):
    if not isinstance(req,dict) or not isinstance(req.get("method"),str):
        return {"jsonrpc":"2.0","id":req.get("id") if isinstance(req,dict) else None,"error":{"code":-32600,"message":"Invalid Request"}}
    if "id" not in req: return None
    response={"jsonrpc":"2.0","id":req["id"]}
    method=req.get("method");params=req.get("params",{})
    available=TOOLS+WORKSPACE_TOOLS if hasattr(workbench,"workbench") else TOOLS
    if hasattr(workbench,"workbench") and getattr(workbench,"allow_cloud_mcp",False):available=available+CLOUD_TOOLS
    try:
        if not isinstance(params,dict):raise ValueError("参数必须为对象")
        if method=="initialize":
            result={"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"alphastock-222","version":__version__}}
        elif method=="ping": result={}
        elif method=="tools/list": result={"tools":available}
        elif method=="tools/call":
            try:
                name=params["name"];args=params.get("arguments",{})
                schema=next((t["inputSchema"] for t in available if t["name"]==name),None)
                if schema is None or not isinstance(args,dict) or not set(args)<=set(schema["properties"]) or not set(schema["required"])<=set(args):
                    raise ValueError("未知工具或参数不符合白名单")
                for k,v in args.items():
                    if not _matches(schema["properties"][k],v):raise ValueError("参数类型错误："+k)
                payload=workbench.dispatch(name,args)
                result={"content":[{"type":"text","text":json.dumps(payload,ensure_ascii=False,allow_nan=False)}],"isError":False}
            except (TypeError,ValueError,KeyError,ArithmeticError,RuntimeError,ImportError,OSError) as e:
                result={"content":[{"type":"text","text":str(e)}],"isError":True}
        else: return {**response,"error":{"code":-32601,"message":"Method not found"}}
        return {**response,"result":result}
    except (TypeError,ValueError,KeyError) as e:
        return {**response,"error":{"code":-32602,"message":str(e)}}

def serve(workbench):
    for stream in (sys.stdin,sys.stdout):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
    from contextlib import redirect_stdout
    for line in sys.stdin:
        try: req=loads(line)
        except ValueError:
            print(json.dumps({"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}),flush=True);continue
        with redirect_stdout(sys.stderr):
            response=dispatch(workbench,req)
        if response is not None: print(json.dumps(response,ensure_ascii=False,allow_nan=False),flush=True)
