package cn.alphastock.core

import kotlin.test.*
import kotlinx.serialization.json.*

class MobileCoreTest {
    @Test fun historicalDistributionMatchesReference() {
        val close = doubleArrayOf(100.0, 110.0, 100.0, 120.0, 100.0, 130.0)
        val r = LocalForecast.historicalDistribution(close, 1, 2)
        assertEquals(5, r.samples)
        assertEquals(143.0, r.median, 1e-9)
        assertEquals(.6, r.positiveFraction, 1e-12)
        assertFailsWith<IllegalArgumentException> { LocalForecast.historicalDistribution(doubleArrayOf(1.0), 1, 2) }
    }
    @Test fun ridgeExactStandardizedSolve() {
        val m = LocalRidge.fit(listOf(doubleArrayOf(-1.0), doubleArrayOf(1.0)), doubleArrayOf(-2.0, 2.0), 2.0)
        assertEquals(1.0, m.predict(doubleArrayOf(1.0)), 1e-12)
        val constant = LocalRidge.fit(listOf(doubleArrayOf(1.0), doubleArrayOf(1.0)), doubleArrayOf(2.0, 4.0), 1.0)
        assertEquals(3.0, constant.predict(doubleArrayOf(7.0)), 1e-12)
    }
    private fun response(ids: List<String>, finish: String = "stop"): JsonObject = buildJsonObject {
        put("id", "test-response"); put("model", "deepseek-flash")
        put("choices", buildJsonArray { add(buildJsonObject {
            put("finish_reason", finish)
            put("message", buildJsonObject { put("content", buildJsonObject {
                put("claims", buildJsonArray { add(buildJsonObject {
                    put("text", "基于数据的判断")
                    put("evidence_ids", JsonArray(ids.map { JsonPrimitive(it) }))
                }) })
                put("risks", JsonArray(emptyList())); put("missing", JsonArray(emptyList()))
            }.toString()) })
        }) })
    }
    @Test fun strictDeepSeekContract() {
        val facts = buildJsonObject { put("price", 12.3) }
        val client = DeepSeekAnalysis(CloudTransport { key, body ->
            assertEquals("test-key", key)
            assertEquals("deepseek-flash", body["model"]!!.jsonPrimitive.content)
            assertEquals("disabled", body["thinking"]!!.jsonObject["type"]!!.jsonPrimitive.content)
            assertFalse(body.toString().contains(key))
            response(listOf("price"))
        })
        assertEquals(listOf("price"), client.analyze("test-key", facts, "分析", AnalysisMode.FAST).claims.single().evidenceIds)
        for (bad in listOf(response(listOf("unknown")), response(listOf("price"), "length"))) {
            assertFailsWith<IllegalArgumentException> {
                DeepSeekAnalysis(CloudTransport { _, _ -> bad }).analyze("test-key", facts, "分析", AnalysisMode.FAST)
            }
        }
    }
}
