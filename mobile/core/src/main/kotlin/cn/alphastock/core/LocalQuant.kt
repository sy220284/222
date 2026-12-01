package cn.alphastock.core

import kotlin.math.ceil
import kotlin.math.sqrt

data class ReturnInterval(val samples: Int, val reference: Double, val lower: Double,
                          val median: Double, val upper: Double, val positiveFraction: Double)

/** Same non-overlapping historical-return method as Python forecast.py.
 * Caller must prove ordered, complete, as-of-aligned hfq data before calculation.
 */
object LocalForecast {
    fun historicalDistribution(close: DoubleArray, horizon: Int = 5, minSamples: Int = 20): ReturnInterval {
        require(horizon in 1..250 && minSamples >= 2 && close.all { it.isFinite() && it > 0 })
        val returns = ArrayList<Double>()
        var i = close.lastIndex
        while (i >= horizon) {
            val value = close[i] / close[i - horizon] - 1
            require(value.isFinite())
            returns.add(value)
            i -= horizon
        }
        require(returns.size >= minSamples) { "独立历史区间样本不足" }
        val sorted = returns.sorted()
        fun q(p: Double): Double {
            val j = (sorted.size - 1) * p
            val k = j.toInt()
            return sorted[k] + (j - k) * (sorted[minOf(k + 1, sorted.lastIndex)] - sorted[k])
        }
        val ref = close.last()
        val prices = listOf(ref * (1 + q(.1)), ref * (1 + q(.5)), ref * (1 + q(.9)))
        require(prices.all { it.isFinite() && it > 0 })
        return ReturnInterval(returns.size, ref, prices[0], prices[1], prices[2],
            returns.count { it > 0 }.toDouble() / returns.size)
    }
}

/** Numeric standardized Ridge: bounded memory, no Python or model weights.
 * Fit only on a caller-frozen training set; sample partitions and feature contracts
 * are separate migration gates.
 */
data class RidgeParameters(val mean: DoubleArray, val scale: DoubleArray, val coef: DoubleArray, val intercept: Double) {
    init {
        require(coef.isNotEmpty() && mean.size == coef.size && scale.size == coef.size &&
            mean.all(Double::isFinite) && scale.all { it.isFinite() && it > 0 } &&
            coef.all(Double::isFinite) && intercept.isFinite())
    }
    fun predict(x: DoubleArray): Double {
        require(x.size == coef.size && x.all(Double::isFinite))
        val p = intercept + x.indices.sumOf { coef[it] * (x[it] - mean[it]) / scale[it] }
        require(p.isFinite())
        return p
    }
}
object LocalRidge {
    fun fit(x: List<DoubleArray>, y: DoubleArray, alpha: Double): RidgeParameters {
        require(x.size in 2..100_000 && x.size == y.size && y.all(Double::isFinite) &&
                alpha.isFinite() && alpha > 0)
        val n = x.size
        val d = x.first().size
        require(d in 1..40 && x.all { it.size == d && it.all(Double::isFinite) })
        val mean = DoubleArray(d) { j -> x.sumOf { it[j] } / n }
        val scale = DoubleArray(d) { j ->
            val std = sqrt(x.sumOf { val v = it[j] - mean[j]; v * v } / n)
            if (std == 0.0) 1.0 else std
        }
        val intercept = y.average()
        require(mean.all(Double::isFinite) && scale.all { it.isFinite() && it > 0 } && intercept.isFinite())
        val a = Array(d) { DoubleArray(d) }
        val rhs = DoubleArray(d)
        for (i in x.indices) {
            val z = DoubleArray(d) { j -> (x[i][j] - mean[j]) / scale[j] }
            for (j in 0 until d) {
                rhs[j] += z[j] * (y[i] - intercept)
                for (k in 0..j) a[j][k] += z[j] * z[k]
            }
        }
        for (j in 0 until d) a[j][j] += alpha
        // Positive-definite normal equations, Cholesky solve.
        val l = Array(d) { DoubleArray(d) }
        for (j in 0 until d) for (k in 0..j) {
            val v = a[j][k] - (0 until k).sumOf { l[j][it] * l[k][it] }
            if (j == k) {
                require(v.isFinite() && v > 0) { "拟合矩阵数值不稳定" }
                l[j][k] = sqrt(v)
            } else l[j][k] = v / l[k][k]
        }
        val z = DoubleArray(d)
        for (j in 0 until d) z[j] = (rhs[j] - (0 until j).sumOf { l[j][it] * z[it] }) / l[j][j]
        val c = DoubleArray(d)
        for (j in d-1 downTo 0) c[j] = (z[j] - (j+1 until d).sumOf { l[it][j] * c[it] }) / l[j][j]
        return RidgeParameters(mean, scale, c, intercept)
    }
}
