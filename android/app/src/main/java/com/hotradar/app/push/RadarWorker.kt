package com.hotradar.app.push

import android.content.Context
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.hotradar.app.data.RadarRepository
import com.hotradar.app.data.Settings
import java.time.LocalTime

/**
 * 定时轮询静态产物，发现「新版本 + 新事件」才提醒。
 *
 * 几条刻意的克制，避免变成骚扰源：
 * - 免打扰时段 23:00–08:00 完全不打扰
 * - 每次最多 2 条，每天最多 6 条
 * - 只推热度达线的；有订阅词时，命中订阅词的低热度事件也放行
 * - 同一事件只推一次（notifiedIds 去重），版本没变直接退出
 */
class RadarWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val ctx = applicationContext

        if (!Settings.pushEnabled(ctx)) return Result.success()
        if (!NotificationManagerCompat.from(ctx).areNotificationsEnabled()) {
            // 没授权就别白跑网络，也别记账；等用户开启后下一轮自然恢复
            return Result.success()
        }
        if (inQuietHours()) return Result.success()
        if (Settings.dailyCount(ctx) >= DAILY_CAP) return Result.success()

        val refreshed = RadarRepository(ctx).refresh()
        val snapshot = refreshed.getOrNull()
        if (snapshot == null) {
            Log.w(TAG, "refresh failed: ${refreshed.exceptionOrNull()?.message}")
            return Result.retry()
        }
        val version = snapshot.meta.version
        Log.i(TAG, "version=$version events=${snapshot.feed.events.size}")
        if (version == Settings.lastVersion(ctx)) return Result.success()

        val known = Settings.notifiedIds(ctx)
        val blocked = Settings.blockedWords(ctx)
        val keywords = Settings.keywords(ctx)

        val candidates = snapshot.feed.events
            .filter { event ->
                event.id !in known &&
                    event.heat >= MIN_HEAT &&
                    blocked.none { word -> event.title.contains(word, ignoreCase = true) } &&
                    (
                        keywords.isEmpty() ||
                            keywords.any { word -> event.title.contains(word, ignoreCase = true) } ||
                            event.heat >= HIGH_HEAT
                        )
            }
            .sortedByDescending { it.heat }

        val budget = (DAILY_CAP - Settings.dailyCount(ctx)).coerceAtLeast(0)
        val picked = candidates.take(minOf(MAX_PER_RUN, budget))

        if (picked.isEmpty()) {
            Settings.setLastVersion(ctx, version)
            return Result.success()
        }

        // 只有真的弹出去了才记账；失败就不写 version，下一轮继续尝试
        if (!Notifier.show(ctx, picked)) {
            Log.w(TAG, "notify blocked/failed, keep unsent for next poll")
            return Result.success()
        }
        Settings.setLastVersion(ctx, version)
        Settings.markNotified(ctx, picked.map { it.id })
        Settings.bumpDailyCount(ctx, picked.size)
        return Result.success()
    }

    private fun inQuietHours(): Boolean {
        val hour = LocalTime.now().hour
        return hour >= QUIET_START || hour < QUIET_END
    }

    companion object {
        const val WORK_NAME = "radar-poll"
        private const val TAG = "RadarWorker"

        private const val MIN_HEAT = 58.0
        private const val HIGH_HEAT = 82.0
        private const val MAX_PER_RUN = 2
        private const val DAILY_CAP = 6
        private const val QUIET_START = 23
        private const val QUIET_END = 8
    }
}