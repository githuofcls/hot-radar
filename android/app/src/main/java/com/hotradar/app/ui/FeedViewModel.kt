package com.hotradar.app.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.hotradar.app.data.FavoritesStore
import com.hotradar.app.data.RadarEvent
import com.hotradar.app.data.RadarRepository
import com.hotradar.app.data.SavedEvent
import com.hotradar.app.data.Settings
import com.hotradar.app.data.Snapshot
import com.hotradar.app.push.PushScheduler
import kotlinx.coroutines.launch

data class UiState(
    val snapshot: Snapshot? = null,
    val loading: Boolean = false,
    val error: String? = null,
    val category: String? = null,
    val readIds: Set<String> = emptySet(),
    val blockedWords: List<String> = emptyList(),
    val baseUrlsText: String = "",
    val blockedText: String = "",
    val keywordsText: String = "",
    val pushEnabled: Boolean = false,
    val favorites: List<SavedEvent> = emptyList(),
)

class FeedViewModel(app: Application) : AndroidViewModel(app) {

    private val repo = RadarRepository(app)

    var ui by mutableStateOf(
        UiState(
            snapshot = repo.cached(),
            readIds = Settings.readIds(app),
            blockedWords = Settings.blockedWords(app),
            baseUrlsText = Settings.baseUrlsText(app),
            blockedText = Settings.blockedWordsText(app),
            keywordsText = Settings.keywordsText(app),
            pushEnabled = Settings.pushEnabled(app),
            favorites = FavoritesStore.load(app),
        )
    )
        private set

    init {
        refresh()
    }

    fun refresh() {
        if (ui.loading) return
        ui = ui.copy(loading = true, error = null)
        viewModelScope.launch {
            repo.refresh()
                .onSuccess { snapshot ->
                    ui = ui.copy(snapshot = snapshot, loading = false, error = null)
                }
                .onFailure { error ->
                    ui = ui.copy(loading = false, error = error.message ?: "刷新失败")
                }
        }
    }

    fun setCategory(category: String?) {
        ui = ui.copy(category = category)
    }

    fun markRead(id: String) {
        Settings.markRead(getApplication(), id)
        ui = ui.copy(readIds = Settings.readIds(getApplication()))
    }

    fun saveSettings(baseUrls: String, blocked: String, keywords: String, pushEnabled: Boolean) {
        val app = getApplication<Application>()
        Settings.setBaseUrls(app, baseUrls)
        Settings.setBlockedWords(app, blocked)
        Settings.setKeywords(app, keywords)
        Settings.setPushEnabled(app, pushEnabled)

        PushScheduler.apply(app, pushEnabled)
        if (pushEnabled) {
            PushScheduler.checkNow(app)  // 立刻查一次，不用等 30 分钟
        }

        ui = ui.copy(
            baseUrlsText = baseUrls,
            blockedText = blocked,
            keywordsText = keywords,
            pushEnabled = pushEnabled,
            blockedWords = Settings.blockedWords(app),
        )
        refresh()
    }

    // ---------------------------------------------------------------- 收藏

    fun isFavorite(id: String): Boolean = ui.favorites.any { it.id == id }

    fun toggleFavorite(event: RadarEvent) {
        val app = getApplication<Application>()
        val next = if (isFavorite(event.id)) {
            ui.favorites.filterNot { it.id == event.id }
        } else {
            listOf(SavedEvent(event.id, System.currentTimeMillis(), event)) + ui.favorites
        }
        FavoritesStore.save(app, next)
        ui = ui.copy(favorites = next)
    }

    fun favoriteEvents(): List<RadarEvent> {
        val blocked = ui.blockedWords
        return ui.favorites
            .map { it.event }
            .filter { event -> blocked.none { word -> event.title.contains(word, ignoreCase = true) } }
    }

    // ---------------------------------------------------------------- 搜索

    /**
     * 本地搜索：范围是「当前 feed + 收藏」，不请求网络。
     * 这样断网也能搜，且不会因为搜索动作把流量打满。
     */
    fun searchEvents(query: String): List<RadarEvent> {
        val keyword = query.trim()
        if (keyword.isEmpty()) return emptyList()

        val pool = (ui.snapshot?.feed?.events.orEmpty() + ui.favorites.map { it.event })
            .distinctBy { it.id }
        val blocked = ui.blockedWords

        return pool.filter { event ->
            if (blocked.any { word -> event.title.contains(word, ignoreCase = true) }) return@filter false
            event.title.contains(keyword, ignoreCase = true) ||
                event.summary.contains(keyword, ignoreCase = true) ||
                event.sources.any { source ->
                    source.sourceName.contains(keyword, ignoreCase = true) ||
                        source.title.contains(keyword, ignoreCase = true)
                }
        }.sortedByDescending { it.heat }
    }

    /** 分类 + 屏蔽词都在本地生效，改完立即看到结果，不用重新抓取。 */
    fun visibleEvents(): List<RadarEvent> {
        val events = ui.snapshot?.feed?.events ?: return emptyList()
        // 选中的分类在新数据里不存在时，视为「全部」，避免停在空白页
        val category = ui.category?.takeIf { key -> events.any { it.category == key } }
        val blocked = ui.blockedWords
        return events.filter { event ->
            if (category != null && event.category != category) return@filter false
            blocked.none { word -> event.title.contains(word, ignoreCase = true) }
        }
    }
}