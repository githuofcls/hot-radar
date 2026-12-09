@file:OptIn(ExperimentalMaterial3Api::class)

package com.hotradar.app.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hotradar.app.data.Meta
import com.hotradar.app.data.RadarEvent
import java.time.Duration
import java.time.Instant

// 只保留展示顺序和中文名；哪些分类真的存在，由当前数据决定。
private val CATEGORY_LABELS: Map<String, String> = linkedMapOf(
    "society" to "社会",
    "politics" to "时政",
    "finance" to "财经",
    "tech" to "科技",
    "world" to "国际",
    "industry" to "产业",
    "health" to "健康",
    "sports" to "体育",
)

private const val SCREEN_FEED = "feed"
private const val SCREEN_FAVORITES = "favorites"
private const val SCREEN_SEARCH = "search"

@Composable
fun RadarApp(
    vm: FeedViewModel,
    onRequestNotificationPermission: () -> Unit = {},
) {
    var showSettings by rememberSaveable { mutableStateOf(false) }
    var screen by rememberSaveable { mutableStateOf(SCREEN_FEED) }
    var selectedId by rememberSaveable { mutableStateOf<String?>(null) }
    var query by rememberSaveable { mutableStateOf("") }

    val ui = vm.ui
    val context = LocalContext.current

    if (showSettings) {
        SettingsScreen(
            initialBaseUrls = ui.baseUrlsText,
            initialBlocked = ui.blockedText,
            initialKeywords = ui.keywordsText,
            initialPush = ui.pushEnabled,
            onBack = { showSettings = false },
            onRequestNotificationPermission = onRequestNotificationPermission,
            onSave = { baseUrls, blocked, keywords, push ->
                vm.saveSettings(baseUrls, blocked, keywords, push)
                showSettings = false
            },
        )
        return
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = when (screen) {
                            SCREEN_FAVORITES -> "收藏"
                            SCREEN_SEARCH -> "搜索"
                            else -> "热点雷达"
                        },
                        fontWeight = FontWeight.SemiBold,
                    )
                },
                navigationIcon = {
                    if (screen != SCREEN_FEED) {
                        TextButton(onClick = { screen = SCREEN_FEED }) { Text("返回") }
                    }
                },
actions = {
                    if (screen == SCREEN_FEED) {
                        if (ui.loading) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp).padding(end = 4.dp),
                                strokeWidth = 2.dp,
                            )
                        }
                        IconButton(onClick = vm::refresh, enabled = !ui.loading) {
                            Icon(Icons.Filled.Refresh, contentDescription = "刷新")
                        }
                        TextButton(onClick = { screen = SCREEN_FAVORITES }) { Text("收藏") }
                        TextButton(onClick = { screen = SCREEN_SEARCH }) { Text("搜索") }
                        TextButton(onClick = { showSettings = true }) { Text("设置") }
                    } else if (screen == SCREEN_FAVORITES) {
                        TextButton(onClick = { exportFavorites(context, vm.favoriteEvents()) }) {
                            Text("导出")
                        }
                    }
                },
            )
        },
    ) { padding ->
        Column(modifier = Modifier.padding(padding).fillMaxSize()) {
            when (screen) {
                SCREEN_FAVORITES -> FavoritesScreen(ui, vm) { event ->
                    vm.markRead(event.id)
                    selectedId = event.id
                }

                SCREEN_SEARCH -> SearchScreen(
                    query = query,
                    onQueryChange = { query = it },
                    results = vm.searchEvents(query),
                    readIds = ui.readIds,
                ) { event ->
                    vm.markRead(event.id)
                    selectedId = event.id
                }

                else -> FeedScreen(ui, vm) { event ->
                    vm.markRead(event.id)
                    selectedId = event.id
                }
            }
        }
    }

    val selected = (ui.snapshot?.feed?.events?.firstOrNull { it.id == selectedId })
        ?: ui.favorites.firstOrNull { it.id == selectedId }?.event
    if (selected != null) {
        EventSheet(
            event = selected,
            isFavorite = vm.isFavorite(selected.id),
            onToggleFavorite = { vm.toggleFavorite(selected) },
            onDismiss = { selectedId = null },
        )
    }
}

// ---------------------------------------------------------------- 列表页

