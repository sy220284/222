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


export function divergenceValues(prices, indicator, { pivotLen = 5, maxRange = 60 } = {}) {
  const len = prices.length
  const bearish = []
  const bullish = []
  if (len < pivotLen * 2 + 2) return { bearish, bullish }

  // pivot 检测：i 为 pivot 需左右各 pivotLen 根都更低（高点）或更高（低点）
  const pivotsHigh = []
  const pivotsLow = []
  for (let i = pivotLen; i < len - pivotLen; i++) {
    if (indicator[i] == null) continue
    let isHigh = true
    let isLow = true
    for (let j = 1; j <= pivotLen; j++) {
      if (prices[i] <= prices[i - j] || prices[i] <= prices[i + j]) isHigh = false
      if (prices[i] >= prices[i - j] || prices[i] >= prices[i + j]) isLow = false
      if (!isHigh && !isLow) break
    }
    if (isHigh) pivotsHigh.push(i)
    if (isLow) pivotsLow.push(i)
  }

  // 顶背离：相邻两个价格高点 pivot，价格抬高 + 指标降低
  for (let a = 0; a < pivotsHigh.length; a++) {
    for (let b = a + 1; b < pivotsHigh.length; b++) {
      const i1 = pivotsHigh[a]
      const i2 = pivotsHigh[b]
      if (i2 - i1 > maxRange) break
      if (indicator[i1] == null || indicator[i2] == null) continue
      if (prices[i2] > prices[i1] && indicator[i2] < indicator[i1]) {
        bearish.push({ i1, i2, p1: prices[i1], p2: prices[i2], v1: indicator[i1], v2: indicator[i2] })
        break // 每个 pivot 只配最近的下一个满足者，避免连环连线
      }
    }
  }
  // 底背离：相邻两个价格低点 pivot，价格降低 + 指标抬高
  for (let a = 0; a < pivotsLow.length; a++) {
    for (let b = a + 1; b < pivotsLow.length; b++) {
      const i1 = pivotsLow[a]
      const i2 = pivotsLow[b]
      if (i2 - i1 > maxRange) break
      if (indicator[i1] == null || indicator[i2] == null) continue
      if (prices[i2] < prices[i1] && indicator[i2] > indicator[i1]) {
        bullish.push({ i1, i2, p1: prices[i1], p2: prices[i2], v1: indicator[i1], v2: indicator[i2] })
        break
      }
    }
  }
  return { bearish, bullish }
}

