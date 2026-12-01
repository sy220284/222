// SPDX-License-Identifier: GPL-3.0
// Upstream ArvinLovegood/go-stock@bafd0f6f7dcffbcd5b5f677c165b9b01e41cd4b8; exact candle and chip formula reference.
export function candlePatternsValues(opens, highs, lows, closes) {
  const len = closes.length
  const bullish = []
  const bearish = []
  for (let i = 2; i < len; i++) {
    const o = opens[i], h = highs[i], l = lows[i], c = closes[i]
    if (![o, h, l, c].every(Number.isFinite)) continue
    const range = h - l
    if (range <= 0) continue
    const body = Math.abs(c - o)
    const upShadow = h - Math.max(o, c)
    const loShadow = Math.min(o, c) - l

    // 三根组合形态（优先级最高，基于 i-2..i，无未来数据）
    const o1 = opens[i - 2], c1 = closes[i - 2], h1 = highs[i - 2], l1 = lows[i - 2]
    const o2 = opens[i - 1], c2 = closes[i - 1], h2 = highs[i - 1], l2 = lows[i - 1]
    if ([o1, c1, h1, l1, o2, c2, h2, l2].every(Number.isFinite)) {
      const body1 = Math.abs(c1 - o1)
      const body2 = Math.abs(c2 - o2)
      // 启明星：长阴 + 小实体（跳空低开更佳） + 阳线收复阴线实体一半
      if (c1 < o1 && c > o && body2 <= body1 * 0.6 && o2 <= c1 && c > (o1 + c1) / 2 && body1 > 0) {
        bullish.push({ idx: i, name: '启明星' })
        continue
      }
      // 黄昏星：长阳 + 小实体 + 阴线跌破阳线实体一半
      if (c1 > o1 && c < o && body2 <= body1 * 0.6 && o2 >= c1 && c < (o1 + c1) / 2 && body1 > 0) {
        bearish.push({ idx: i, name: '黄昏星' })
        continue
      }
      // 红三兵：三连阳且逐级抬升，开盘在前一根实体内，收盘贴近最高价
      const c0p = closes[i - 3], o0p = opens[i - 3]
      if (i >= 3 && [c0p, o0p].every(Number.isFinite)) {
        if (c1 > o1 && c2 > o2 && c > o
          && c > c2 && c2 > c1
          && o2 > o1 && o2 < c1 && o > o2 && o < c2
          && (h - c) <= Math.max(body, range * 0.15) * 1.5) {
          bullish.push({ idx: i, name: '红三兵' })
          continue
        }
        // 三只乌鸦：三连阴且逐级下探
        if (c1 < o1 && c2 < o2 && c < o
          && c < c2 && c2 < c1
          && o2 < o1 && o2 > c1 && o < o2 && o > c2) {
          bearish.push({ idx: i, name: '三只乌鸦' })
          continue
        }
      }
    }

    const prevC = closes[i - 1], prevO = opens[i - 1]
    if ([prevC, prevO].every(Number.isFinite)) {
      const prevBody = Math.abs(prevC - prevO)
      // 看涨吞没：阴线后阳线完整包住前一根实体
      if (prevC < prevO && c > o && c >= prevO && o <= prevC && body > prevBody && prevBody > 0) {
        bullish.push({ idx: i, name: '看涨吞没' })
        continue
      }
      // 看跌吞没：阳线后阴线完整包住前一根实体
      if (prevC > prevO && c < o && c <= prevO && o >= prevC && body > prevBody && prevBody > 0) {
        bearish.push({ idx: i, name: '看跌吞没' })
        continue
      }
    }

    // 趋势上下文（近 5 根收盘方向）
    const ctx = i >= 5 && Number.isFinite(closes[i - 5]) ? (c < closes[i - 5] ? 'down' : 'up') : null
    if (body > 0) {
      // 长下影：跌势中=锤头（看涨），涨势中=上吊线（看跌）
      if (loShadow >= body * 2 && upShadow <= body) {
        if (ctx === 'down') bullish.push({ idx: i, name: '锤头' })
        else if (ctx === 'up') bearish.push({ idx: i, name: '上吊线' })
        continue
      }
      // 长上影：涨势中=流星（看跌），跌势中=倒锤头（看涨）
      if (upShadow >= body * 2 && loShadow <= body) {
        if (ctx === 'up') bearish.push({ idx: i, name: '流星' })
        else if (ctx === 'down') bullish.push({ idx: i, name: '倒锤头' })
        continue
      }
    }
  }
  return { bullish, bearish }
}

