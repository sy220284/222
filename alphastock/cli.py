import argparse,json,os,sys
from datetime import date
from .data import csv_series,csv_universe,CNEquity,baostock_series
from .service import Workbench
from .integrations import alphasift_screen
from .provenance import loads,load,runtime_identity

def main():
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
    p=argparse.ArgumentParser(prog="alphastock")
    p.add_argument("action",choices=["analyze","technical","backtest","screen","walkforward","portfolio","web","mcp","alphasift","forecast","record","evaluate","predictions","market","fundamentals","vibe","vibe-config","quotes","flows","sectors","train","snapshot","kronos","fingpt","research","minute-replay","factor-research","chip","dragon-tiger","announcements","news","concepts","members","breadth","market-session","workspace-action","runtime-info","model-status","prepare-kronos","deepseek-text"])
    p.add_argument("--symbol");p.add_argument("--as-of",type=date.fromisoformat)
    p.add_argument("--basis",choices=["raw","qfq","hfq"])
    src=p.add_mutually_exclusive_group();src.add_argument("--csv");src.add_argument("--cne-url");src.add_argument("--baostock",action="store_true");src.add_argument("--akshare",action="store_true")
    p.add_argument("--start",type=date.fromisoformat);p.add_argument("--raw-csv");p.add_argument("--benchmark")
    p.add_argument("--backtest-config",help="回测配置JSON文件：费用、公司行动、策略候选、最终留出")
    p.add_argument("--short",type=int,default=5);p.add_argument("--long",type=int,default=20);p.add_argument("--train",type=int,default=120);p.add_argument("--test",type=int,default=30)
    p.add_argument("--limit",type=int,default=20);p.add_argument("--weights");p.add_argument("--port",type=int,default=8765)
    p.add_argument("--strategy",default="balanced_alpha")
    p.add_argument("--horizon",type=int,default=5);p.add_argument("--ledger");p.add_argument("--prediction-id",type=int)
    p.add_argument("--market-json");p.add_argument("--tool")
    arguments=p.add_mutually_exclusive_group()
    arguments.add_argument("--arguments",default="{}")
    arguments.add_argument("--arguments-file",help="从文件读取 workspace-action 的 JSON 参数")
    p.add_argument("--sector");p.add_argument("--train-end",type=date.fromisoformat);p.add_argument("--valid-end",type=date.fromisoformat);p.add_argument("--test-end",type=date.fromisoformat)
    p.add_argument("--backend",choices=["lightgbm","ridge","qlib"],default="lightgbm");p.add_argument("--evidence-db")
    p.add_argument("--workspace");p.add_argument("--kronos-checkout");p.add_argument("--future-sessions");p.add_argument("--paths",type=int,default=10)
    p.add_argument("--model-dir");p.add_argument("--texts");p.add_argument("--llm-endpoint");p.add_argument("--llm-model")
    p.add_argument("--deepseek-mode",choices=["fast","deep"],default="fast");p.add_argument("--interpret",action="store_true",help="显式使用DeepSeek云端分析")
    p.add_argument("--allow-data-mcp",action="store_true",help="允许外部MCP从已配置供应商采集行情并更新工作区")
    p.add_argument("--allow-cloud-mcp",action="store_true",help="授权外部MCP调用产生DeepSeek费用及发送研究证据")
    p.add_argument("--replay-json");p.add_argument("--expressions")
    p.add_argument("--board");p.add_argument("--board-kind",choices=["industry","concept"],default="industry")
    a=p.parse_args()
    if a.arguments_file and a.action!="workspace-action":p.error("--arguments-file 仅供 workspace-action 使用")
    backtest_config=None
    if a.backtest_config:
        with open(a.backtest_config,encoding="utf-8") as f:backtest_config=load(f)
    from .model_config import paths,status,prepare_kronos
    a.kronos_checkout,a.model_dir=paths(a.kronos_checkout,a.model_dir)
    if a.action in ("model-status","prepare-kronos"):
        if a.action=="prepare-kronos" and not a.kronos_checkout:p.error("需要 --kronos-checkout 或 ALPHASTOCK_KRONOS_DIR")
        result=status(a.kronos_checkout,a.model_dir) if a.action=="model-status" else prepare_kronos(a.kronos_checkout)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False));return
    if bool(a.llm_endpoint)!=bool(a.llm_model):p.error("自定义模型需要同时指定 --llm-endpoint 和 --llm-model")
    if a.action=="runtime-info":
        print(json.dumps(runtime_identity(),ensure_ascii=False,indent=2));return
    if a.csv and (not a.basis or not a.as_of):p.error("CSV 需要 --basis 和 --as-of")
    if a.raw_csv and not a.as_of:p.error("原始行情 CSV 需要 --as-of")
    if a.action in ("web","workspace-action") or (a.action=="mcp" and a.workspace):
        from .workspace import Workspace
        from .web import serve
        initial=csv_universe(a.csv,a.basis,a.as_of) if a.csv and a.basis and a.as_of else None
        raw=csv_universe(a.raw_csv,"raw",a.as_of) if a.raw_csv and a.as_of else None
        w=Workspace(a.workspace or ".alphastock",initial,raw,cne_url=a.cne_url,kronos_checkout=a.kronos_checkout,model_dir=a.model_dir,llm_endpoint=a.llm_endpoint,llm_model=a.llm_model,deepseek_mode=a.deepseek_mode,allow_cloud_mcp=a.allow_cloud_mcp,allow_data_mcp=a.allow_data_mcp)
        if a.action=="web":serve(w,a.port);return
        if a.action=="mcp":
            from .mcp import serve as serve_mcp
            serve_mcp(w);return
        if not a.tool:p.error("workspace-action 需要 --tool 操作名")
        if a.arguments_file:
            with open(a.arguments_file,encoding="utf-8") as f:args=load(f)
        else:args=loads(a.arguments)
        from .contracts import invoke
        print(json.dumps(invoke(w,a.tool,args,desktop=True),ensure_ascii=False,indent=2,allow_nan=False));return
    if a.action in ("chip","dragon-tiger","announcements","news","concepts","members","breadth","market-session"):
        from . import marketdata as md
        if a.action=="concepts": result=md.concepts()
        elif a.action=="breadth": result=md.breadth()
        elif a.action=="members":
            if not a.board: p.error("需要 --board")
            result=md.members(a.board,a.board_kind)
        elif a.action=="market-session":
            if not a.as_of: p.error("需要 --as-of")
            result=md.market_session(a.as_of)
        else:
            if not(a.symbol and a.start and a.as_of): p.error("需要证券和起止日期")
            result={"chip":md.chip_history,"dragon-tiger":md.dragon_tiger,"announcements":md.announcements,"news":md.news}[a.action](a.symbol,a.start,a.as_of)
    elif a.action=="minute-replay":
        from .minute import from_json
        if not a.replay_json: p.error("需要 --replay-json")
        with open(a.replay_json,encoding="utf-8") as f: result=from_json(load(f))
    elif a.action=="deepseek-text":
        from .deepseek import sentiment
        if not a.texts:p.error("需要 --texts JSON文本文件；本操作会调用云端")
        with open(a.texts,encoding="utf-8") as f:result=sentiment(load(f),a.deepseek_mode)
    elif a.action=="fingpt":
        from .model_runtime import fingpt_local
        if not(a.model_dir and a.texts): p.error("需要本地已授权模型与JSON文本文件")
        with open(a.texts,encoding="utf-8") as f: result=fingpt_local(load(f),a.model_dir)
    elif a.action in ("quotes","flows","sectors"):
        from .providers import quotes,flows,sector_snapshot
        if a.action=="quotes": result=quotes()
        elif a.action=="sectors": result=sector_snapshot()
        else:
            if not(a.symbol and a.start and a.as_of): p.error("需要证券、起止日期")
            result=flows(a.symbol,a.start,a.as_of)
    elif a.action=="vibe":
        from .vibe import query
        if not a.tool: p.error("需要 --tool")
        result=query(a.tool,loads(a.arguments))
    elif a.action=="vibe-config":
        from .vibe import agent_config
        if not(a.csv and a.basis and a.as_of): p.error("需要 CSV、口径、截止日期")
        result=agent_config(a.csv,a.basis,a.as_of.isoformat(),a.raw_csv)
    elif a.action=="predictions":
        from .evaluation import connect,list_predictions
        if not a.ledger: p.error("需要 --ledger")
        db=connect(a.ledger)
        try: result=list_predictions(db)
        finally: db.close()
    elif a.action=="market":
        from .market import Pool,sentiment
        if not a.market_json: p.error("需要 --market-json")
        with open(a.market_json,encoding="utf-8") as f: obj=load(f)
        def parse(x): return Pool(date.fromisoformat(x["day"]),x["boards"],frozenset(x["broken"]),x["complete"],x["source"])
        result=sentiment(parse(obj["previous"]),parse(obj["current"]),obj["returns"])
    elif a.action=="fundamentals":
        if not(a.cne_url and a.symbol and a.as_of): p.error("需要 CNEquity 接口、证券和截止日期")
        result=CNEquity(a.cne_url,os.environ.get("CNE_TOKEN")).fundamentals(a.symbol,a.as_of)
    elif a.action=="alphasift":
        result=alphasift_screen(a.strategy,a.limit)
    else:
        if not a.as_of or not a.basis: p.error("需要 --as-of 和 --basis")
        if a.csv:
            adjusted=csv_universe(a.csv,a.basis,a.as_of)
        else:
            if not a.symbol or not a.start or not(a.cne_url or a.baostock or a.akshare): p.error("需要数据源、--symbol、--start")
            if a.akshare:
                from .providers import daily
                series=daily(a.symbol,a.basis,a.start,a.as_of)
            elif a.cne_url: series=CNEquity(a.cne_url,os.environ.get("CNE_TOKEN")).bars(a.symbol,a.basis,a.start,a.as_of)
            else: series=baostock_series(a.symbol,a.basis,a.start,a.as_of)
            adjusted={series.ticker:series}
        raw=csv_universe(a.raw_csv,"raw",a.as_of) if a.raw_csv else None
        w=Workbench(adjusted,raw)
        if a.action=="web":
            from .web import serve
            serve(w,a.port);return
        if a.action=="mcp":
            from .mcp import serve
            serve(w);return
        if a.action=="factor-research":
            from .factors import experiment
            if not(a.expressions and a.train_end and a.test_end): p.error("需要表达式JSON、训练和测试日期")
            with open(a.expressions,encoding="utf-8") as f: expr=load(f)
            result=experiment(list(adjusted.values()),expr,a.horizon,a.train_end,a.test_end)
        elif a.action=="train":
            from .learning import train,predict
            if not(a.train_end and a.valid_end and a.test_end): p.error("需要独立训练、校准、测试日期")
            if a.backend=="qlib":
                from .qlib_runtime import train_qlib
                if not a.workspace: p.error("Qlib 需要 --workspace 记录训练产物")
                model,report=train_qlib(list(adjusted.values()),a.horizon,a.train_end,a.valid_end,a.test_end,a.workspace)
            else: model,report=train(list(adjusted.values()),a.horizon,a.train_end,a.valid_end,a.test_end,a.backend)
            result={"evaluation":report,"predictions":[predict(model,s,report) for s in adjusted.values() if s.bars[-1].day==s.as_of]}
        elif a.action=="snapshot":
            if not a.evidence_db: p.error("需要 --evidence-db")
            from .evidence import connect,store,series_payload
            db=connect(a.evidence_db)
            try: result={k:store(db,"series",series_payload(v)) for k,v in adjusted.items()}
            finally: db.close()
        elif a.action=="screen": result=w.screen(limit=a.limit)
        elif a.action=="portfolio":
            if not a.weights: p.error("需要 --weights JSON对象")
            result=w.portfolio(loads(a.weights),benchmark=a.benchmark)
        else:
            if not a.symbol: p.error("需要 --symbol")
            if a.action=="analyze": result=w.analyze(a.symbol,benchmark=a.benchmark,sector=a.sector)
            elif a.action=="technical": result=w.technical(a.symbol)
            elif a.action=="backtest": result=w.backtest(a.symbol,short=a.short,long=a.long,configuration=backtest_config)
            elif a.action=="walkforward": result=w.walkforward(a.symbol,train=a.train,test=a.test,configuration=backtest_config)
            elif a.action=="forecast": result=w.forecast(a.symbol,horizon=a.horizon)
            elif a.action=="kronos":
                from .model_runtime import kronos
                if not(a.kronos_checkout and a.future_sessions): p.error("需要已审查的Kronos源码目录和真实交易日历JSON")
                with open(a.future_sessions,encoding="utf-8") as f: days=[date.fromisoformat(d) for d in load(f)]
                result=kronos(w._get(a.symbol),days,a.kronos_checkout,a.paths)
            elif a.action=="research":
                from .research import build,synthesize,synthesize_deepseek
                result=build(w,a.symbol,benchmark=a.benchmark,sector=a.sector,db_path=a.evidence_db)
                if a.llm_endpoint or a.llm_model:
                    if not(a.llm_endpoint and a.llm_model): p.error("需要模型接口及模型名")
                    result=synthesize(result,a.llm_endpoint,a.llm_model,os.environ.get("ALPHASTOCK_LLM_KEY"))
                elif a.interpret:result=synthesize_deepseek(result,a.deepseek_mode)
            else:
                from .evaluation import connect,record,persist_outcome
                if not a.ledger: p.error("需要 --ledger")
                db=connect(a.ledger)
                try:
                    if a.action=="record":
                        f=w.forecast(a.symbol,horizon=a.horizon)
                        ident=record(db,**{k:f[k] for k in ("ticker","as_of","horizon","reference","lower","upper","direction","basis","model","evidence")})
                        result={**f,"prediction_id":ident}
                    else:
                        if a.prediction_id is None: p.error("需要 --prediction-id")
                        result=persist_outcome(db,a.prediction_id,w._get(a.symbol))
                finally: db.close()
    if a.evidence_db and a.action!="snapshot":
        from .evidence import connect,store
        db=connect(a.evidence_db)
        try: digest=store(db,a.action,result)
        finally: db.close()
        result={"evidence_digest":digest,"result":result}
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__": main()
