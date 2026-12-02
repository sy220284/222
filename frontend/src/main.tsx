import React,{useEffect,useMemo,useRef,useState} from "react";
import {createRoot} from "react-dom/client";
import {QueryClient,QueryClientProvider,useQuery,useMutation,useQueryClient} from "@tanstack/react-query";
import {session,call,useView,object,array,download,type Json,type Obj,type Action,type CatalogRow,type Schema} from "./api";
import {groups,names,controls,type Field} from "./metadata";
import {PriceChart,ResultChart} from "./charts";
import {StockResearch} from "./research";
import "./style.css";
const queryClient=new QueryClient({defaultOptions:{queries:{retry:false,refetchOnWindowFocus:false,staleTime:30000}}});
const common=new Set(["ticker","basis","as_of","benchmark"]);
const mutationActions=new Set(["import_csv","fetch_daily","fetch_index","fetch_execution_pair","sina-adjust","sina-hfq","storage-migrate"]);
const title=(name:string)=>names[name]||name;
const taskLabels:Record<string,string>={queued:"等待启动",running:"运行中",cancelling:"正在取消",cancelled:"已取消",completed:"已完成",timed_out:"已超时",interrupted:"已中断",failed:"失败"};
const terminal=new Set(["completed","cancelled","failed","timed_out","interrupted"]);
const format=(v:Json|undefined)=>v===null||v===undefined?"—":typeof v==="number"?Number.isInteger(v)?String(v):v.toFixed(3):typeof v==="object"?JSON.stringify(v):String(v);
function RowTable({rows}:{rows:Obj[]}){
 const [page,setPage]=useState(0),[search,setSearch]=useState("");
 const filtered=useMemo(()=>rows.filter(r=>!search||Object.values(r).some(v=>format(v).toLowerCase().includes(search.toLowerCase()))),[rows,search]);
 const fields=useMemo(()=>[...new Set(rows.slice(0,50).flatMap(r=>Object.keys(r)))].filter(k=>!rows.some(r=>r[k]!==null&&typeof r[k]==="object")).slice(0,16),[rows]);
 const size=50,last=Math.max(0,Math.ceil(filtered.length/size)-1),current=Math.min(page,last);
 if(!rows.length)return <p className="muted">无记录</p>;
 if(!fields.length)return null;
 return <div className="table-card"><div className="table-toolbar"><span>{filtered.length} 条记录</span><input aria-label="表格筛选" placeholder="筛选当前结果" value={search} onChange={e=>{setSearch(e.target.value);setPage(0)}}/></div><div className="scroll"><table><thead><tr>{fields.map(f=><th key={f}>{f}</th>)}</tr></thead><tbody>{filtered.slice(current*size,(current+1)*size).map((r,i)=><tr key={i}>{fields.map(k=><td key={k}>{format(r[k])}</td>)}</tr>)}</tbody></table></div><div className="pager"><button disabled={current===0} onClick={()=>setPage(current-1)}>上一页</button><span>{current+1} / {last+1}</span><button disabled={current===last} onClick={()=>setPage(current+1)}>下一页</button></div></div>;
}
function Evidence({value}:{value:Json}){return <details className="evidence"><summary>查看完整数据与证据</summary><pre>{JSON.stringify(value,null,2)}</pre></details>}
function TaskPanel({task,token}:{task:Obj;token:string}){
 const id=Number(task.id),[events,setEvents]=useState<Obj[]>([]),[state,setState]=useState(String(task.state)),[msg,setMsg]=useState("连接任务事件"),[result,setResult]=useState<Json>(),[generation,reconnect]=useState(0),cursor=useRef(0);
 useEffect(()=>{const abort=new AbortController();async function watch(){
  try{const response=await fetch("/api/tasks/"+id+"/events",{headers:{"X-AlphaStock-Token":token,"Last-Event-ID":String(cursor.current)},signal:abort.signal});if(!response.ok)throw Error((await response.json()).error);if(!response.body)throw Error("任务事件流不可用");
   setMsg("已连接任务事件");const reader=response.body.getReader(),decoder=new TextDecoder();let pending="";
   while(true){const {done,value}=await reader.read();if(done)break;pending+=decoder.decode(value,{stream:true});let end:number;while((end=pending.indexOf("\n\n"))>=0){const frame=pending.slice(0,end);pending=pending.slice(end+2);const data=frame.split("\n").find(l=>l.startsWith("data: "));if(!data)continue;const item=object(JSON.parse(data.slice(6)));if(Number(item.sequence)<=cursor.current)continue;cursor.current=Number(item.sequence);setEvents(old=>[...old,item]);setState(String(item.state))}}
   if(!abort.signal.aborted)setMsg("连接已结束，可从上次事件序号继续读取");
  }catch(e){if(!abort.signal.aborted)setMsg("连接中断："+String(e))}
 }void watch();return()=>abort.abort()},[id,token,generation]);
 async function action(name:string,args:Obj){try{const x=object(await call(token,name,args));if(name==="task-status"){if(!x.result_digest)throw Error("没有归档结果");setResult(x.result);setMsg("已载入归档结果 "+x.result_digest)}else setState(String(x.state))}catch(e){setMsg(String(e))}}
 return <div className="task-panel"><h3>任务 {id} · {taskLabels[state]||state}</h3><div className="task-actions"><button onClick={()=>void action("task-cancel",{id})} disabled={terminal.has(state)}>取消任务</button><button onClick={()=>void action("task-status",{id,include_result:true})} disabled={state!=="completed"}>查看归档结果</button><button onClick={()=>reconnect(n=>n+1)}>重新连接事件</button></div><ol className="timeline">{events.map(e=><li key={String(e.sequence)}><strong>{taskLabels[String(e.state)]||String(e.state)}</strong><span>{String(e.occurred_at)} {e.error?String(e.error):""}</span></li>)}</ol><p role="status" className="muted">{msg}</p>{result!==undefined&&<Result action={String(task.action||"research")} value={result} token={token}/>}</div>;
}
const financialLabels:Record<string,[string,string]>={goodwill_assets:["商誉 / 总资产","%"],goodwill_equity:["商誉 / 净资产","%"],receivables_assets:["应收 / 总资产","%"],receivables_yoy:["应收同比","%"],inventory_yoy:["存货同比","%"],revenue_yoy:["营业收入同比","%"],liabilities_assets:["资产负债率","%"],current_ratio:["流动比率","倍"],cash_current_liabilities:["现金 / 流动负债","倍"],receivables_revenue_cumulative:["应收 / 累计收入","%"],operating_cashflow_net_profit_provider:["经营现金流 / 净利润","倍"],operating_cashflow_revenue_provider:["经营现金流 / 营收","%"],roe_provider:["ROE（供应商口径）","%"],receivables_growth_minus_revenue_growth:["应收增速减营收增速","百分点"]};
function FinancialRisk({value}:{value:Obj}){
 const metrics=object(value.metrics);
 return <section className="research-block"><div className="security-heading"><div><h2>{format(value.symbol)} · 财务风险</h2><p>报告期 {format(value.period)} / 研究截止 {format(value.as_of)} / 同比 {format(value.comparison_period)}</p></div></div><p className="muted">历史披露日期已核对；供应商财务数据可能回填，未证明为严格历史版本。</p><div className="metrics">{Object.entries(financialLabels).map(([key,[label,unit]])=>{const v=metrics[key];return <div className="metric" key={key}><span>{label}</span><strong>{typeof v==="number"?(v*(unit==="倍"?1:100)).toFixed(2)+" "+unit:"未知"}</strong></div>})}</div><h4>原始科目与披露依据（人民币）</h4><div className="scroll"><table><thead><tr><th>报告期</th><th>原始科目</th><th>金额（元）</th><th>已核对披露日</th><th>原公告</th></tr></thead><tbody>{array(value.rows).map((row,i)=><tr key={i}><td>{format(row.period)}</td><td>{format(row.provider_field)}</td><td>{typeof row.value==="number"?row.value.toLocaleString("zh-CN"):"未知"}</td><td>{format(row.published_date)}</td><td>{typeof row.filing_url==="string"&&/^https?:\/\//.test(row.filing_url)?<a href={row.filing_url} target="_blank" rel="noopener noreferrer">查看公告</a>:"—"}</td></tr>)}</tbody></table></div>{Array.isArray(value.limitations)&&<ul>{value.limitations.map((v,i)=><li key={i}>{format(v)}</li>)}</ul>}</section>
}
function EvidenceWindow({initial,token}:{initial:Obj;token:string}){
 const [value,setValue]=useState(initial),[error,setError]=useState(""),[pending,setPending]=useState(false);
 const limit=Number(initial.request_limit||200);
 const rows=array(value.rows);
 async function move(offset:number){
  setPending(true);setError("");
  try{const filter=object(initial.filters);const v=object(await call(token,"evidence-window",{digest:initial.digest,section:initial.section,...filter,offset,limit}));setValue(v)}catch(e){setError(String(e))}finally{setPending(false)}
 }
 return <section className="research-block"><h3>冻结证据 · {format(value.kind)} / {format(value.section)}</h3><p className="muted">观察日期用于筛选，不能直接认定为信息披露日期或严格历史版本。</p><div className="receipt">摘要 {format(value.digest)} · {format(value.storage)} · 共 {format(value.total)} 条</div><RowTable rows={rows.map(row=>({序号:row.ordinal,...object(row.record)}))}/><div className="pager"><button onClick={()=>void move(Math.max(0,Number(value.offset)-limit))} disabled={pending||Number(value.offset)===0}>上一批证据</button><span>{rows.length?Number(value.offset)+1:0}–{Number(value.offset)+rows.length} / {format(value.total)}</span><button onClick={()=>void move(Number(value.next_offset))} disabled={pending||value.next_offset===null}>下一批证据</button></div>{error&&<p role="alert">{error}</p>}<Evidence value={value}/></section>
}
function Result({action,value,token}:{action:string;value:Json;token:string}){
 const x=object(value),rows=Array.isArray(value)?array(value):[],metrics=action==="analyze"?Object.entries(object(x.indicators)).filter(([k])=>["close","ma5","ma20","ma60","rsi14","macd_hist","atr14","volume_ratio20"].includes(k)):Object.entries(x).filter(([,v])=>v===null||typeof v==="number"||typeof v==="boolean");
 const chartRows=action==="daily-window"?array(x.rows):[];
 if(action==="evidence-window")return <EvidenceWindow initial={x} token={token}/>;
 return <>{x.run_id&&<div className="receipt">研究编号：{String(x.run_id)} · 已归档 {x.evidence_digest?String(x.evidence_digest).slice(0,12):""}</div>}{action.startsWith("task-")&&x.id?<TaskPanel key={String(x.id)} task={x} token={token}/>:<>
 {action==="analyze"&&<StockResearch result={x}/>}{action==="financial-risk"&&<FinancialRisk value={x}/>}
 {action!=="analyze"&&metrics.length>0&&<div className="metrics">{metrics.map(([k,v])=><div className="metric" key={k}><span>{k}</span><strong>{format(v)}</strong></div>)}</div>}
 {chartRows.length>0&&<PriceChart rows={chartRows} swings={array(x.confirmed_swings)}/>}
 {array(x.equity).length>0&&<ResultChart rows={array(x.equity)} kind="equity" label="组合净值与资金曲线"/>}
 {array(x.picks).length>0&&<ResultChart rows={array(x.picks)} kind="ranking" label="选股评分"/>}
 {rows.length>0&&<RowTable rows={rows}/>}
 {Object.entries(x).filter(([k,v])=>k!=="chart"&&!(action==="financial-risk"&&k==="rows")&&(action!=="analyze"||!["confirmed_swings","wave_candidates"].includes(k))&&Array.isArray(v)&&array(v).length>0).map(([k,v])=><section className="result-section" key={k}><h3>{k}</h3><RowTable rows={array(v)}/></section>)}</>}
 <Evidence value={value}/><button onClick={()=>download(action,value)}>导出完整 JSON</button></>;
}
function fieldsFor(action:Action):Field[]{
 const specs=controls[action.name]||[],props=action.inputSchema.properties||{};
 if(["minute-strategy","minute-replay","portfolio-review"].includes(action.name))return specs;
 const fields=specs.filter(([name])=>name in props);
 for(const [name,p] of Object.entries(props)){if(common.has(name)||fields.some(f=>f[0]===name))continue;
  const kind=p.type==="array"||p.type==="object"?"json":p.type==="number"||p.type==="integer"?"number":p.type==="boolean"?"checkbox":/date|_end|^start$/.test(name)?"date":"text";
  fields.push([name,name,kind,""]);
 }return fields;
}
function FieldInput({field,required}:{field:Field;required:boolean}){
 const [key,label,type,def]=field;
 return <label>{label}{type==="select"?<select name={key} data-type={type} defaultValue={Array.isArray(def)?def[0]:""}>{Array.isArray(def)&&def.map(o=><option key={o}>{o}</option>)}</select>:type==="json"?<textarea name={key} data-type={type} defaultValue={typeof def==="string"?def:""} rows={4} required={required}/>:<input name={key} data-type={type} type={type} defaultValue={type==="checkbox"||type==="file"?undefined:String(def??"")} required={type!=="checkbox"&&required} accept={type==="file"?".csv,text/csv":undefined} step={type==="number"?"any":undefined}/>}</label>;
}
function Workbench(){
 const view=useView(),qc=useQueryClient(),boot=useQuery({queryKey:["session"],queryFn:session});
 const token=boot.data?.token||"",actions=boot.data?.actions||[];
 const catalog=useQuery({queryKey:["catalog",token],enabled:!!token,queryFn:async()=>await call(token,"catalog",{}) as unknown as CatalogRow[]});
 useEffect(()=>{if(catalog.data?.length)view.initialize(catalog.data[0])},[catalog.data]);
 const selected=actions.find(a=>a.name===view.action);
 const [result,setResult]=useState<Json>(),[status,setStatus]=useState("加载工作区"),[activeGroup,setActiveGroup]=useState<string>("数据管理"),request=useRef(0);
 useEffect(()=>{if(catalog.isSuccess)setStatus("工作区已加载");if(boot.error||catalog.error)setStatus(String(boot.error||catalog.error))},[boot.error,catalog.error,catalog.isSuccess]);
 const mutation=useMutation({mutationFn:({action,args}:{action:string;args:Obj})=>call(token,action,args)});
 function select(action:string){request.current++;setResult(undefined);setStatus("设置参数后执行");view.select(action)}
 async function submit(event:React.FormEvent<HTMLFormElement>){
  event.preventDefault();if(!selected)return;const ident=++request.current,action=selected.name,props=selected.inputSchema.properties||{};setStatus("计算或获取数据中");
  try{let args:Obj={};const vals={ticker:view.ticker,basis:view.basis,as_of:view.asof,benchmark:view.benchmark};
   for(const [k,v] of Object.entries(vals))if(k in props&&v)args[k]=v;
   for(const input of Array.from(event.currentTarget.querySelectorAll<HTMLInputElement|HTMLTextAreaElement|HTMLSelectElement>("[name]"))){
    const type=input.dataset.type;if(type==="checkbox"){args[input.name]=(input as HTMLInputElement).checked;continue}
    if(type==="file"){const file=(input as HTMLInputElement).files?.[0];if(!file)throw Error("请选择 CSV");args[input.name]=await file.text();continue}
    if(!input.value.trim())continue;
    args[input.name]=type==="json"?JSON.parse(input.value):type==="number"?Number(input.value):input.value;
   }
   if(["minute-strategy","minute-replay"].includes(action))args=object(args.payload);
   if(action==="portfolio-review"){if(args.record_type==="task_id"){args.task_id=args.id;delete args.id}delete args.record_type}
   const out=await mutation.mutateAsync({action,args});if(ident!==request.current)return;
   setResult(action==="evidence-window"?{...object(out),request_limit:args.limit||200,filters:Object.fromEntries(["symbol","start","end"].filter(k=>k in args).map(k=>[k,args[k]]))}:out);setStatus(object(out).status==="partial_not_activated"?"行情存在未知交易日，已留档，未启用":"操作完成");
   if(mutationActions.has(action))await qc.invalidateQueries({queryKey:["catalog",token]});
  }catch(e){if(ident===request.current)setStatus("失败："+String(e))}
 }
 const allGroups={...groups};const listed=new Set(Object.values(groups).flat());const extras=actions.filter(a=>!listed.has(a.name)).map(a=>a.name);if(extras.length)allGroups["其他工具"]=extras;
 const filtered=Object.entries(allGroups).map(([g,items])=>[g,items.filter(a=>actions.some(t=>t.name===a)&&(!view.filter||title(a).includes(view.filter)||a.includes(view.filter)))] as const).filter(([,items])=>items.length);
 return <><header className="topbar"><div className="brand"><div className="brand-mark">A</div><div><span>ALPHASTOCK / 222</span><h1>A 股投研工作台</h1></div></div><div className="header-right"><span className="tag">本地研究 · 不接实盘</span><span>{catalog.data?.length??0} 个行情快照</span></div></header>
 <main><aside><div className="context"><h2>研究上下文</h2><label>研究证券<input id="ticker" list="symbols" value={view.ticker} onChange={e=>view.set("ticker",e.target.value)} placeholder="600519.SH"/></label><datalist id="symbols">{catalog.data?.map((r,i)=><option key={i} value={r.symbol}/>)}</datalist><label>研究截止日<input id="asof" type="date" value={view.asof} onChange={e=>view.set("asof",e.target.value)}/></label><label>复权<select id="basis" value={view.basis} onChange={e=>view.set("basis",e.target.value)}><option value="hfq">后复权</option><option value="raw">原始价</option><option value="qfq">前复权</option></select></label><label>基准证券<input id="benchmark" list="symbols" value={view.benchmark} onChange={e=>view.set("benchmark",e.target.value)}/></label></div>
 <input className="nav-search" aria-label="搜索功能" placeholder="搜索功能 / 工具" value={view.filter} onChange={e=>view.set("filter",e.target.value)}/>
 <nav id="nav">{filtered.map(([g,items])=><details key={g} open={true}><summary>{g}</summary>{items.map(a=><button key={a} className={view.action===a?"selected":""} onClick={()=>{setActiveGroup(g);select(a)}}>{title(a)}</button>)}</details>)}</nav><p className="muted">所有研究由用户主动触发。缺失证据明确展示。</p></aside>
 <section className="workspace"><div className="workspace-heading"><div><span className="eyebrow">{activeGroup}</span><h2>{title(view.action)}</h2><p>{selected?.description}</p></div><div id="status" role="status" aria-live="polite">{status}</div></div>
 {selected&&<form id="form" key={selected.name} onSubmit={submit}><div className="fields">{fieldsFor(selected).map(f=><FieldInput key={f[0]} field={f} required={selected.inputSchema.required?.includes(f[0])||["payload","record_type"].includes(f[0])||false}/>)}</div><button className="primary" type="submit" disabled={mutation.isPending}>执行研究</button></form>}
 <div id="content">{result!==undefined?<Result key={String(request.current)} action={view.action} value={result} token={token}/>:view.action==="catalog"&&catalog.data?<Result action="catalog" value={catalog.data as unknown as Json} token={token}/>:<div className="empty">设置研究参数后查看结果与证据</div>}</div>
 </section></main></>;
}
createRoot(document.getElementById("root")!).render(<QueryClientProvider client={queryClient}><Workbench/></QueryClientProvider>);