@Composable
private fun FeedScreen(ui: UiState, vm: FeedViewModel, onOpen: (RadarEvent) -> Unit) {
    FreshnessStrip(ui)
    val availableCategories =
        categoriesInOrder(ui.snapshot?.feed?.events?.map { it.category }.orEmpty())
    CategoryBar(
        selected = ui.category,
        categories = availableCategories,
        onSelect = vm::setCategory,
    )

    Box(modifier = Modifier.fillMaxSize()) {
        val snapshot = ui.snapshot
        when {
            snapshot == null && ui.loading -> CenterHint("正在加载…")
            snapshot == null -> SetupHint(
                error = ui.error,
                onRetry = vm::refresh,
            )

            else -> {
                val events = vm.visibleEvents()
                if (events.isEmpty()) {
                    CenterHint("这个分类下暂时没有内容")
                } else {
                    EventList(events = events, readIds = ui.readIds, onOpen = onOpen)
                }
            }
        }
    }
}

@Composable
private fun FavoritesScreen(ui: UiState, vm: FeedViewModel, onOpen: (RadarEvent) -> Unit) {
    val events = vm.favoriteEvents()
    if (events.isEmpty()) {
        CenterHint("还没有收藏。打开任意事件，点「收藏」即可。")
        return
    }
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        items(events, key = { it.id }) { event ->
            EventCard(
                event = event,
                read = ui.readIds.contains(event.id),
                onClick = { onOpen(event) },
                trailing = {
                    TextButton(onClick = { vm.toggleFavorite(event) }) { Text("移除") }
                },
            )
        }
    }
}

@Composable
private fun SearchScreen(
    query: String,
    onQueryChange: (String) -> Unit,
    results: List<RadarEvent>,
    readIds: Set<String>,
    onOpen: (RadarEvent) -> Unit,
) {
    OutlinedTextField(
        value = query,
        onValueChange = onQueryChange,
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
        singleLine = true,
        placeholder = { Text("搜索标题 / 摘要 / 来源") },
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        keyboardActions = KeyboardActions(onSearch = {}),
    )
    when {
        query.isBlank() -> CenterHint("输入关键词开始搜索（只搜当前列表与收藏，断网也能用）")
        results.isEmpty() -> CenterHint("没有匹配的内容")
        else -> LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(results, key = { it.id }) { event ->
                EventCard(
                    event = event,
                    read = readIds.contains(event.id),
                    onClick = { onOpen(event) },
                )
            }
        }
    }
}

// ---------------------------------------------------------------- 组件

@Composable
private fun FreshnessStrip(ui: UiState) {
    val meta = ui.snapshot?.meta ?: return
    val minutes = ageMinutes(meta.generatedAt)
    val warn = meta.stale || minutes >= 120

    val background = if (warn) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.surfaceVariant
    val foreground = if (warn) MaterialTheme.colorScheme.onErrorContainer else MaterialTheme.colorScheme.onSurfaceVariant

    Surface(color = background, modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            // 只保留一个 weight：之前有两个 weight 抢空间，文案被截成「14 小时…」
            Text(
                text = if (warn) "数据可能已过期 · ${freshnessText(meta)}" else freshnessText(meta),
                style = MaterialTheme.typography.labelMedium,
                color = foreground,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            if (meta.sources.failed > 0) {
                Text(
                    text = "${meta.sources.failed} 个源异常",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.error,
                    modifier = Modifier.padding(start = 8.dp),
                )
            }
            if (ui.error != null && !ui.loading) {
                Text(
                    text = "刷新失败",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.error,
                    modifier = Modifier.padding(start = 8.dp),
                )
            }
        }
    }
}

@Composable
private fun CategoryBar(
    selected: String?,
    categories: List<String>,
    onSelect: (String?) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState())
            .padding(horizontal = 12.dp, vertical = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        FilterChip(
            selected = selected == null,
            onClick = { onSelect(null) },
            label = { Text("全部") },
        )
        categories.forEach { key ->
            FilterChip(
                selected = selected == key,
                onClick = { onSelect(key) },
                label = { Text(CATEGORY_LABELS[key] ?: key) },
            )
        }
    }
}

@Composable
private fun EventList(
    events: List<RadarEvent>,
    readIds: Set<String>,
    onOpen: (RadarEvent) -> Unit,
) {
    val listState = rememberLazyListState()
    // 刷新拿到新数据后回到顶部：否则会保留旧滚动偏移，第一张卡被裁成半截
    LaunchedEffect(events.firstOrNull()?.id) {
        listState.scrollToItem(0)
    }
    LazyColumn(
        state = listState,
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        items(events, key = { it.id }) { event ->
            EventCard(
                event = event,
                read = readIds.contains(event.id),
                onClick = { onOpen(event) },
            )
        }
    }
}

