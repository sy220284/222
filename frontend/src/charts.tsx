import {useEffect,useRef} from "react";
import {createChart,CandlestickSeries,HistogramSeries,LineSeries,createSeriesMarkers,type Time,type UTCTimestamp} from "lightweight-charts";
import * as echarts from "echarts/core";
import {LineChart,BarChart,HeatmapChart} from "echarts/charts";
import {GridComponent,TooltipComponent,DataZoomComponent,VisualMapComponent,LegendComponent} from "echarts/components";
import {CanvasRenderer} from "echarts/renderers";
import {type Obj,array} from "./api";
echarts.use([LineChart,BarChart,HeatmapChart,GridComponent,TooltipComponent,DataZoomComponent,VisualMapComponent,LegendComponent,CanvasRenderer]);
const finite=(v:unknown):v is number=>typeof v==="number"&&Number.isFinite(v);
export function PriceChart({rows,swings=[],period="日线",averages=[20]}:{rows:Obj[];swings?:Obj[];period?:string;averages?:number[]}){
 const ref=useRef<HTMLDivElement>(null);
 useEffect(()=>{const root=ref.current;if(!root)return;
  const data=rows.flatMap(r=>{const day=r.day??r.trade_date;
    return typeof day==="string"&&finite(r.open)&&finite(r.high)&&finite(r.low)&&finite(r.close)?[{time:day as Time,open:r.open,high:r.high,low:r.low,close:r.close,volume:finite(r.volume)?r.volume:null,ma5:finite(r.ma5)?r.ma5:null,ma20:finite(r.ma20)?r.ma20:null,ma60:finite(r.ma60)?r.ma60:null}]:[]});
  if(!data.length)return;
  const chart=createChart(root,{width:root.clientWidth,height:420,layout:{background:{color:"#ffffff"},textColor:"#52606e"},grid:{vertLines:{color:"#f0f3f6"},horzLines:{color:"#e9edf1"}},rightPriceScale:{borderColor:"#dfe5eb"},timeScale:{borderColor:"#dfe5eb"}});
  const candles=chart.addSeries(CandlestickSeries,{upColor:"#be443c",downColor:"#16836d",borderVisible:false,wickUpColor:"#be443c",wickDownColor:"#16836d"});
  candles.setData(data.map(({time,open,high,low,close})=>({time,open,high,low,close})));
  const volume=chart.addSeries(HistogramSeries,{priceScaleId:"",priceFormat:{type:"volume"}});
  volume.priceScale().applyOptions({scaleMargins:{top:.78,bottom:0}});
  volume.setData(data.flatMap(r=>r.volume===null?[]:[{time:r.time,value:r.volume,color:r.close>=r.open?"#be443c66":"#16836d66"}]));
  const colors:Record<number,string>={5:"#567cac",20:"#9e7726",60:"#8a5b9b"};
  for(const n of averages){
   const ma=chart.addSeries(LineSeries,{color:colors[n],lineWidth:1,priceLineVisible:false,lastValueVisible:false});
   ma.setData(data.flatMap(r=>{
    const value=n===5?r.ma5:n===20?r.ma20:r.ma60;
    return value===null?[]:[{time:r.time,value}];
   }));
  }
  const dates=new Set(data.map(r=>r.time));const marks=swings.flatMap(r=>typeof r.pivot_date==="string"&&dates.has(r.pivot_date as Time)?[{time:r.pivot_date as Time,position:r.kind==="high"?"aboveBar" as const:"belowBar" as const,shape:r.kind==="high"?"arrowDown" as const:"arrowUp" as const,color:r.kind==="high"?"#b96f23":"#16836d",text:r.kind==="high"?"高":"低"}]:[]).sort((a,b)=>String(a.time).localeCompare(String(b.time)));
  if(marks.length)createSeriesMarkers(candles,marks);
  chart.timeScale().fitContent();
  const resize=new ResizeObserver(()=>chart.applyOptions({width:root.clientWidth}));resize.observe(root);
  return()=>{resize.disconnect();chart.remove()};
 },[rows,swings,averages]);
 return <div className="chart-card"><div className="chart-title">价格走势 <span>{period} · {averages.map(n=>"MA"+n).join(" / ")} · 成交量 · 确认波段</span></div><div ref={ref} className="financial-chart" aria-label="可缩放交互K线图"/></div>;
}
export function ResultChart({rows,kind,label}:{rows:Obj[];kind:"equity"|"ranking";label:string}){
 const ref=useRef<HTMLDivElement>(null);
 useEffect(()=>{const root=ref.current;if(!root)return;
  const data=kind==="equity"?rows.flatMap(r=>typeof (r.date??r.day)==="string"&&finite(r.equity)?[{name:String(r.date??r.day),value:r.equity}]:[]):rows.flatMap(r=>typeof r.symbol==="string"&&finite(r.score)?[{name:r.symbol,value:r.score}]:[]).slice(0,30);
  if(!data.length)return;
  const chart=echarts.init(root,undefined,{renderer:"canvas"});
  chart.setOption({animation:false,color:["#166d8b"],tooltip:{trigger:"axis"},grid:{left:65,right:18,top:24,bottom:46},xAxis:{type:"category",data:data.map(r=>r.name),axisLabel:{hideOverlap:true}},yAxis:{type:"value",scale:kind==="equity"},dataZoom:[{type:"inside"}],series:[{type:kind==="equity"?"line":"bar",data:data.map(r=>r.value),showSymbol:false,areaStyle:kind==="equity"?{opacity:.12}:undefined}]});
  const resize=new ResizeObserver(()=>chart.resize());resize.observe(root);return()=>{resize.disconnect();chart.dispose()};
 },[rows,kind]);
 return <div className="chart-card"><div className="chart-title">{label}</div><div className="summary-chart" ref={ref} aria-label={label}/></div>;
}
