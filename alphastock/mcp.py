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
 {"name":"task-list","description":"分页查看任务状态与错误","inputSchema":_schema({"limit":I,"before":I})},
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
READ_TOOLS=[
 {"name":"historical-universe","description":"指定日期的历史指数成分与覆盖证据","inputSchema":_schema({"provider":S,"index":S,"dates":{"type":"array","items":S},"expected_count":I},["provider","index","dates"])},
 {"name":"trading-calendar","description":"历史交易日历","inputSchema":_schema({"start":S,"as_of":S},["start","as_of"])},
 {"name":"data-coverage","description":"核对历史证券名录和盘后包覆盖","inputSchema":_schema({"as_of":S,"refresh":B},["as_of"])},
 {"name":"historical-roster","description":"指定日期证券名录","inputSchema":_schema({"as_of":S,"refresh":B},["as_of"])},
 {"name":"security-basic","description":"查询证券上市退市资料","inputSchema":_schema({"ticker":S},["ticker"])},
 {"name":"bse-listing","description":"北交所当前上市名录","inputSchema":_schema({})},
 {"name":"tencent-quotes","description":"指定证券实时行情","inputSchema":_schema({"tickers":{"type":"array","items":S}},["tickers"])},
 {"name":"minute-snapshot","description":"近期分钟行情","inputSchema":_schema({"ticker":S,"period":S,"count":I},["ticker"])},
 {"name":"lake-dataset","description":"配置好的 CNEquity 历史专项证据","inputSchema":_schema({"dataset":S,"tickers":{"type":"array","items":S},"start":S,"as_of":S},["dataset","tickers","start","as_of"])},
 {"name":"fundamentals","description":"配置好的 CNEquity 严格时点财务","inputSchema":_schema({"ticker":S,"as_of":S},["ticker","as_of"])},
 {"name":"sina-flow","description":"独立新浪资金流","inputSchema":_schema({"ticker":S,"start":S,"as_of":S},["ticker","start","as_of"])},
 {"name":"sector-rotation","description":"指定行业指数历史轮动","inputSchema":_schema({"tickers":{"type":"array","items":S},"start":S,"as_of":S},["start","as_of"])},
 {"name":"members","description":"行业或概念成员","inputSchema":_schema({"board":S,"kind":S},["board"])},
 *[{"name":n,"description":d,"inputSchema":_schema({})} for n,d in [("quotes","市场行情"),("sectors","行业行情"),("concepts","概念题材"),("breadth","市场宽度")]],
 *[{"name":n,"description":d,"inputSchema":_schema({"ticker":S,"start":S,"as_of":S},["ticker","start","as_of"])} for n,d in [("chip","筹码历史"),("dragon-tiger","龙虎榜"),("announcements","公告"),("news","新闻")]],
 {"name":"event-study","description":"指定日期事件研究","inputSchema":_schema({"ticker":S,"benchmark":S,"as_of":S,"basis":S,"events":OBJ_LIST},["ticker","benchmark","events"])},
 {"name":"factor-research","description":"确定性因子表达式样本外验证","inputSchema":_schema({"expressions":{"type":"array","items":S},"horizon":I,"train_end":S,"test_end":S,"basis":S},["expressions","horizon","train_end","test_end"])},
 {"name":"factor-lab","description":"冻结分段的自动因子候选研究","inputSchema":_schema({"train_end":S,"selection_end":S,"test_end":S,"horizon":I,"budget":I,"membership_run_id":I,"coverage_min":{"type":"number"},"top_k":I,"basis":S},["train_end","selection_end","test_end"])},
 {"name":"minute-replay","description":"已提供委托的分钟研究回放","inputSchema":_schema({"bars":OBJ_LIST,"orders":OBJ_LIST,"actions":O,"parameters":O},["bars","orders"])},
 {"name":"alphasift","description":"原生 AlphaSift 选股工具","inputSchema":_schema({"strategy":S,"limit":I})},
 {"name":"vibe","description":"已审查的 Vibe 只读工具","inputSchema":_schema({"tool":S,"arguments":O},["tool"])}
]
DATA_TOOLS=[
 {"name":"fetch_daily","description":"使用启动时已配置的供应商采集并激活明确覆盖的行情","inputSchema":_schema({"ticker":S,"provider":S,"start":S,"as_of":S,"basis":S,"refresh":B},["ticker","provider","start","as_of","basis"])},
 {"name":"fetch_index","description":"采集指定指数基准","inputSchema":_schema({"ticker":S,"provider":S,"start":S,"as_of":S},["ticker","start","as_of"])},
 {"name":"fetch_execution_pair","description":"从启动配置的 CNEquity 读取原始价及复权成交对照","inputSchema":_schema({"ticker":S,"start":S,"as_of":S},["ticker","start","as_of"])},
 {"name":"sina-adjust","description":"对已有原始价进行明确的新浪复权","inputSchema":_schema({"ticker":S,"as_of":S,"basis":S},["ticker","basis"])}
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
    available=TOOLS+WORKSPACE_TOOLS+READ_TOOLS if hasattr(workbench,"workbench") else TOOLS
    if hasattr(workbench,"workbench") and getattr(workbench,"allow_data_mcp",False):available=available+DATA_TOOLS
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