@Composable
private fun EventCard(
    event: RadarEvent,
    read: Boolean,
    onClick: () -> Unit,
    trailing: (@Composable () -> Unit)? = null,
) {
    ElevatedCard(modifier = Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                HeatBadge(event.heat, event.heatTrend)
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = categoryLabel(event.category),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.primary,
                )
                Spacer(modifier = Modifier.weight(1f))
                if (trailing != null) {
                    trailing()
                } else {
                    // 单源事件显示来源名；多源显示数量。热度会并排同分，需要来源做上下文。
                    val leadSource = event.sources.firstOrNull()?.sourceName.orEmpty()
                    val sourceText = if (event.sourceCount >= 2) {
                        "${event.sourceCount} 个来源"
                    } else {
                        leadSource
                    }
                    if (sourceText.isNotBlank()) {
                        Text(
                            text = sourceText,
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(start = 8.dp),
                        )
                    }
                }
            }
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = event.title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = if (read) FontWeight.Normal else FontWeight.SemiBold,
                color = if (read) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis,
            )
            if (event.summary.isNotBlank()) {
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = event.summary,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun HeatBadge(heat: Double, trend: String) {
    val suffix = when (trend) {
        "up" -> " ↑"
        "down" -> " ↓"
        "new" -> " 新"
        else -> ""
    }
    Surface(
        color = MaterialTheme.colorScheme.primaryContainer,
        shape = MaterialTheme.shapes.small,
    ) {
        Text(
            text = heat.toInt().toString() + suffix,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onPrimaryContainer,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
        )
    }
}

@Composable
private fun EventSheet(
    event: RadarEvent,
    isFavorite: Boolean,
    onToggleFavorite: () -> Unit,
    onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 28.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                HeatBadge(event.heat, event.heatTrend)
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = categoryLabel(event.category),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
                Spacer(modifier = Modifier.weight(1f))
                TextButton(onClick = onToggleFavorite) {
                    Text(if (isFavorite) "已收藏" else "收藏")
                }
                TextButton(onClick = onDismiss) { Text("关闭") }
            }
            Spacer(modifier = Modifier.height(4.dp))
            Text(text = event.title, style = MaterialTheme.typography.headlineSmall)
            if (event.summary.isNotBlank()) {
                Spacer(modifier = Modifier.height(10.dp))
                Text(
                    text = event.summary,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            Spacer(modifier = Modifier.height(18.dp))
            Text(text = "来源（${event.sources.size}）", style = MaterialTheme.typography.titleSmall)
            Spacer(modifier = Modifier.height(8.dp))
            event.sources.forEachIndexed { index, source ->
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable {
                            if (source.url.isNotBlank()) {
                                runCatching {
                                    context.startActivity(
                                        Intent(Intent.ACTION_VIEW, Uri.parse(source.url)),
                                    )
                                }
                            }
                        },
                    color = MaterialTheme.colorScheme.surfaceVariant,
                    shape = MaterialTheme.shapes.small,
                ) {
                    Column(modifier = Modifier.padding(12.dp)) {
                        Text(
                            text = source.sourceName.ifBlank { source.sourceId },
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
                        )
                        Spacer(modifier = Modifier.height(2.dp))
                        Text(
                            text = source.title,
                            style = MaterialTheme.typography.bodyMedium,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
                if (index != event.sources.lastIndex) {
                    Spacer(modifier = Modifier.height(8.dp))
                }
            }
        }
    }
}

// ---------------------------------------------------------------- 导出

/**
 * 收藏导出成 Markdown，复制到剪贴板。
 * 为什么不是"分享文件"：个人场景里最常用的动作是粘到笔记/微信/文档，
 * 剪贴板一步到位，不用再挑应用；需要文件时再说。
 */
private fun exportFavorites(context: Context, events: List<RadarEvent>) {
    if (events.isEmpty()) {
        Toast.makeText(context, "收藏夹是空的", Toast.LENGTH_SHORT).show()
        return
    }
    val markdown = buildString {
        appendLine("# 热点雷达 · 收藏（${events.size} 条）")
        appendLine()
        events.forEachIndexed { index, event ->
            appendLine("## ${index + 1}. ${event.title}")
            appendLine(
                "- 分类：${categoryLabel(event.category)} · 热度 ${event.heat.toInt()} · " +
                    "${event.sourceCount} 个来源",
            )
            event.firstSeenAt?.let {
                appendLine("- 首见：${it.replace('T', ' ').removeSuffix("Z")}")
            }
            if (event.summary.isNotBlank()) {
                appendLine("- 摘要：${event.summary}")
            }
            event.sources.forEach { source ->
                val link = if (source.url.isNotBlank()) " ${source.url}" else ""
                appendLine("- 来源：${source.sourceName}$link")
            }
            appendLine()
        }
    }
    val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
    clipboard.setPrimaryClip(ClipData.newPlainText("热点雷达收藏", markdown))
    Toast.makeText(context, "已复制 ${events.size} 条收藏到剪贴板", Toast.LENGTH_SHORT).show()
}

// ---------------------------------------------------------------- 设置

@Composable
private fun SettingsScreen(
    initialBaseUrls: String,
    initialBlocked: String,
    initialKeywords: String,
    initialPush: Boolean,
    onBack: () -> Unit,
    onRequestNotificationPermission: () -> Unit,
    onSave: (String, String, String, Boolean) -> Unit,
) {
    var baseUrls by rememberSaveable { mutableStateOf(initialBaseUrls) }
    var blocked by rememberSaveable { mutableStateOf(initialBlocked) }
    var keywords by rememberSaveable { mutableStateOf(initialKeywords) }
    var pushEnabled by rememberSaveable { mutableStateOf(initialPush) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("设置") },
                navigationIcon = { TextButton(onClick = onBack) { Text("返回") } },
                actions = {
                    TextButton(onClick = { onSave(baseUrls, blocked, keywords, pushEnabled) }) {
                        Text("保存")
                    }
                },
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(20.dp),
        ) {
            Text("数据源地址", style = MaterialTheme.typography.titleSmall)
            Spacer(modifier = Modifier.height(6.dp))
            OutlinedTextField(
                value = baseUrls,
                onValueChange = { baseUrls = it },
                modifier = Modifier.fillMaxWidth(),
                minLines = 2,
                placeholder = { Text("https://xxx.github.io/hot-radar") },
                supportingText = { Text("可填多个，一行一个，按顺序自动 fallback") },
            )

            Spacer(modifier = Modifier.height(22.dp))
            Text("屏蔽词", style = MaterialTheme.typography.titleSmall)
            Spacer(modifier = Modifier.height(6.dp))
            OutlinedTextField(
                value = blocked,
                onValueChange = { blocked = it },
                modifier = Modifier.fillMaxWidth(),
                minLines = 4,
                placeholder = { Text("每行一个词，标题包含即隐藏") },
                supportingText = { Text("只在本机生效，不会上传") },
            )

            Spacer(modifier = Modifier.height(22.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("热点提醒", style = MaterialTheme.typography.titleSmall)
                    Text(
                        text = "每 30 分钟查一次 · 23:00–08:00 免打扰 · 每天最多 6 条",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Switch(
                    checked = pushEnabled,
                    onCheckedChange = {
                        pushEnabled = it
                        if (it) onRequestNotificationPermission()
                    },
                )
            }
            Spacer(modifier = Modifier.height(10.dp))
            OutlinedTextField(
                value = keywords,
                onValueChange = { keywords = it },
                modifier = Modifier.fillMaxWidth(),
                minLines = 2,
                placeholder = { Text("每行一个词，例如：芯片、降息") },
                supportingText = { Text("命中即提醒；留空则只推热度高的") },
            )

            Spacer(modifier = Modifier.height(22.dp))
            Text(
                text = "说明\n· 数据源只需指向采集端发布的静态目录（含 meta.json / feed.json）\n· 本地联调可用 http://127.0.0.1:8080，配合 adb reverse",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

// ---------------------------------------------------------------- 提示

@Composable
private fun CenterHint(text: String) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 28.dp),
        )
    }
}

@Composable
private fun SetupHint(error: String?, onRetry: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize().padding(28.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("还没有可用的数据", style = MaterialTheme.typography.titleMedium)
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = error ?: "请先在设置里填写数据源地址",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(modifier = Modifier.height(18.dp))
        TextButton(onClick = onRetry) { Text("重试") }
    }
}

private fun categoryLabel(key: String): String = CATEGORY_LABELS[key] ?: key

/** 按展示顺序排列当前数据里真实存在的分类，避免出现空分类页。 */
private fun categoriesInOrder(present: List<String>): List<String> {
    val distinct = present.distinct()
    val known = CATEGORY_LABELS.keys.filter { distinct.contains(it) }
    val unknown = distinct.filter { !CATEGORY_LABELS.containsKey(it) }.sorted()
    return known + unknown
}

private fun ageMinutes(iso: String): Long = try {
    Duration.between(Instant.parse(iso), Instant.now()).toMinutes().coerceAtLeast(0)
} catch (e: Exception) {
    0
}

private fun freshnessText(meta: Meta): String {
    val minutes = ageMinutes(meta.generatedAt)
    val base = when {
        minutes < 1 -> "刚刚更新"
        minutes < 60 -> "$minutes 分钟前更新"
        else -> "${minutes / 60} 小时前更新"
    }
    return "$base · 共 ${meta.counts.events} 条"
}