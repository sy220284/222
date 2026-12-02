// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, expect, it, vi } from 'vitest'
import extension, { StockResearchTab } from './extension'
const mocks = vi.hoisted(() => ({ catalog: vi.fn(), research: vi.fn() }))
vi.mock('@/lib/api', () => ({ api: { alphaCatalog: mocks.catalog, alphaResearch: mocks.research } }))
Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true })
const rootNode = document.createElement('div')
document.body.append(rootNode)
const flush = async (predicate: () => boolean) => {
  for (let i = 0; i < 40 && !predicate(); i++) await act(async () => { await new Promise(resolve => setTimeout(resolve, 10)) })
  expect(predicate()).toBe(true)
}
afterEach(() => { vi.clearAllMocks() })
it('registers the actual native route and stock tab, computes only on click and displays evidence', async () => {
  mocks.catalog.mockResolvedValue([{ symbol: '600519.SH', basis: 'hfq', as_of: '2024-03-20', last_bar: '2024-03-20', asset_type: 'stock', source: 'fixture', dataset_version: 'v1' }])
  mocks.research.mockResolvedValue({ symbol: '600519.SH', evidence_digest: 'fixture-evidence', wave_candidates: [] })
  expect(extension.routes?.[0].path).toBe('/alphastock-research')
  expect(extension.slots?.[0].name).toBe('stock-preview.tabs')
  const root = createRoot(rootNode)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  try {
    await act(async () => root.render(<QueryClientProvider client={client}><StockResearchTab symbol="600519.SH" name="贵州茅台"/></QueryClientProvider>))
    await flush(() => rootNode.textContent?.includes('波浪、股性与共振') ?? false)
    expect(mocks.research).not.toHaveBeenCalled()
    const button = [...rootNode.querySelectorAll('button')].find(x => x.textContent === '波浪、股性与共振')!
    await act(async () => button.click())
    await flush(() => rootNode.textContent?.includes('fixture-evidence') ?? false)
    expect(mocks.research).toHaveBeenCalledWith({ action: 'analyze', ticker: '600519.SH', basis: 'hfq', as_of: '2024-03-20' }, expect.anything())
    await act(async () => root.render(<QueryClientProvider client={client}><StockResearchTab symbol="000001.SZ" name="平安银行"/></QueryClientProvider>))
    await flush(() => rootNode.textContent?.includes('尚未加载此证券') ?? false)
    expect(rootNode.textContent).not.toContain('fixture-evidence')
  } finally {
    await act(async () => root.unmount())
    client.clear()
  }
})
