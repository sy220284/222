"""Shared application action contracts, transport-independent permission scopes."""
from math import isfinite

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
 {"name":"daily-signals","description":"上游日线数值条件编译及逐日信号验证","inputSchema":_schema({"ticker":S,"as_of":S,"conditions":OBJ_LIST},["ticker","conditions"])},
 {"name":"technical","description":"直接移植的量价因子与通道分析，原始VWAP独立","inputSchema":_schema({"ticker":S,"as_of":S},["ticker"])},
 {"name":"forecast","description":"历史非重叠收益区间基准预测；不是校准概率","inputSchema":_schema({"ticker":S,"as_of":S,"horizon":I},["ticker"])},
 {"name":"catalog","description":"查看可研究证券、行情截止日期及复权口径","inputSchema":_schema({})},
 {"name":"analyze","description":"技术指标、因果波段、候选浪型、股性及基准共振","inputSchema":_schema({"ticker":S,"as_of":S,"benchmark":S,"sector":S},["ticker"])},
 {"name":"screen","description":"对已加载的股票池进行价格因子筛选","inputSchema":_schema({"as_of":S,"limit":I,"conditions":OBJ_LIST})},
 {"name":"backtest","description":"研究用均线、DSL或日线条件次日开盘回测，需明确原始行情及成交证据","inputSchema":_schema({"ticker":S,"as_of":S,"short":I,"long":I,"configuration":{"type":"object"}},["ticker"])},
 {"name":"walkforward","description":"独立滚动样本外检验","inputSchema":_schema({"ticker":S,"as_of":S,"train":I,"test":I,"configuration":{"type":"object"}},["ticker"])},
 {"name":"portfolio","description":"复权价格组合风险研究","inputSchema":_schema({"weights":{"type":"object","additionalProperties":{"type":"number"}},"as_of":S,"benchmark":S},["weights"])}
]