export function satsValues(highs, lows, closes, vols, {
  atrLen = 14,
  baseMult = 2.0,
  erLen = 20,
  adaptStrength = 0.5,
  atrBaselineLen = 100,
  useAdaptive = true,
  useTqi = true,
  qualityStrength = 0.4,
  qualityCurve = 1.5,
  smoothMult = true,
  useAsymBands = true,
  asymStrength = 0.5,
  useEffAtr = true,
  useCharFlip = true,
  charFlipMinAge = 5,
  charFlipHigh = 0.55,
  charFlipLow = 0.25,
  tqiWeightEr = 0.35,
  tqiWeightVol = 0.20,
  tqiWeightStruct = 0.25,
  tqiWeightMom = 0.20,
  tqiStructLen = 20,
  tqiMomLen = 10,
  volLen = 20,
  multSmoothAlpha = 0.15,
} = {}) {
  const len = closes.length
  const rawAtr = atrValues(highs, lows, closes, atrLen)
  const atrBase = smaValues(rawAtr, atrBaselineLen)
  const outStLine = new Array(len).fill(null)
  const outUpper = new Array(len).fill(null)
  const outLower = new Array(len).fill(null)
  const outDirection = new Array(len).fill(0)
  const outTqi = new Array(len).fill(0)
  let prevLowerBand = null
  let prevUpperBand = null
  let prevDir = 0
  let prevActiveMultSm = null
  let prevPassiveMultSm = null
  let trendStartBar = 0
  const tqiWeightSum = tqiWeightEr + tqiWeightVol + tqiWeightStruct + tqiWeightMom
  const tqiWeightDenom = tqiWeightSum > 0 ? tqiWeightSum : 1
  for (let i = 0; i < len; i++) {
    if (rawAtr[i] == null || atrBase[i] == null) continue
    const atrVal = rawAtr[i]
    const volRatio = atrBase[i] !== 0 ? atrVal / atrBase[i] : 1
    let erValue = 0
    if (i >= erLen) {
      const change = Math.abs(closes[i] - closes[i - erLen])
      let volatility = 0
      for (let j = 0; j < erLen; j++) {
        volatility += Math.abs(closes[i - j] - closes[i - j - 1])
      }
      erValue = volatility !== 0 ? change / volatility : 0
    }
    const effAtr = useEffAtr ? atrVal * (0.5 + 0.5 * erValue) : atrVal
    const tqiEr = Math.max(0, Math.min(1, erValue))
    let tqiVol = 0.5
    if (vols[i] > 0 && i >= volLen) {
      let vMean = 0
      for (let j = 0; j < volLen; j++) vMean += vols[i - j]
      vMean /= volLen
      let vStdSq = 0
      for (let j = 0; j < volLen; j++) {
        const d = vols[i - j] - vMean
        vStdSq += d * d
      }
      const vStd = Math.sqrt(vStdSq / volLen)
      const volZ = vStd !== 0 ? (vols[i] - vMean) / vStd : 0
      const t = Math.max(0, Math.min(1, (volZ - (-1)) / (2 - (-1))))
      tqiVol = t
    } else {
      const t = Math.max(0, Math.min(1, (volRatio - 0.6) / (1.8 - 0.6)))
      tqiVol = t
    }
    let tqiStruct = 0
    if (i >= tqiStructLen) {
      let structHi = -Infinity
      let structLo = Infinity
      for (let j = 0; j < tqiStructLen; j++) {
        structHi = Math.max(structHi, highs[i - j])
        structLo = Math.min(structLo, lows[i - j])
      }
      const structRange = structHi - structLo
      const pricePos = structRange !== 0 ? (closes[i] - structLo) / structRange : 0.5
      tqiStruct = Math.max(0, Math.min(1, Math.abs(pricePos - 0.5) * 2))
    }
    let tqiMom = 0
    if (i >= tqiMomLen) {
      const windowChange = closes[i] - closes[i - tqiMomLen]
      let alignedBars = 0
      for (let j = 0; j < tqiMomLen; j++) {
        const barChange = closes[i - j] - closes[i - j - 1]
        if ((windowChange > 0 && barChange > 0) || (windowChange < 0 && barChange < 0)) {
          alignedBars++
        }
      }
      tqiMom = alignedBars / tqiMomLen
    }
    const tqiRaw = useTqi
      ? (tqiEr * tqiWeightEr + tqiVol * tqiWeightVol + tqiStruct * tqiWeightStruct + tqiMom * tqiWeightMom) / tqiWeightDenom
      : 0.5
    const tqi = Math.max(0, Math.min(1, tqiRaw))
    outTqi[i] = tqi
    const legacyAdaptFactor = useAdaptive ? (1 + adaptStrength * (0.5 - erValue)) : 1
    const qualityDeviation = useTqi ? Math.pow(1 - tqi, qualityCurve) : 0.5
    const tqiMult = 1 - qualityStrength + qualityStrength * (0.6 + 0.8 * qualityDeviation)
    const symMult = baseMult * legacyAdaptFactor * tqiMult
    let activeMultRaw = symMult
    let passiveMultRaw = symMult
    if (useTqi && useAsymBands) {
      const asymTighten = 1 - asymStrength * tqi * 0.3
      const asymWiden = 1 + asymStrength * tqi * 0.4
      activeMultRaw = symMult * asymTighten
      passiveMultRaw = symMult * asymWiden
    }
    const activeMultSm = prevActiveMultSm == null
      ? activeMultRaw
      : (smoothMult ? prevActiveMultSm * (1 - multSmoothAlpha) + activeMultRaw * multSmoothAlpha : activeMultRaw)
    const passiveMultSm = prevPassiveMultSm == null
      ? passiveMultRaw
      : (smoothMult ? prevPassiveMultSm * (1 - multSmoothAlpha) + passiveMultRaw * multSmoothAlpha : passiveMultRaw)
    prevActiveMultSm = activeMultSm
    prevPassiveMultSm = passiveMultSm
    const activeMult = activeMultSm
    const passiveMult = passiveMultSm
    const curPrevDir = prevDir === 0 ? 1 : prevDir
    const lowerMult = curPrevDir === 1 ? activeMult : passiveMult
    const upperMult = curPrevDir === 1 ? passiveMult : activeMult
    const hl2 = (highs[i] + lows[i]) / 2
    const lowerBandRaw = hl2 - lowerMult * effAtr
    const upperBandRaw = hl2 + upperMult * effAtr
    let lowerBand = prevLowerBand == null
      ? lowerBandRaw
      : (closes[i - 1] > prevLowerBand ? Math.max(lowerBandRaw, prevLowerBand) : lowerBandRaw)
    let upperBand = prevUpperBand == null
      ? upperBandRaw
      : (closes[i - 1] < prevUpperBand ? Math.min(upperBandRaw, prevUpperBand) : upperBandRaw)
    const priceFlipUp = prevDir === -1 && prevUpperBand != null && closes[i] > prevUpperBand
    const priceFlipDown = prevDir === 1 && prevLowerBand != null && closes[i] < prevLowerBand
    const trendAge = i - trendStartBar
    const prevTqi = i > 0 ? outTqi[i - 1] : 0.5
    const charFlipCondBase = useCharFlip && useTqi && prevTqi > charFlipHigh && tqi < charFlipLow && trendAge >= charFlipMinAge
    const charFlipDown = charFlipCondBase && curPrevDir === 1 && i > 0 && closes[i] < closes[i - 1]
    const charFlipUp = charFlipCondBase && curPrevDir === -1 && i > 0 && closes[i] > closes[i - 1]
    const finalFlipUp = priceFlipUp || charFlipUp
    const finalFlipDown = priceFlipDown || charFlipDown
    let dir = prevDir === 0 ? 1 : (finalFlipUp ? 1 : (finalFlipDown ? -1 : curPrevDir))
    if (dir !== curPrevDir) trendStartBar = i
    prevLowerBand = lowerBand
    prevUpperBand = upperBand
    prevDir = dir
    outStLine[i] = dir === 1 ? lowerBand : upperBand
    outUpper[i] = upperBand
    outLower[i] = lowerBand
    outDirection[i] = dir
  }
  return { stLine: outStLine, upper: outUpper, lower: outLower, direction: outDirection, tqi: outTqi }
}

