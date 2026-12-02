import {useMemo,useState} from "react";
import {PriceChart} from "./charts";
import {array,object,type Json,type Obj} from "./api";
const labels:Record<string,string>={day:"日线",week:"周线",month:"月线",up:"上涨",down:"下跌",flat:"横盘",unknown:"样本不足",market:"市场基准",sector:"行业基准",high:"高点",low:"低点"};
const text=(v:Json|undefined)=>v===undefined||v===null?"—":typeof v==="number"?v.toFixed(2):String(v);
const pct=(v:Json|undefined)=>typeof v==="number"?(v*100).toFixed(2)+"%":"—";
const list=(v:Json|undefined)=>Array.isArray(v)?v.filter(x=>typeof x==="string") as string[]:[];
function ValueGrid({rows}:{rows:[string,string][]}){return <div className="metrics">{rows.map(([name,value])=><div className="metric" key={name}><span>{name}</span><strong>{value}</strong></div>)}</div>}
export function StockResearch({result}:{result:Obj}){
 const [period,setPeriod]=useState("day"),[averages,setAverages]=useState([5,20,60]);
 const scale=object(result.multi_scale),scales=object(scale.scales),profile=object(scale.behavior),resonance=object(scale.resonance_detail),indicators=object(result.indicators),periodCharts=object(result.period_charts);
 const charts=useMemo(()=>({day:array(result.chart),week:array(periodCharts.week),month:array(periodCharts.month)}),[result]);
 const pivots=useMemo(()=>array(result.confirmed_swings),[result]);
 const empty=useMemo<Obj[]>(()=>[],[]);
 const active=charts[period as keyof typeof charts];
 const patterns=array(result.wave_candidates).slice(-5).reverse();
 const recent=pivots.slice(-12).reverse();
 const warnings=[...list(result.warnings),...list(result.limitations),...list(scale.limitations)];
 return <div className="stock-research">
 <div className="security-heading"><div><span className="eyebrow">证券 / {text(result.basis)}</span><h2>{text(result.symbol)} <b>{text(indicators.close)}</b></h2><p>截至 {text(result.as_of)} · 最后行情 {text(result.last_bar)} · {text(result.dataset_version)}</p></div><span className="source-label">来源：{text(result.source)}</span></div>
 <div className="period-tools"><div role="group" aria-label="行情周期">{["day","week","month"].map(p=><button type="button" key={p} aria-pressed={period===p} onClick={()=>setPeriod(p)}>{labels[p]}</button>)}</div><div role="group" aria-label="均线叠加">{[5,20,60].map(n=><button type="button" key={n} aria-pressed={averages.includes(n)} onClick={()=>setAverages(old=>old.includes(n)?old.filter(x=>x!==n):[...old,n].sort((a,b)=>a-b))}>MA{n}</button>)}</div></div>
 {active.length?<PriceChart rows={active} swings={period==="day"?pivots:empty} period={labels[period]} averages={averages}/>:<p className="empty">该周期无可用行情</p>}
 {period!=="day"&&<p className="muted">最后一个聚合周期的指标为暂态，尚未参与波浪确认。</p>}
 <section className="research-block"><h3>多周期趋势</h3><div className="scroll"><table><thead><tr><th>周期</th><th>趋势</th><th>行情根数</th><th>确认周期</th><th>MA20</th><th>RSI14</th><th>MACD</th></tr></thead><tbody>{["day","week","month"].map(p=>{const x=object(scales[p]),i=object(x.indicators);return <tr key={p}><td>{labels[p]}</td><td>{labels[String(x.trend)]||"—"}</td><td>{text(x.bars)}</td><td>{text(x.confirmed_periods)}</td><td>{text(i.ma20)}</td><td>{text(i.rsi14)}</td><td>{text(i.macd_hist)}</td></tr>})}</tbody></table></div></section>
 <section className="research-block"><h3>股性与历史风险</h3><ValueGrid rows={[["年化波动率",pct(profile.annualized_volatility)],["历史最大回撤",pct(profile.max_drawdown)],["上涨交易日比例",pct(profile.positive_day_ratio)],["波段上涨中位数",pct(profile.median_advance)],["波段回撤中位数",pct(profile.median_pullback)],["ATR / 收盘价",pct(profile.atr14_fraction)],["有效收益样本",text(profile.return_samples)],["确认波段",text(profile.confirmed_swings)]]}/><p className="muted">{text(profile.warning)}</p></section>
 <section className="research-block"><h3>市场及行业共振</h3>{["market","sector"].map(kind=>{const x=object(resonance[kind]),p=object(x.periods);return <div key={kind}><h4>{labels[kind]} · {x.status==="available"?text(x.symbol):"未提供基准"}</h4>{x.status==="available"&&<div className="scroll"><table><thead><tr><th>周期</th><th>相关系数</th><th>Beta</th><th>同向比例</th><th>相对收益</th><th>有效样本</th></tr></thead><tbody>{["day","week","month"].map(k=>{const d=object(p[k]);return <tr key={k}><td>{labels[k]}</td><td>{text(d.correlation)}</td><td>{text(d.beta)}</td><td>{pct(d.same_direction_fraction)}</td><td>{pct(d.relative_return)}</td><td>{text(d.samples)}</td></tr>})}</tbody></table></div>}</div>})}</section>
 <section className="research-block"><h3>波浪候选与确认节点</h3><p className="muted">仅展示已经确认的历史几何候选与回撤参考，不将候选当作确定浪型或未来预测。</p>{patterns.length?<div className="scroll"><table><thead><tr><th>确认日</th><th>方向</th><th>二浪回撤</th><th>三浪延伸</th><th>几何参考区间</th></tr></thead><tbody>{patterns.map((p,i)=><tr key={i}><td>{text(p.known_at)}</td><td>{labels[String(p.direction)]||"—"}</td><td>{pct(p.wave2_retracement)}</td><td>{text(p.wave3_extension)}</td><td>{Array.isArray(p.retracement_reference)?p.retracement_reference.map(text).join(" — "):"—"}</td></tr>)}</tbody></table></div>:<p className="empty">当前样本暂无满足标准的五浪候选</p>}
 {recent.length>0&&<div className="scroll"><table><thead><tr><th>转折日</th><th>确认日</th><th>类型</th><th>收盘价</th></tr></thead><tbody>{recent.map(p=><tr key={String(p.pivot_date)}><td>{text(p.pivot_date)}</td><td>{text(p.confirmed_at)}</td><td>{labels[String(p.kind)]||"—"}</td><td>{text(p.price)}</td></tr>)}</tbody></table></div>}</section>
 {warnings.length>0&&<section className="research-block"><h3>数据质量与适用范围</h3><ul>{warnings.map((w,i)=><li key={i}>{w}</li>)}</ul></section>}
 </div>;
}