function parseFloatPct(s) {
  const v = parseFloat(String(s ?? '').replace(/%/g, '').trim())
  return Number.isFinite(v) ? v / 100 : 0
}

export function chipBarCostCenter(r) {
  const h = Number(r.high)
  const l = Number(r.low)
  const c = Number(r.close)
  const o = Number(r.open)
  const vol = Number(r.volume)
  const amt = Number(r.amount)
  const hlOk = Number.isFinite(h) && Number.isFinite(l) && h > 0 && l > 0 && h >= l
  if (!hlOk) return null
  if (Number.isFinite(amt) && amt > 0 && Number.isFinite(vol) && vol > 0) {
    const vwap = amt / vol
    if (Number.isFinite(vwap) && vwap > 0) return Math.min(h, Math.max(l, vwap))
  }
  if ([h, l, c].every(Number.isFinite) && c > 0) {
    const tp = (h + l + c) / 3
    if (Number.isFinite(tp)) return Math.min(h, Math.max(l, tp))
  }
  if ([h, l, o, c].every(Number.isFinite) && o > 0 && c > 0) {
    const tp = (h + l + o + c) / 4
    if (Number.isFinite(tp)) return Math.min(h, Math.max(l, tp))
  }
  return (h + l) / 2
}

export function addChipVolumeKernel(dist, bins, minP, width, low, high, vol, center) {
  if (vol <= 0 || low <= 0 || high <= 0) return
  let lo = low
  let hi = high
  if (hi < lo) [lo, hi] = [hi, lo]
  const span = hi - lo
  const loIdx = Math.max(0, Math.min(bins - 1, Math.floor((lo - minP) / width)))
  const hiIdx = Math.max(0, Math.min(bins - 1, Math.floor((hi - minP) / width)))
  if (hiIdx < loIdx) return
  if (span < 1e-9 * Math.max(1, hi)) {
    const i = Math.max(0, Math.min(bins - 1, Math.floor(((lo + hi) / 2 - minP) / width)))
    dist[i] += vol
    return
  }
  let m = center
  if (!Number.isFinite(m)) m = (lo + hi) / 2
  m = Math.min(hi, Math.max(lo, m))
  const sigma = Math.max(span * 0.18, hi * 1e-6, 1e-6)
  let wsum = 0
  for (let i = loIdx; i <= hiIdx; i++) {
    const bc = minP + (i + 0.5) * width
    if (bc < lo || bc > hi) continue
    const d = (bc - m) / sigma
    wsum += Math.exp(-0.5 * d * d)
  }
  if (wsum <= 0) {
    const cnt = hiIdx - loIdx + 1
    const add = vol / cnt
    for (let i = loIdx; i <= hiIdx; i++) dist[i] += add
    return
  }
  for (let i = loIdx; i <= hiIdx; i++) {
    const bc = minP + (i + 0.5) * width
    if (bc < lo || bc > hi) continue
    const d = (bc - m) / sigma
    const w = Math.exp(-0.5 * d * d)
    dist[i] += (vol * w) / wsum
  }
}