export function alligatorValues(highs, lows, closes, jawLen = 13, teethLen = 8, lipsLen = 5, jawOffset = 8, teethOffset = 5, lipsOffset = 3) {
  const len = closes.length
  const jawRaw = smaValues((highs.map((h, i) => (h + lows[i]) / 2)), jawLen)
  const teethRaw = smaValues((highs.map((h, i) => (h + lows[i]) / 2)), teethLen)
  const lipsRaw = smaValues((highs.map((h, i) => (h + lows[i]) / 2)), lipsLen)
  const jaw = new Array(len).fill(null)
  const teeth = new Array(len).fill(null)
  const lips = new Array(len).fill(null)
  for (let i = jawOffset; i < len; i++) {
    if (jawRaw[i - jawOffset] != null) jaw[i] = jawRaw[i - jawOffset]
  }
  for (let i = teethOffset; i < len; i++) {
    if (teethRaw[i - teethOffset] != null) teeth[i] = teethRaw[i - teethOffset]
  }
  for (let i = lipsOffset; i < len; i++) {
    if (lipsRaw[i - lipsOffset] != null) lips[i] = lipsRaw[i - lipsOffset]
  }
  return { jaw, teeth, lips }
}

export function aoValues(highs, lows, fastLen = 5, slowLen = 34) {
  const len = highs.length
  const midprice = highs.map((h, i) => (h + lows[i]) / 2)
  const fastSma = smaValues(midprice, fastLen)
  const slowSma = smaValues(midprice, slowLen)
  const ao = new Array(len).fill(null)
  for (let i = 0; i < len; i++) {
    if (fastSma[i] != null && slowSma[i] != null) {
      ao[i] = fastSma[i] - slowSma[i]
    }
  }
  return ao
}

export function hullMaValues(closes, period = 9) {
  const halfLen = Math.floor(period / 2)
  const sqrtLen = Math.floor(Math.sqrt(period))
  const wmaHalf = weightedMaValues(closes, halfLen)
  const wmaFull = weightedMaValues(closes, period)
  const diff = closes.map((_, i) => {
    if (wmaHalf[i] != null && wmaFull[i] != null) return 2 * wmaHalf[i] - wmaFull[i]
    return null
  })
  const wma = weightedMaValues(diff, sqrtLen)
  return wma
}