WORKSPACE_TOOLS=[
 {"name":"evidence-window","description":"按冻结摘要、分区及日期或证券分页读取结构化证据，观察日期不等于披露时点","inputSchema":_schema({"digest":S,"section":S,"offset":I,"limit":I,"symbol":S,"start":S,"end":S},["digest","section"])},
 {"name":"storage-status","description":"查看已归档行情列式存储与索引覆盖","inputSchema":_schema({})},
 {"name":"daily-window","description":"按证券、日期区间及可选冻结摘要读取列式行情，返回实际来源与覆盖","inputSchema":_schema({"ticker":S,"basis":S,"start":S,"as_of":S,"snapshot_digest":S},["ticker","start","as_of"])},
 {"name":"task-submit","description":"显式启动有时间预算的本地研究任务","inputSchema":_schema({"action":S,"arguments":O,"timeout_seconds":I},["action","arguments"])},
 {"name":"task-list","description":"分页查看任务状态与错误","inputSchema":_schema({"limit":I,"before":I})},
 {"name":"task-events","description":"按不可变事件序号读取任务状态变化，支持断线续读","inputSchema":_schema({"id":I,"after":I,"limit":I},["id"])},
 {"name":"task-status","description":"读取研究任务进度、结果摘要或结果","inputSchema":_schema({"id":I,"include_result":B},["id"])},
 {"name":"task-cancel","description":"取消指定本地研究任务","inputSchema":_schema({"id":I},["id"])},
 {"name":"task-resume","description":"使用原冻结输入重新运行可恢复的任务","inputSchema":_schema({"id":I},["id"])},
 {"name":"portfolio-review","description":"基于已归档的组合或分钟回测对照持仓、权益及逐证券盈亏，提供 id 或 task_id","inputSchema":_schema({"id":I,"task_id":I})},
 {"name":"prediction-review","description":"按模型、周期及口径归因预测方向、区间误差并对照持平基准","inputSchema":_schema({"limit":I})},
 {"name":"valuation-calc","description":"Vibe-Research原生估值与财务公式（function与arguments）；包括PE、PEG、TTM、财报反应、技术指标、筹码","inputSchema":_schema({"function":S,"arguments":{"type":"object"}},["function","arguments"])},
 {"name":"financial-risk","description":"财报商誉、应收账款、负债、现金流与杜邦风险研究，独立核对披露日","inputSchema":_schema({"ticker":S,"as_of":S,"period":S},["ticker","as_of"])},
 {"name":"financial-analysis","description":"真实累计财务、单季、TTM、同比和环比，独立核对披露日期","inputSchema":_schema({"ticker":S,"as_of":S,"years":I},["ticker","as_of"])},
 {"name":"industry-events","description":"上游产业卡口事件识别，保留公告、新闻来源与原始证据","inputSchema":_schema({"ticker":S,"start":S,"as_of":S},["ticker","start","as_of"])},
 {"name":"corporate-events","description":"上游公司事件与资金专项，机构调研可展开明细","inputSchema":_schema({"ticker":S,"start":S,"as_of":S,"kind":S,"detail":B},["ticker","start","as_of","kind"])},
 {"name":"macro-data","description":"上游宏观数据：pmi/social-financing/yield-curve/repo-fr/repo-fdr/lpr/calendar","inputSchema":_schema({"start":S,"as_of":S,"kind":S,"curve":S,"country":S,"min_importance":I},["start","as_of","kind"])},
 {"name":"ipo-calendar","description":"当前新股申购日历，含未来排期","inputSchema":_schema({"limit":I})},
 {"name":"research","description":"本地综合研判，按资料记录编号引用已归档的公司事件与宏观数据","inputSchema":_schema(RESEARCH_FIELDS,["ticker"])},
 {"name":"minute-strategy","description":"分钟预设或多条件策略及按完整交易日滚动选参。strategy为单次策略或固定基准；buy_daily_conditions配合daily_history仅用T-1日线筛选买入；optimization包含sessions、train、test、holdout、candidates；共享资金与同口径费用","inputSchema":_schema({"bars":OBJ_LIST,"strategy":O,"actions":O,"parameters":O,"previous_closes":OBJ_LIST,"optimization":O,"daily_history":O},["bars","strategy"])},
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
 {"name":"tsp-native-snapshot","description":"从启动时配置的 Tivelo 原生数据湖读取固定快照并归档；完整历史证据才允许显式激活","inputSchema":_schema({"snapshot_id":S,"instrument_id":S,"ticker":S,"basis":S,"start":S,"as_of":S,"activate":B},["snapshot_id","instrument_id","ticker","basis","start","as_of"])},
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
    if "enum" in schema and value not in schema["enum"]:return False
    if kind=="array":
        return isinstance(value,list) and all(_matches(schema["items"],item) for item in value)
    if kind=="number":
        return type(value) in (int,float) and isfinite(value)
    if kind=="object" and isinstance(value,dict) and isinstance(schema.get("additionalProperties"),dict):
        return all(_matches(schema["additionalProperties"],v) for v in value.values())
    return type(value) is {"integer":int,"boolean":bool,"string":str,"object":dict}[kind]


def _tool(name,description,properties,required=()):
    return {"name":name,"description":description,"inputSchema":_schema(properties,required)}

DESKTOP_TOOLS=[
 _tool("storage-migrate","显式迁移全部历史行情证据并逐对象核验摘要",{}),
 _tool("import_csv","导入明确内容的 CSV",{"content":S,"basis":S,"as_of":S},["content","basis","as_of"]),
 _tool("daily-package","历史盘后行情包",{"as_of":S,"refresh":B},["as_of"]),
 _tool("market-cycle","根据已核验市场场次计算情绪",{"sessions":OBJ_LIST},["sessions"]),
 _tool("rotation","根据已核验行业指数计算轮动",{"sectors":O,"as_of":S},["sectors","as_of"]),
 _tool("rl-research","本地显式强化学习研究",{"ticker":S,"basis":S,"as_of":S,"engine":S,"steps":I,"train_end":S,"test_end":S},["ticker","train_end","test_end"]),
 _tool("model-tournament","四阶段模型比较",{"basis":S,"horizon":I,"train_end":S,"selection_end":S,"calibration_end":S,"test_end":S,"membership_run_id":I,"coverage_min":{"type":"number"},"factor_budget":I,"calendar_run_id":I,"cost_parameters":O,"actions":O},["horizon","train_end","selection_end","calibration_end","test_end"]),
 _tool("train","训练数值模型",{"basis":S,"backend":S,"horizon":I,"train_end":S,"valid_end":S,"test_end":S},["backend","horizon","train_end","valid_end","test_end"]),
 _tool("kronos","固定权重走势研究",{"ticker":S,"basis":S,"as_of":S,"future_sessions":{"type":"array","items":S},"paths":I},["ticker","future_sessions"]),
 _tool("fingpt","本地金融文本模型",{"texts":{"type":"array","items":S}},["texts"]),
 _tool("record","记录预测证据",{"ticker":S,"basis":S,"as_of":S,"horizon":I,"model_id":S},["ticker"]),
 _tool("evaluate","核验预测结果",{"ticker":S,"basis":S,"as_of":S,"prediction_id":I},["ticker","prediction_id"]),
 _tool("sina-hfq","按原始价生成后复权",{"ticker":S,"as_of":S},["ticker"])
]
PRICE_ACTIONS={"daily-signals","technical","forecast","analyze","screen","backtest","walkforward","portfolio","portfolio-backtest","model-predict","wave-validation","wave-calibration"}
def tools_for(workbench,*,desktop=False):
    from copy import deepcopy
    workspace=hasattr(workbench,"workbench")
    tools=deepcopy(TOOLS)
    if workspace:
        tools+=deepcopy(WORKSPACE_TOOLS+READ_TOOLS)
        if desktop or getattr(workbench,"allow_data_mcp",False):
            tools+=deepcopy(DATA_TOOLS)
        if desktop or getattr(workbench,"allow_cloud_mcp",False):
            tools+=deepcopy(CLOUD_TOOLS)
        if desktop:tools+=deepcopy(DESKTOP_TOOLS)
        _workspace_fields(tools,desktop=desktop)
    return tools

def _workspace_fields(tools,*,desktop=False):
    for tool in tools:
        props=tool["inputSchema"]["properties"]
        if tool["name"] in PRICE_ACTIONS:props["basis"]=S
        if tool["name"] in {"market-session","market-window","theme-session"}:
            props.update(source=S,refresh=B)
        if tool["name"]=="research" and desktop:props.update(interpret=B,mode=S)
        if tool["name"]=="task-submit":
            from .research_job import ALLOWED
            props["action"]={"type":"string","enum":sorted(ALLOWED)}

def task_tools():
    """The exact contract of allowed local computations; no provider writes or cloud tools."""
    from copy import deepcopy
    from .research_job import ALLOWED
    tools=deepcopy([tool for tool in TOOLS+WORKSPACE_TOOLS+READ_TOOLS if tool["name"] in ALLOWED])
    if {t["name"] for t in tools}!=ALLOWED:raise RuntimeError("任务操作契约不完整")
    _workspace_fields(tools)
    return tools

def validate(available,name,args):
    schema=next((t["inputSchema"] for t in available if t["name"]==name),None)
    if schema is None or not isinstance(args,dict) or not set(args)<=set(schema["properties"]) or not set(schema["required"])<=set(args):
        raise ValueError("未知工具或参数不符合白名单")
    for k,v in args.items():
        if not _matches(schema["properties"][k],v):raise ValueError("参数类型错误："+k)
    return args

def invoke(workbench,name,args,*,desktop=False):
    return workbench.dispatch(name,validate(tools_for(workbench,desktop=desktop),name,args))
