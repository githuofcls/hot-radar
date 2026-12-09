package com.hotradar.app.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.hotradar.app.data.RadarEvent
import com.hotradar.app.data.RadarRepository
import com.hotradar.app.data.Settings
import com.hotradar.app.data.Snapshot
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

    fun saveSettings(baseUrls: String, blocked: String) {
        Settings.setBaseUrls(getApplication(), baseUrls)
        Settings.setBlockedWords(getApplication(), blocked)
        ui = ui.copy(
            baseUrlsText = baseUrls,
            blockedText = blocked,
            blockedWords = Settings.blockedWords(getApplication()),
        )
        refresh()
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