export function adValues(highs, lows, closes, vols) {
  const len = closes.length
  if (len === 0) return []
  const ad = new Array(len).fill(0)
  for (let i = 0; i < len; i++) {
    const range = highs[i] - lows[i]
    let mfm = 0
    if (range > 0) {
      mfm = ((closes[i] - lows[i]) - (highs[i] - closes[i])) / range
    }
    const mfv = mfm * (vols[i] || 0)
    ad[i] = (i > 0 ? ad[i - 1] : 0) + mfv
  }
  return ad
}

export function trixValues(closes, period = 15) {
  const ema1 = emaFinite(closes, period)
  const ema2 = emaFinite(
    ema1.map(v => v == null ? NaN : v),
    period,
  )
  const ema3 = emaFinite(
    ema2.map(v => v == null ? NaN : v),
    period,
  )
  const trix = new Array(closes.length).fill(null)
  for (let i = 1; i < closes.length; i++) {
    if (ema3[i] != null && ema3[i - 1] != null && ema3[i - 1] !== 0) {
      trix[i] = ((ema3[i] - ema3[i - 1]) / ema3[i - 1]) * 10000
    }
  }
  return trix
}

// TRIX 斜率：TRIX 的一阶差分，衡量三重平滑动量的加速度
export function trixSlopeValues(closes, period = 15) {
  const trix = trixValues(closes, period)
  const slope = new Array(closes.length).fill(null)
  for (let i = 1; i < closes.length; i++) {
    if (trix[i] != null && trix[i - 1] != null) {
      slope[i] = trix[i] - trix[i - 1]
    }
  }
  return slope
}

export function rocValues(closes, period = 12) {
  const len = closes.length
  const roc = new Array(len).fill(null)
  for (let i = period; i < len; i++) {
    if (closes[i - period] !== 0) {
      roc[i] = ((closes[i] - closes[i - period]) / closes[i - period]) * 100
    }
  }
  return roc
}

export function fractalValues(highs, lows, period = 2) {
  const len = highs.length
  const fractalHigh = new Array(len).fill(null)
  const fractalLow = new Array(len).fill(null)
  for (let i = period; i < len - period; i++) {
    let isHigh = true
    let isLow = true
    for (let j = 1; j <= period; j++) {
      if (highs[i] <= highs[i - j] || highs[i] <= highs[i + j]) isHigh = false
      if (lows[i] >= lows[i - j] || lows[i] >= lows[i + j]) isLow = false
    }
    if (isHigh) fractalHigh[i] = highs[i]
    if (isLow) fractalLow[i] = lows[i]
  }
  return { fractalHigh, fractalLow }
}

export function chopValues(highs, lows, closes, period = 14) {
  const len = closes.length
  const chop = new Array(len).fill(null)
  for (let i = period - 1; i < len; i++) {
    let atrSum = 0
    let ok = true
    for (let j = 0; j < period; j++) {
      const idx = i - j
      let tr
      if (idx - 1 >= 0) {
        tr = Math.max(
          highs[idx] - lows[idx],
          Math.abs(highs[idx] - closes[idx - 1]),
          Math.abs(lows[idx] - closes[idx - 1]),
        )
      } else {
        tr = highs[idx] - lows[idx]
      }
      if (!Number.isFinite(tr)) { ok = false; break }
      atrSum += tr
    }
    if (!ok) continue
    const range = highs[i] - lows[i - period + 1]
    if (range <= 0) continue
    const lowIdx = i - period + 1
    let hi = -Infinity
    let lo = Infinity
    for (let j = lowIdx; j <= i; j++) {
      if (highs[j] > hi) hi = highs[j]
      if (lows[j] < lo) lo = lows[j]
    }
    const trueRange = hi - lo
    if (trueRange <= 0) continue
    chop[i] = 100 * Math.log(atrSum / trueRange) / Math.log(period)
  }
  return chop
}

export function elderRayValues(highs, lows, closes, emaPeriod = 13) {
  const ema = emaFinite(closes, emaPeriod)
  const bullPower = new Array(closes.length).fill(null)
  const bearPower = new Array(closes.length).fill(null)
  for (let i = 0; i < closes.length; i++) {
    if (ema[i] != null) {
      bullPower[i] = highs[i] - ema[i]
      bearPower[i] = lows[i] - ema[i]
    }
  }
  return { bullPower, bearPower }
}

