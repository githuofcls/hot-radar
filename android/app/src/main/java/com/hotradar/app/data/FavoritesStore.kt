package com.hotradar.app.data

import android.content.Context
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.io.File

/**
 * 收藏条目的本地快照。
 *
 * 为什么存整份 event 而不只存 id：
 * feed 只保留最近 60 条，事件两三天后就滚出列表了。只存 id 的话，
 * 收藏夹过几天会变成一堆点不开的空壳。存快照的代价是文件大一点，
 * 但对个人使用（几百条）完全无所谓。
 */
@Serializable
data class SavedEvent(
    val id: String,
    val savedAt: Long,
    val event: RadarEvent,
)

object FavoritesStore {

    private const val FILE_NAME = "favorites.json"
    private const val MAX_ITEMS = 300

    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }

    private fun file(context: Context) = File(context.filesDir, FILE_NAME)

    fun load(context: Context): List<SavedEvent> = try {
        val text = file(context).takeIf { it.exists() }?.readText(Charsets.UTF_8)
        if (text.isNullOrBlank()) {
            emptyList()
        } else {
            json.decodeFromString(ListSerializer(SavedEvent.serializer()), text)
        }
    } catch (e: Exception) {
        emptyList()
    }.sortedByDescending { it.savedAt }

    fun save(context: Context, items: List<SavedEvent>) {
        try {
            val trimmed = items.sortedByDescending { it.savedAt }.take(MAX_ITEMS)
            file(context).writeText(
                json.encodeToString(ListSerializer(SavedEvent.serializer()), trimmed),
                Charsets.UTF_8,
            )
        } catch (e: Exception) {
            // 写失败不影响本次会话，下次再存
        }
    }
}