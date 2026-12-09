package com.hotradar.app.data

import android.content.Context
import com.hotradar.app.BuildConfig

/**
 * 本地设置。刻意用 SharedPreferences 而不是 DataStore：
 * 这里只有几个字符串/集合，少一层依赖就少一类构建问题。
 */
object Settings {

    private fun prefs(context: Context) =
        context.getSharedPreferences("radar", Context.MODE_PRIVATE)

    /** 多个地址按行/逗号分隔，按顺序 fallback。 */
    fun baseUrls(context: Context): List<String> {
        val raw = prefs(context).getString("base_urls", null)
            ?: BuildConfig.DEFAULT_BASE
        return raw
            .split('\n', ',', ';', ' ')
            .map { it.trim().trimEnd('/') }
            .filter { it.isNotEmpty() }
            .map { if (it.startsWith("http")) it else "https://$it" }
            .distinct()
    }

    fun setBaseUrls(context: Context, raw: String) {
        prefs(context).edit().putString("base_urls", raw).apply()
    }

    fun baseUrlsText(context: Context): String =
        prefs(context).getString("base_urls", null) ?: BuildConfig.DEFAULT_BASE

    fun blockedWords(context: Context): List<String> {
        val raw = prefs(context).getString("blocked_words", "") ?: ""
        return raw.split('\n', ',', '，', ' ')
            .map { it.trim() }
            .filter { it.isNotEmpty() }
    }

    fun blockedWordsText(context: Context): String =
        prefs(context).getString("blocked_words", "") ?: ""

    fun setBlockedWords(context: Context, raw: String) {
        prefs(context).edit().putString("blocked_words", raw).apply()
    }

    fun readIds(context: Context): Set<String> {
        val set = prefs(context).getStringSet("read_ids", emptySet()) ?: emptySet()
        return set.toSet()
    }

    fun markRead(context: Context, id: String) {
        val next = readIds(context).toMutableSet()
        if (next.add(id)) {
            prefs(context).edit().putStringSet("read_ids", next).apply()
        }
    }

    fun clearRead(context: Context) {
        prefs(context).edit().remove("read_ids").apply()
    }

    // ---------------------------------------------------------------- 推送

    fun pushEnabled(context: Context): Boolean =
        prefs(context).getBoolean("push_enabled", false)

    fun setPushEnabled(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean("push_enabled", enabled).apply()
    }

    fun keywordsText(context: Context): String =
        prefs(context).getString("push_keywords", "") ?: ""

    fun keywords(context: Context): List<String> =
        keywordsText(context)
            .split('\n', ',', '，', ' ')
            .map { it.trim() }
            .filter { it.isNotEmpty() }

    fun setKeywords(context: Context, raw: String) {
        prefs(context).edit().putString("push_keywords", raw).apply()
    }

    /** 上一次处理过的数据版本，用来判断「这批是不是新内容」。 */
    fun lastVersion(context: Context): String? =
        prefs(context).getString("push_last_version", null)

    fun setLastVersion(context: Context, version: String) {
        prefs(context).edit().putString("push_last_version", version).apply()
    }

    fun notifiedIds(context: Context): Set<String> = notifiedList(context).toSet()

    /**
     * 用「有序 CSV」而不是 StringSet：Set 无序，截断时 last(400) 是随机的，
     * 可能把刚推过的 id 丢掉，导致重复提醒。CSV 保留插入顺序，截断即丢最老。
     */
    private fun notifiedList(context: Context): MutableList<String> {
        val prefs = prefs(context)
        val csv = prefs.getString("push_notified_csv", null)
        if (csv != null) {
            return csv.split(',').map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()
        }
        // 兼容旧版本的 StringSet 存储，下次写入时自动迁移成 CSV
        val legacy = prefs.getStringSet("push_notified_ids", emptySet()) ?: emptySet()
        return legacy.toMutableList()
    }

    fun markNotified(context: Context, ids: Collection<String>) {
        if (ids.isEmpty()) return
        val list = notifiedList(context)
        val existing = list.toMutableSet()
        for (id in ids) {
            if (existing.add(id)) list.add(id)
        }
        val trimmed = if (list.size > 400) list.takeLast(400) else list
        prefs(context).edit()
            .putString("push_notified_csv", trimmed.joinToString(","))
            .remove("push_notified_ids")
            .apply()
    }

    private fun today(): String = java.time.LocalDate.now().toString()

    fun dailyCount(context: Context): Int {
        val day = prefs(context).getString("push_day", "") ?: ""
        return if (day == today()) prefs(context).getInt("push_count", 0) else 0
    }

    fun bumpDailyCount(context: Context, added: Int) {
        val day = today()
        val current = dailyCount(context)
        prefs(context).edit()
            .putString("push_day", day)
            .putInt("push_count", current + added)
            .apply()
    }
}