export function chaikinOscValues(highs, lows, closes, vols, fastPeriod = 3, slowPeriod = 10) {
  const ad = adValues(highs, lows, closes, vols)
  const fastEma = emaFinite(ad.map(v => Number.isFinite(v) ? v : NaN), fastPeriod)
  const slowEma = emaFinite(ad.map(v => Number.isFinite(v) ? v : NaN), slowPeriod)
  const co = new Array(closes.length).fill(null)
  for (let i = 0; i < closes.length; i++) {
    if (fastEma[i] != null && slowEma[i] != null) {
      co[i] = fastEma[i] - slowEma[i]
    }
  }
  return co
}

export function vwapBandsValues(highs, lows, closes, vols, period = 20, mult = 2) {
  const len = closes.length
  const vwap = vwapValues(highs, lows, closes, vols, period)
  const upper = new Array(len).fill(null)
  const lower = new Array(len).fill(null)
  for (let i = 0; i < len; i++) {
    if (vwap[i] == null) continue
    let sumSq = 0
    let cnt = 0
    const start = Math.max(0, i - period + 1)
    for (let j = start; j <= i; j++) {
      const tp = (highs[j] + lows[j] + closes[j]) / 3
      const diff = tp - vwap[i]
      sumSq += diff * diff * (vols[j] || 1)
      cnt += (vols[j] || 1)
    }
    if (cnt > 0) {
      const std = Math.sqrt(sumSq / cnt)
      upper[i] = vwap[i] + mult * std
      lower[i] = vwap[i] - mult * std
    }
  }
  return { vwap, upper, lower }
}

export function massIndexValues(highs, lows, emaPeriod = 9, emaPeriod2 = 9, sumPeriod = 25) {
  const len = highs.length
  const range = new Array(len)
  for (let i = 0; i < len; i++) {
    range[i] = highs[i] - lows[i]
  }
  const singleEma = emaFinite(range, emaPeriod)
  const doubleEma = emaFinite(singleEma.map(v => v == null ? NaN : v), emaPeriod)
  const emaRatio = singleEma.map((v, i) => {
    if (v != null && doubleEma[i] != null && doubleEma[i] !== 0) return v / doubleEma[i]
    return null
  })
  const ratioEma = emaFinite(emaRatio.map(v => v == null ? NaN : v), emaPeriod2)
  const mass = new Array(len).fill(null)
  for (let i = sumPeriod - 1; i < len; i++) {
    let sum = 0
    let ok = true
    for (let j = 0; j < sumPeriod; j++) {
      if (ratioEma[i - j] == null) { ok = false; break }
      sum += ratioEma[i - j]
    }
    if (ok) mass[i] = sum
  }
  return mass
}

export function ulcerIndexValues(closes, period = 14) {
  const len = closes.length
  const ui = new Array(len).fill(null)
  for (let i = period - 1; i < len; i++) {
    let maxClose = -Infinity
    for (let j = 0; j < period; j++) {
      if (closes[i - j] > maxClose) maxClose = closes[i - j]
    }
    let sumSq = 0
    for (let j = 0; j < period; j++) {
      const pctDrawdown = ((closes[i - j] - maxClose) / maxClose) * 100
      sumSq += pctDrawdown * pctDrawdown
    }
    ui[i] = Math.sqrt(sumSq / period)
  }
  return ui
}

export function coppockValues(closes, wmaLen = 10, roc1 = 14, roc2 = 11) {
  const len = closes.length
  const rocA = new Array(len).fill(null)
  const rocB = new Array(len).fill(null)
  for (let i = roc1; i < len; i++) {
    if (closes[i - roc1] !== 0) rocA[i] = ((closes[i] - closes[i - roc1]) / closes[i - roc1]) * 100
  }
  for (let i = roc2; i < len; i++) {
    if (closes[i - roc2] !== 0) rocB[i] = ((closes[i] - closes[i - roc2]) / closes[i - roc2]) * 100
  }
  const sum = closes.map((_, i) => {
    if (rocA[i] != null && rocB[i] != null) return rocA[i] + rocB[i]
    return null
  })
  const coppock = weightedMaValues(sum, wmaLen)
  return coppock
}

export function temaValues(closes, period = 21) {
  const ema1 = emaFinite(closes, period)
  const ema2 = emaFinite(ema1.map(v => v == null ? NaN : v), period)
  const ema3 = emaFinite(ema2.map(v => v == null ? NaN : v), period)
  const tema = new Array(closes.length).fill(null)
  for (let i = 0; i < closes.length; i++) {
    if (ema1[i] != null && ema2[i] != null && ema3[i] != null) {
      tema[i] = ema1[i] + (ema1[i] - ema2[i]) + ((ema1[i] - ema2[i]) - (ema2[i] - ema3[i]))
    }
  }
  return tema
}

