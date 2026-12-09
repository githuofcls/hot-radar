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
}