export function calcChipDistribution(rows, bins) {
  if (!rows?.length || bins <= 0) return { items: [], avgCost: 0, profitRatio: 0, current: 0 }
  let minP = Infinity, maxP = 0
  for (const r of rows) {
    const lo = Number(r.low) || 0
    const hi = Number(r.high) || 0
    if (lo > 0 && lo < minP) minP = lo
    if (hi > 0 && hi > maxP) maxP = hi
  }
  if (minP <= 0 || maxP <= 0 || maxP < minP) return { items: [], avgCost: 0, profitRatio: 0, current: 0 }
  if (maxP === minP) maxP = minP * 1.001
  const width = (maxP - minP) / bins
  if (width <= 0) return { items: [], avgCost: 0, profitRatio: 0, current: 0 }
  const dist = new Float64Array(bins)
  for (const r of rows) {
    let turn = parseFloatPct(r.turnoverRate)
    if (turn < 0) turn = 0
    if (turn > 0.98) turn = 0.98
    const remain = 1.0 - turn
    for (let i = 0; i < bins; i++) dist[i] *= remain
    const low = Number(r.low) || 0
    const high = Number(r.high) || 0
    const vol = Number(r.volume) || 0
    if (vol <= 0 || low <= 0 || high <= 0) continue
    const center = chipBarCostCenter(r)
    addChipVolumeKernel(dist, bins, minP, width, low, high, vol, center)
  }
  let sum = 0
  for (let i = 0; i < bins; i++) sum += dist[i]
  const cur = Number(rows[rows.length - 1].close) || Number(rows[rows.length - 1].high) || 0
  const items = []
  let avgCost = 0, profitVol = 0
  for (let i = 0; i < bins; i++) {
    const center = minP + (i + 0.5) * width
    const v = dist[i]
    const ratio = sum > 0 ? v / sum : 0
    items.push({ price: Math.round(center * 10000) / 10000, vol: Math.round(v * 10000) / 10000, ratio: Math.round(ratio * 1e6) / 1e6 })
    avgCost += v * center
    if (center <= cur) profitVol += v
  }
  if (sum > 0) avgCost /= sum
  const profitRatio = sum > 0 ? profitVol / sum : 0
  return { items, avgCost: Math.round(avgCost * 10000) / 10000, profitRatio: Math.round(profitRatio * 1e6) / 1e6, current: Math.round(cur * 10000) / 10000, minPrice: minP, maxPrice: maxP }
}

/**
 * 获利比例历史序列：沿 K 线逐根推进筹码分布（换手衰减 + 当根成交量分布），逐根记录
 * 「当前价以下的筹码占比」（获利盘比例 0~1）。算法与 calcChipDistribution 完全同口径，
 * 区别仅在于逐根快照输出，用于画副图曲线与信号评估。
 * @param {Array<{low,high,close,volume,amount,turnoverRate}>} rows 按 day 升序的原始 K 线行
 * @param {number} bins 价格分档数（默认 50，越小越平滑且越快）
 * @returns {{ratios:number[], avgCosts:number[]}} 与 rows 等长；前几根筹码未成形时为 0
 */
export function profitRatioSeries(rows, bins = 50) {
  const n = rows?.length || 0
  const ratios = new Array(n).fill(0)
  const avgCosts = new Array(n).fill(0)
  if (!n || bins <= 0) return { ratios, avgCosts }
  let minP = Infinity, maxP = 0
  for (const r of rows) {
    const lo = Number(r.low) || 0
    const hi = Number(r.high) || 0
    if (lo > 0 && lo < minP) minP = lo
    if (hi > 0 && hi > maxP) maxP = hi
  }
  if (minP <= 0 || maxP <= 0 || maxP < minP) return { ratios, avgCosts }
  if (maxP === minP) maxP = minP * 1.001
  const width = (maxP - minP) / bins
  if (width <= 0) return { ratios, avgCosts }
  const dist = new Float64Array(bins)
  for (let k = 0; k < n; k++) {
    const r = rows[k]
    let turn = parseFloatPct(r.turnoverRate)
    if (turn < 0) turn = 0
    if (turn > 0.98) turn = 0.98
    const remain = 1.0 - turn
    for (let i = 0; i < bins; i++) dist[i] *= remain
    const low = Number(r.low) || 0
    const high = Number(r.high) || 0
    const vol = Number(r.volume) || 0
    if (vol > 0 && low > 0 && high > 0) {
      addChipVolumeKernel(dist, bins, minP, width, low, high, vol, chipBarCostCenter(r))
    }
    let sum = 0
    for (let i = 0; i < bins; i++) sum += dist[i]
    if (sum <= 0) continue
    const cur = Number(r.close) || Number(r.high) || 0
    let profitVol = 0
    let costAcc = 0
    for (let i = 0; i < bins; i++) {
      const center = minP + (i + 0.5) * width
      costAcc += dist[i] * center
      if (center <= cur) profitVol += dist[i]
    }
    ratios[k] = Math.round((profitVol / sum) * 1e6) / 1e6
    avgCosts[k] = Math.round((costAcc / sum) * 10000) / 10000
  }
  return { ratios, avgCosts }
}