// TEMA 斜率组合：返回原始斜率(raw)与 EMA 平滑斜率(smoothed)
// smoothPeriod: 平滑周期，>1 时对原始斜率做 EMA 平滑，<=1 时 smoothed===raw
export function temaSlopeBundle(closes, period = 21, smoothPeriod = 5) {
  const tema = temaValues(closes, period)
  const raw = new Array(closes.length).fill(null)
  for (let i = 1; i < closes.length; i++) {
    if (tema[i] != null && tema[i - 1] != null) {
      raw[i] = tema[i] - tema[i - 1]
    }
  }
  let smoothed = raw
  if (smoothPeriod > 1) {
    smoothed = emaFinite(raw.map(v => v == null ? NaN : v), smoothPeriod)
  }
  return { raw, smoothed }
}

// TEMA 斜率（平滑后）：供信号评估等只需要单条曲线的场景使用
export function temaSlopeValues(closes, period = 21, smoothPeriod = 5) {
  return temaSlopeBundle(closes, period, smoothPeriod).smoothed
}

// 最小二乘线性回归斜率：估算序列在 [i-period+1, i] 窗口内的局部趋势（单位：数值/根）。
// 相比「一阶差分再 EMA 平滑」更低噪声、更低滞后，作为 TEMA 速度/加速度的底层估计量。
export function linregSlope(values, period) {
  const n = Math.max(2, period)
  const out = new Array(values.length).fill(null)
  if (values.length < n) return out
  const sumX = n * (n - 1) / 2
  const sumXX = n * (n - 1) * (2 * n - 1) / 6
  const denom = n * sumXX - sumX * sumX
  for (let i = n - 1; i < values.length; i++) {
    let sy = 0
    let sxy = 0
    let ok = true
    for (let j = 0; j < n; j++) {
      const v = values[i - n + 1 + j]
      if (v == null || !Number.isFinite(v)) { ok = false; break }
      sy += v
      sxy += v * j
    }
    if (!ok) { out[i] = null; continue }
    out[i] = (n * sxy - sumX * sy) / denom
  }
  return out
}

// TEMA 趋势动量（速度 + 加速度，ATR 标准化）：
// 以 TEMA(period) 为基准序列，用回归斜率估计其一阶速度 vel（再除以 ATR(14)，单位：ATR/根，无量纲），
// 再用速度差分得到二阶加速度 acc（单位：ATR/根²）。
// ATR 标准化让「过零轴」「加速度爆发」等阈值跨价格/周期尺度一致，
// 取代原「一阶差分 + EMA 平滑 + 固定百分比变化率」的尺度敏感方案。
export function temaVelocityBundle(highs, lows, closes, { period = 21, slopePeriod = 3 } = {}) {
  const tema = temaValues(closes, period)
  const atr = atrValues(highs, lows, closes, 14)
  const rawVel = linregSlope(tema, slopePeriod)
  const vel = new Array(closes.length).fill(null)
  for (let i = 0; i < closes.length; i++) {
    if (rawVel[i] != null && atr[i] != null && atr[i] > 0) vel[i] = rawVel[i] / atr[i]
  }
  const acc = new Array(closes.length).fill(null)
  for (let i = 1; i < closes.length; i++) {
    if (vel[i] != null && vel[i - 1] != null) acc[i] = vel[i] - vel[i - 1]
  }
  return { vel, acc }
}

export function smiValues(highs, lows, closes, kPeriod = 14, dPeriod = 3, emaPeriod = 3) {
  const len = closes.length
  const highest = new Array(len).fill(null)
  const lowest = new Array(len).fill(null)
  for (let i = kPeriod - 1; i < len; i++) {
    let hi = -Infinity
    let lo = Infinity
    for (let j = 0; j < kPeriod; j++) {
      if (highs[i - j] > hi) hi = highs[i - j]
      if (lows[i - j] < lo) lo = lows[i - j]
    }
    highest[i] = hi
    lowest[i] = lo
  }
  const rawSMI = new Array(len).fill(null)
  for (let i = 0; i < len; i++) {
    const range = highest[i] != null && lowest[i] != null ? highest[i] - lowest[i] : null
    if (range != null && range !== 0) {
      rawSMI[i] = 200 * ((closes[i] - (highest[i] + lowest[i]) / 2) / range)
    }
  }
  const smiLine = emaFinite(rawSMI.map(v => v == null ? NaN : v), emaPeriod)
  const signalLine = emaFinite(smiLine.map(v => v == null ? NaN : v), dPeriod)
  return { smi: smiLine, signal: signalLine }
}

