package com.hotradar.app.data

import android.content.Context
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

/**
 * 只做三件事：拉静态产物、校验版本一致性、本地缓存兜底。
 *
 * 设计要点：
 * - meta 与 feed 必须同 version，否则当作脏数据丢弃（非同一次生成的数据不能混用）
 * - 先拉 meta（几百字节），版本没变就不重复下载 feed
 * - 网络失败返回 Result.failure，UI 继续展示缓存，不让用户看到白屏
 */
class RadarRepository(private val context: Context) {

    private companion object {
        const val TAG = "RadarRepo"
    }

    private val json = Json {
        ignoreUnknownKeys = true
        isLenient = true
    }

    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .callTimeout(20, TimeUnit.SECONDS)
        .build()

    private val cacheDir = File(context.filesDir, "radar").apply { mkdirs() }

    fun cached(): Snapshot? {
        val metaText = read("meta.json") ?: return null
        val feedText = read("feed.json") ?: return null
        val meta = runCatching { json.decodeFromString(Meta.serializer(), metaText) }.getOrNull() ?: return null
        val feed = runCatching { json.decodeFromString(Feed.serializer(), feedText) }.getOrNull() ?: return null
        if (meta.version != feed.version) return null
        val fileTime = File(cacheDir, "meta.json").lastModified().takeIf { it > 0 } ?: System.currentTimeMillis()
        return Snapshot(meta, feed, fileTime, true)
    }

    suspend fun refresh(): Result<Snapshot> = withContext(Dispatchers.IO) {
        val bases = Settings.baseUrls(context)
        var lastError = "还没有配置数据源"

        for (base in bases) {
            try {
                val metaText = getText("$base/meta.json")
                if (metaText == null) {
                    lastError = "拉不到 $base/meta.json"
                    continue
                }
                val meta = json.decodeFromString(Meta.serializer(), metaText)

                val oldFeed = cached()?.feed
                val feed: Feed? = if (oldFeed != null && oldFeed.version == meta.version) {
                    oldFeed
                } else {
                    getText("$base/feed.json")?.let { json.decodeFromString(Feed.serializer(), it) }
                }
                if (feed == null) {
                    lastError = "拉不到 $base/feed.json"
                    continue
                }
                if (feed.version != meta.version) {
                    lastError = "meta 与 feed 的 version 不一致（$base）"
                    continue
                }

                write("meta.json", metaText)
                write("feed.json", json.encodeToString(Feed.serializer(), feed))
                return@withContext Result.success(
                    Snapshot(meta, feed, System.currentTimeMillis(), false)
                )
            } catch (e: Exception) {
                lastError = e.message ?: e.javaClass.simpleName
            }
        }
        Result.failure(IOException(lastError))
    }

    private fun getText(url: String): String? {
        return try {
            val request = Request.Builder()
                .url(url)
                .header("Accept", "application/json")
                .build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) {
                    Log.w(TAG, "HTTP ${response.code} $url")
                    return null
                }
                response.body?.string()
            }
        } catch (e: Exception) {
            Log.w(TAG, "IO ${e.javaClass.simpleName} $url: ${e.message}")
            null
        }
    }

    private fun read(name: String): String? = try {
        val file = File(cacheDir, name)
        if (file.exists()) file.readText(Charsets.UTF_8) else null
    } catch (e: Exception) {
        null
    }

    private fun write(name: String, content: String) {
        try {
            val target = File(cacheDir, name)
            val tmp = File(cacheDir, "$name.tmp")
            tmp.writeText(content, Charsets.UTF_8)
            // 先写临时文件再原子替换：避免"删了旧的、还没换上新"时崩溃导致缓存丢失
            try {
                java.nio.file.Files.move(
                    tmp.toPath(),
                    target.toPath(),
                    java.nio.file.StandardCopyOption.REPLACE_EXISTING,
                )
            } catch (e: Exception) {
                target.delete()
                tmp.renameTo(target)
            }
        } catch (e: Exception) {
            // 缓存写失败不影响本次展示，下一次刷新会覆盖
        }
    }
}