export function smaValues(closes, period) {
  const out = []
  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      out.push(null)
      continue
    }
    let s = 0
    for (let j = 0; j < period; j++) s += closes[i - j]
    out.push(s / period)
  }
  return out
}

export function emaFinite(values, period) {
  const out = []
  const k = 2 / (period + 1)
  let ema = null
  for (let i = 0; i < values.length; i++) {
    const v = values[i]
    if (!Number.isFinite(v)) {
      out.push(null)
      continue
    }
    if (ema === null) {
      if (i < period - 1) {
        out.push(null)
        continue
      }
      let s = 0
      let ok = true
      for (let j = i - period + 1; j <= i; j++) {
        if (!Number.isFinite(values[j])) {
          ok = false
          break
        }
        s += values[j]
      }
      if (!ok) {
        out.push(null)
        continue
      }
      ema = s / period
      out.push(ema)
    } else {
      ema = v * k + ema * (1 - k)
      out.push(ema)
    }
  }
  return out
}

export function emaLeadingNull(series, period) {
  const out = series.map(() => null)
  const k = 2 / (period + 1)
  let ema = null
  let sum = 0
  let cnt = 0
  for (let i = 0; i < series.length; i++) {
    const v = series[i]
    if (v == null || !Number.isFinite(v)) {
      out[i] = null
      continue
    }
    if (ema === null) {
      sum += v
      cnt++
      if (cnt < period) {
        out[i] = null
        continue
      }
      if (cnt === period) {
        ema = sum / period
        out[i] = ema
      }
    } else {
      ema = v * k + ema * (1 - k)
      out[i] = ema
    }
  }
  return out
}

export function weightedMaValues(values, period) {
  const out = []
  const denom = period * (period + 1) / 2
  for (let i = 0; i < values.length; i++) {
    if (i < period - 1) { out.push(null); continue }
    let sum = 0
    let ok = true
    for (let j = 0; j < period; j++) {
      const v = values[i - period + 1 + j]
      if (v == null || !Number.isFinite(v)) { ok = false; break }
      sum += v * (j + 1)
    }
    out.push(ok ? sum / denom : null)
  }
  return out
}

export function bollingerBands(closes, period, mult) {
  const mid = smaValues(closes, period)
  const upper = []
  const lower = []
  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      upper.push(null)
      lower.push(null)
      continue
    }
    const m = mid[i]
    let sumSq = 0
    for (let j = 0; j < period; j++) {
      const d = closes[i - j] - m
      sumSq += d * d
    }
    const std = Math.sqrt(sumSq / period)
    upper.push(m + mult * std)
    lower.push(m - mult * std)
  }
  return { upper, mid, lower }
}

export function obvValues(closes, vols) {
  if (!closes.length) return []
  const out = []
  let obv = vols[0] || 0
  out.push(obv)
  for (let i = 1; i < closes.length; i++) {
    const ch = closes[i] - closes[i - 1]
    if (ch > 0) obv += vols[i] || 0
    else if (ch < 0) obv -= vols[i] || 0
    out.push(obv)
  }
  return out
}