export function smcValues(highs, lows, closes, opens, internalLen = 5, swingLen = 50) {
  const len = closes.length
  const swingHighs = new Array(len).fill(null)
  const swingLows = new Array(len).fill(null)
  for (let i = swingLen; i < len - swingLen; i++) {
    let isHigh = true
    let isLow = true
    for (let j = 1; j <= swingLen; j++) {
      if (highs[i] <= highs[i - j] || highs[i] <= highs[i + j]) isHigh = false
      if (lows[i] >= lows[i - j] || lows[i] >= lows[i + j]) isLow = false
      if (!isHigh && !isLow) break
    }
    if (isHigh) swingHighs[i] = highs[i]
    if (isLow) swingLows[i] = lows[i]
  }
  const intHighs = new Array(len).fill(null)
  const intLows = new Array(len).fill(null)
  for (let i = internalLen; i < len - internalLen; i++) {
    let isHigh = true
    let isLow = true
    for (let j = 1; j <= internalLen; j++) {
      if (highs[i] <= highs[i - j] || highs[i] <= highs[i + j]) isHigh = false
      if (lows[i] >= lows[i - j] || lows[i] >= lows[i + j]) isLow = false
      if (!isHigh && !isLow) break
    }
    if (isHigh) intHighs[i] = highs[i]
    if (isLow) intLows[i] = lows[i]
  }
  const bosLines = []
  const chochLines = []
  let lastHighIdx = -1
  let lastLowIdx = -1
  let lastHighVal = -Infinity
  let lastLowVal = Infinity
  let trend = 0
  for (let i = 0; i < len; i++) {
    if (intHighs[i] != null) {
      if (lastHighIdx >= 0 && intHighs[i] > lastHighVal) {
        if (trend === -1) {
          chochLines.push({ time: i, fromIdx: lastHighIdx, fromPrice: lastHighVal, toIdx: i, toPrice: intHighs[i], type: 'choch', bull: true })
          trend = 1
        } else if (trend === 1) {
          bosLines.push({ time: i, fromIdx: lastHighIdx, fromPrice: lastHighVal, toIdx: i, toPrice: intHighs[i], type: 'bos', bull: true })
        }
        if (trend === 0) trend = 1
      }
      lastHighIdx = i
      lastHighVal = intHighs[i]
    }
    if (intLows[i] != null) {
      if (lastLowIdx >= 0 && intLows[i] < lastLowVal) {
        if (trend === 1) {
          chochLines.push({ time: i, fromIdx: lastLowIdx, fromPrice: lastLowVal, toIdx: i, toPrice: intLows[i], type: 'choch', bull: false })
          trend = -1
        } else if (trend === -1) {
          bosLines.push({ time: i, fromIdx: lastLowIdx, fromPrice: lastLowVal, toIdx: i, toPrice: intLows[i], type: 'bos', bull: false })
        }
        if (trend === 0) trend = -1
      }
      lastLowIdx = i
      lastLowVal = intLows[i]
    }
  }
  const swingBosLines = []
  const swingChochLines = []
  let sLastHighIdx = -1
  let sLastLowIdx = -1
  let sLastHighVal = -Infinity
  let sLastLowVal = Infinity
  let sTrend = 0
  for (let i = 0; i < len; i++) {
    if (swingHighs[i] != null) {
      if (sLastHighIdx >= 0 && swingHighs[i] > sLastHighVal) {
        if (sTrend === -1) {
          swingChochLines.push({ time: i, fromIdx: sLastHighIdx, fromPrice: sLastHighVal, toIdx: i, toPrice: swingHighs[i], type: 'choch', bull: true })
          sTrend = 1
        } else if (sTrend === 1) {
          swingBosLines.push({ time: i, fromIdx: sLastHighIdx, fromPrice: sLastHighVal, toIdx: i, toPrice: swingHighs[i], type: 'bos', bull: true })
        }
        if (sTrend === 0) sTrend = 1
      }
      sLastHighIdx = i
      sLastHighVal = swingHighs[i]
    }
    if (swingLows[i] != null) {
      if (sLastLowIdx >= 0 && swingLows[i] < sLastLowVal) {
        if (sTrend === 1) {
          swingChochLines.push({ time: i, fromIdx: sLastLowIdx, fromPrice: sLastLowVal, toIdx: i, toPrice: swingLows[i], type: 'choch', bull: false })
          sTrend = -1
        } else if (sTrend === -1) {
          swingBosLines.push({ time: i, fromIdx: sLastLowIdx, fromPrice: sLastLowVal, toIdx: i, toPrice: swingLows[i], type: 'bos', bull: false })
        }
        if (sTrend === 0) sTrend = -1
      }
      sLastLowIdx = i
      sLastLowVal = swingLows[i]
    }
  }
  const fvgZones = []
  for (let i = 2; i < len; i++) {
    const bullFvgTop = lows[i]
    const bullFvgBot = highs[i - 2]
    if (bullFvgTop > bullFvgBot) {
      fvgZones.push({ startIdx: i - 2, endIdx: i, top: bullFvgTop, bot: bullFvgBot, bull: true, mitigated: false, mitigatedIdx: null })
    }
    const bearFvgBot = highs[i]
    const bearFvgTop = lows[i - 2]
    if (bearFvgBot < bearFvgTop) {
      fvgZones.push({ startIdx: i - 2, endIdx: i, top: bearFvgTop, bot: bearFvgBot, bull: false, mitigated: false, mitigatedIdx: null })
    }
  }
  for (let fi = 0; fi < fvgZones.length; fi++) {
    const fz = fvgZones[fi]
    for (let k = fz.endIdx + 1; k < len; k++) {
      if (fz.bull && lows[k] <= fz.bot) {
        fz.mitigated = true
        fz.mitigatedIdx = k
        break
      }
      if (!fz.bull && highs[k] >= fz.top) {
        fz.mitigated = true
        fz.mitigatedIdx = k
        break
      }
    }
  }
  const atrArr = atrValues(highs, lows, closes, 14)
  const orderBlocks = []
  for (let i = 1; i < len; i++) {
    const isBullOB = closes[i] > highs[i - 1] && closes[i - 1] < opens[i - 1]
    const isBearOB = closes[i] < lows[i - 1] && closes[i - 1] > opens[i - 1]
    if (isBullOB) {
      const obTop = Math.max(opens[i - 1], closes[i - 1])
      const obBot = lows[i - 1]
      const atrVal = atrArr[i] != null ? atrArr[i] : 0
      if (obTop - obBot <= 3 * atrVal || atrVal === 0) {
        orderBlocks.push({ idx: i - 1, top: obTop, bot: obBot, bull: true, mitigated: false, mitigatedIdx: null })
      }
    }
    if (isBearOB) {
      const obTop = highs[i - 1]
      const obBot = Math.min(opens[i - 1], closes[i - 1])
      const atrVal = atrArr[i] != null ? atrArr[i] : 0
      if (obTop - obBot <= 3 * atrVal || atrVal === 0) {
        orderBlocks.push({ idx: i - 1, top: obTop, bot: obBot, bull: false, mitigated: false, mitigatedIdx: null })
      }
    }
  }
  for (let oi = 0; oi < orderBlocks.length; oi++) {
    const ob = orderBlocks[oi]
    for (let k = ob.idx + 2; k < len; k++) {
      if (ob.bull && lows[k] <= ob.bot) {
        ob.mitigated = true
        ob.mitigatedIdx = k
        break
      }
      if (!ob.bull && highs[k] >= ob.top) {
        ob.mitigated = true
        ob.mitigatedIdx = k
        break
      }
    }
  }
  const swingHighPoints = []
  const swingLowPoints = []
  for (let i = 0; i < len; i++) {
    if (swingHighs[i] != null) swingHighPoints.push({ idx: i, price: swingHighs[i] })
    if (swingLows[i] != null) swingLowPoints.push({ idx: i, price: swingLows[i] })
  }
  const intHighPoints = []
  const intLowPoints = []
  for (let i = 0; i < len; i++) {
    if (intHighs[i] != null) intHighPoints.push({ idx: i, price: intHighs[i] })
    if (intLows[i] != null) intLowPoints.push({ idx: i, price: intLows[i] })
  }
  return {
    swingHighs,
    swingLows,
    intHighs,
    intLows,
    bosLines,
    chochLines,
    swingBosLines,
    swingChochLines,
    fvgZones,
    orderBlocks,
    swingHighPoints,
    swingLowPoints,
    intHighPoints,
    intLowPoints,
  }
}
