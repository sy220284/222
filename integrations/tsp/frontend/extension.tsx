import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Activity } from 'lucide-react'
import { api } from '@/lib/api'
import type { AlphaResearchInput } from '@/lib/api'
import { QK } from '@/lib/queryKeys'
import type { FrontendExtension, FrontendSlotContextMap } from '@/extensions/types'

const obj = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {}
const show = (value: unknown) => value == null ? '—' : typeof value === 'number' ? value.toLocaleString('zh-CN', { maximumFractionDigits: 4 }) : typeof value === 'string' ? value : JSON.stringify(value)
const inputClass = 'rounded border border-border bg-surface px-2 py-1.5 text-sm text-foreground'
const err = (e: unknown) => e instanceof Error ? e.message : String(e)

function Result({ data }: { data: Record<string, unknown> }) {
  const indicators = obj(data.indicators ?? data.basic)
  const scales = obj(obj(data.multi_scale).scales)
  const metrics = [['收盘', indicators.close], ['MA20', indicators.ma20], ['RSI14', indicators.rsi14], ['预测下界', data.lower], ['预测中值', data.median], ['预测上界', data.upper]].filter(([, v]) => v != null)
  const groups = [['股性', data.behavior], ['候选浪型', data.wave_candidates], ['多周期分析', Object.keys(scales).length ? scales : data.multi_scale], ['基准共振', data.resonance_detail ?? obj(data.multi_scale).resonance ?? data.relative_strength], ['量价因子', data.factors], ['限制说明', data.limitations]].filter(([, v]) => v != null)
  return <section className="space-y-3 rounded border border-border p-3">
    <div className="text-sm font-medium">研究结果 · {show(data.symbol ?? data.ticker)} · {show(data.as_of)}</div>
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">{metrics.map(([k, v]) => <div className="rounded bg-surface p-2" key={String(k)}><div className="text-xs text-muted-foreground">{String(k)}</div><div className="text-lg tabular-nums">{show(v)}</div></div>)}</div>
    {groups.map(([k, v]) => <details key={String(k)} open={k === '候选浪型'}><summary className="cursor-pointer text-sm">{String(k)}</summary><pre className="max-h-60 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(v, null, 2)}</pre></details>)}
    <div className="break-all text-xs text-muted-foreground">研究证据：{show(data.evidence_digest)} · 记录 {show(data.run_id)}</div>
    <details><summary className="cursor-pointer text-sm">完整研究结果与来源</summary><pre className="max-h-80 overflow-auto whitespace-pre-wrap break-all text-xs">{JSON.stringify(data, null, 2)}</pre></details>
  </section>
}

function useCatalog() {
  return useQuery({ queryKey: QK.alphaCatalog, queryFn: api.alphaCatalog, retry: false, refetchOnWindowFocus: false })
}

function ResearchView({ symbol, name }: { symbol: string; name?: string | null }) {
  const catalog = useCatalog()
  const entries = (catalog.data ?? []).filter(x => x.symbol === symbol && x.asset_type === 'stock')
  const [basis, setBasis] = useState<AlphaResearchInput['basis'] | ''>('')
  const selected = entries.find(x => x.basis === basis) ?? entries.find(x => x.basis === 'hfq') ?? entries[0]
  const [asOf, setAsOf] = useState('')
  const [benchmark, setBenchmark] = useState('')
  const [sector, setSector] = useState('')
  const [horizon, setHorizon] = useState(5)
  const mutation = useMutation({ mutationFn: api.alphaResearch })
  const run = (action: AlphaResearchInput['action']) => {
    if (!selected) return
    mutation.mutate({ action, ticker: symbol, basis: selected.basis, as_of: asOf || selected.as_of,
      ...(action === 'analyze' ? { ...(benchmark ? { benchmark } : {}), ...(sector ? { sector } : {}) } : {}),
      ...(action === 'forecast' ? { horizon } : {}) })
  }
  const invalid = !selected || (asOf !== '' && asOf > selected.as_of)
  return <div className="space-y-3 p-3">
    <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">222 深度研究 · {name || symbol}</h3><button className={inputClass} onClick={() => void catalog.refetch()}>刷新研究目录</button></div>
    <p className="text-xs text-muted-foreground">使用222已验证并激活的独立行情快照；不会自动拉取、预测或交易。</p>
    {catalog.isPending && <p>正在读取222研究目录…</p>}
    {catalog.isError && <p role="alert">{err(catalog.error)}</p>}
    {!catalog.isPending && !catalog.isError && !selected && <p>222 尚未加载此证券，请先导入并激活对应行情快照。</p>}
    {selected && <>
      <div className="grid grid-cols-2 gap-3">
        <label className="space-y-1 text-sm">复权口径<select className={'block w-full ' + inputClass} value={selected.basis} onChange={e => { setBasis(e.target.value as AlphaResearchInput['basis']); setAsOf(''); mutation.reset() }}>{entries.map(x => <option key={x.basis} value={x.basis}>{x.basis === 'hfq' ? '后复权' : x.basis === 'qfq' ? '前复权' : '原价'}</option>)}</select></label>
        <label className="space-y-1 text-sm">截止日期<input type="date" className={'block w-full ' + inputClass} value={asOf || selected.as_of} max={selected.as_of} onChange={e => { setAsOf(e.target.value); mutation.reset() }}/></label>
        <label className="space-y-1 text-sm">大盘基准<select className={'block w-full ' + inputClass} value={benchmark} onChange={e => { setBenchmark(e.target.value); mutation.reset() }}><option value="">不比较</option>{(catalog.data ?? []).filter(x => x.asset_type === 'index' && x.basis === 'raw').map(x => <option key={x.symbol}>{x.symbol}</option>)}</select></label>
        <label className="space-y-1 text-sm">行业基准<select className={'block w-full ' + inputClass} value={sector} onChange={e => { setSector(e.target.value); mutation.reset() }}><option value="">不比较</option>{(catalog.data ?? []).filter(x => x.asset_type === 'index' && x.basis === 'raw').map(x => <option key={x.symbol}>{x.symbol}</option>)}</select></label>
      </div>
      <div className="text-xs text-muted-foreground break-all">来源：{selected.source} · 最新日线：{selected.last_bar} · {selected.dataset_version}</div>
      <div className="flex flex-wrap items-center gap-2">
        <button className={inputClass} disabled={invalid || mutation.isPending} onClick={() => run('analyze')}>波浪、股性与共振</button>
        <button className={inputClass} disabled={invalid || mutation.isPending} onClick={() => run('technical')}>量价因子</button>
        <label className="text-sm">预测日数 <input type="number" min={1} max={60} className={inputClass + ' w-16'} value={horizon} onChange={e => { setHorizon(Number(e.target.value)); mutation.reset() }}/></label>
        <button className={inputClass} disabled={invalid || selected.basis !== 'hfq' || mutation.isPending || !Number.isInteger(horizon) || horizon < 1 || horizon > 60} onClick={() => run('forecast')}>区间预测</button>
      </div>
    </>}
    {mutation.isPending && <p role="status">正在执行222本地研究…</p>}
    {mutation.isError && <p role="alert">{err(mutation.error)}</p>}
    {mutation.data && <Result data={mutation.data}/>}
  </div>
}

export function StockResearchTab({ symbol, name }: FrontendSlotContextMap['stock-preview.tabs']) {
  return <ResearchView key={symbol} symbol={symbol} name={name}/>
}

function ResearchPage() {
  const catalog = useCatalog()
  const [ticker, setTicker] = useState('')
  const symbols = [...new Set((catalog.data ?? []).filter(x => x.asset_type === 'stock').map(x => x.symbol))]
  const symbol = symbols.includes(ticker) ? ticker : symbols[0]
  return <div className="space-y-3 p-4"><h2 className="text-lg font-semibold">222 深度研究工作台</h2>
    {catalog.isError && <p role="alert">{err(catalog.error)}</p>}
    <button className={inputClass} onClick={() => void catalog.refetch()}>刷新目录</button>
    {symbol ? <><label className="text-sm">研究证券 <select className={inputClass} value={symbol} onChange={e => setTicker(e.target.value)}>{symbols.map(x => <option key={x}>{x}</option>)}</select></label><ResearchView key={symbol} symbol={symbol}/></> : !catalog.isPending && !catalog.isError && <p>尚无激活的股票快照。</p>}
  </div>
}

const extension: FrontendExtension = {
  id: 'alphastock.research', apiVersion: 1,
  routes: [{ id: 'alphastock-research', path: '/alphastock-research', component: ResearchPage }],
  navigation: [{ id: 'alphastock-research', routeId: 'alphastock-research', label: '222 深度研究', icon: Activity, order: 80 }],
  slots: [{ name: 'stock-preview.tabs', id: 'alphastock-research', label: '222 深度研究', component: StockResearchTab, order: 80 }],
}
export default extension
