package com.hotradar.app.data

import kotlinx.serialization.Serializable

/**
 * 与采集端 docs/CONTRACT.md 一一对应。
 * 规则：字段只增不改；解码时 ignoreUnknownKeys，采集端加字段不会把 App 打挂。
 */

@Serializable
data class Meta(
    val schema: Int = 1,
    val version: String = "",
    val scheduledFor: String? = null,
    val generatedAt: String = "",
    val runId: String? = null,
    val durationMs: Long? = null,
    val counts: Counts = Counts(),
    val sources: SourceSummary = SourceSummary(),
    val filterVersion: String? = null,
    val llm: LlmInfo = LlmInfo(),
    val stale: Boolean = false,
)

@Serializable
data class Counts(
    val raw: Int = 0,
    val afterFilter: Int = 0,
    val events: Int = 0,
    val droppedSoft: Int = 0,
)

@Serializable
data class SourceSummary(
    val ok: Int = 0,
    val degraded: Int = 0,
    val failed: Int = 0,
    val skipped: Int = 0,
)

@Serializable
data class LlmInfo(
    val enabled: Boolean = false,
    val classified: Int = 0,
)

@Serializable
data class Feed(
    val schema: Int = 1,
    val version: String = "",
    val generatedAt: String = "",
    val events: List<RadarEvent> = emptyList(),
)

@Serializable
data class RadarEvent(
    val id: String,
    val title: String = "",
    val summary: String = "",
    val category: String = "society",
    val sources: List<SourceItem> = emptyList(),
    val sourceCount: Int = 0,
    val seriousSourceCount: Int = 0,
    val heat: Double = 0.0,
    val heatTrend: String = "flat",
    val firstSeenAt: String? = null,
    val updatedAt: String? = null,
    val tags: List<String> = emptyList(),
)

@Serializable
data class SourceItem(
    val sourceId: String = "",
    val sourceName: String = "",
    val title: String = "",
    val url: String = "",
    val heat: Double? = null,
    val rank: Int? = null,
    val serious: Boolean = false,
)

/** meta + feed 的原子快照。两个 version 必须一致，否则视为脏数据。 */
data class Snapshot(
    val meta: Meta,
    val feed: Feed,
    val fetchedAt: Long,
    val fromCache: Boolean,
)