export function macdBundle(closes) {
  const ema12 = emaFinite(closes, 12)
  const ema26 = emaFinite(closes, 26)
  const dif = closes.map((_, i) =>
    ema12[i] != null && ema26[i] != null ? ema12[i] - ema26[i] : null,
  )
  const dea = emaLeadingNull(dif, 9)
  const hist = dif.map((d, i) =>
    d != null && dea[i] != null ? 2 * (d - dea[i]) : null,
  )
  return { dif, dea, hist }
}

export function kdjBundle(highs, lows, closes, n = 9) {
  const len = closes.length
  const rsv = new Array(len).fill(null)
  for (let i = n - 1; i < len; i++) {
    let hn = -Infinity
    let ln = Infinity
    for (let j = 0; j < n; j++) {
      hn = Math.max(hn, highs[i - j])
      ln = Math.min(ln, lows[i - j])
    }
    const c = closes[i]
    rsv[i] = hn === ln ? 50 : ((c - ln) / (hn - ln)) * 100
  }
  const K = new Array(len).fill(null)
  const D = new Array(len).fill(null)
  const J = new Array(len).fill(null)
  let pk = 50
  let pd = 50
  for (let i = 0; i < len; i++) {
    const r = rsv[i]
    if (r == null) continue
    pk = (2 * pk + r) / 3
    pd = (2 * pd + pk) / 3
    K[i] = pk
    D[i] = pd
    J[i] = 3 * pk - 2 * pd
  }
  return { K, D, J }
}

export function rsiBundle(closes, period = 14) {
  const out = new Array(closes.length).fill(null)
  for (let i = period; i < closes.length; i++) {
    let gain = 0
    let loss = 0
    for (let j = 0; j < period; j++) {
      const ch = closes[i - j] - closes[i - j - 1]
      if (ch >= 0) gain += ch
      else loss -= ch
    }
    const ag = gain / period
    const al = loss / period
    out[i] = al === 0 ? 100 : 100 - 100 / (1 + ag / al)
  }
  return out
}

export function atrValues(highs, lows, closes, period = 14) {
  const len = closes.length
  if (len < 2) return new Array(len).fill(null)
  const tr = new Array(len).fill(null)
  tr[0] = highs[0] - lows[0]
  for (let i = 1; i < len; i++) {
    tr[i] = Math.max(
      highs[i] - lows[i],
      Math.abs(highs[i] - closes[i - 1]),
      Math.abs(lows[i] - closes[i - 1]),
    )
  }
  const out = new Array(len).fill(null)
  let sum = 0
  for (let i = 0; i < period && i < len; i++) {
    sum += tr[i]
  }
  if (len >= period) {
    out[period - 1] = sum / period
    for (let i = period; i < len; i++) {
      out[i] = (out[i - 1] * (period - 1) + tr[i]) / period
    }
  }
  return out
}

export function vwapValues(highs, lows, closes, vols, period = 20) {
  const len = closes.length
  const out = new Array(len).fill(null)
  for (let i = period - 1; i < len; i++) {
    let sumPV = 0
    let sumV = 0
    for (let j = 0; j < period; j++) {
      const tp = (highs[i - j] + lows[i - j] + closes[i - j]) / 3
      sumPV += tp * vols[i - j]
      sumV += vols[i - j]
    }
    out[i] = sumV > 0 ? sumPV / sumV : null
  }
  return out
}

export function mfiValues(highs, lows, closes, vols, period = 14) {
  const len = closes.length
  if (len < 2) return new Array(len).fill(null)
  const tp = closes.map((_, i) => (highs[i] + lows[i] + closes[i]) / 3)
  const mf = tp.map((t, i) => t * vols[i])
  const out = new Array(len).fill(null)
  for (let i = period; i < len; i++) {
    let posMF = 0
    let negMF = 0
    for (let j = 0; j < period; j++) {
      const idx = i - j
      if (tp[idx] > tp[idx - 1]) posMF += mf[idx]
      else if (tp[idx] < tp[idx - 1]) negMF += mf[idx]
    }
    out[i] = negMF === 0 ? 100 : 100 - 100 / (1 + posMF / negMF)
  }
  return out
}

