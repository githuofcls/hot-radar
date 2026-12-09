package com.hotradar.app.push

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.hotradar.app.MainActivity
import com.hotradar.app.R
import com.hotradar.app.data.RadarEvent

/**
 * 通知只做一件事：把「值得看的新事件」汇总成一条，点开回到列表。
 * 不做分渠道轰炸、不做红点常驻——这是个人工具，不是运营产品。
 */
object Notifier {

    const val CHANNEL_ID = "radar_events"
    private const val NOTIFICATION_ID = 1001

    fun ensureChannel(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(NotificationManager::class.java) ?: return
        if (manager.getNotificationChannel(CHANNEL_ID) != null) return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "热点提醒",
            NotificationManager.IMPORTANCE_DEFAULT,
        ).apply {
            description = "有新的重要热点事件时提醒"
            enableVibration(true)
        }
        manager.createNotificationChannel(channel)
    }

    /**
     * 返回「是否真的发出去了」。
     * 调用方必须据此决定要不要记账——否则通知被系统拦掉（未授权/渠道关闭）时，
     * 事件会被永久标记为"已推送"，用户永远收不到，而且当天额度还被吃掉。
     */
    fun show(context: Context, events: List<RadarEvent>): Boolean {
        if (events.isEmpty()) return false
        if (!NotificationManagerCompat.from(context).areNotificationsEnabled()) return false
        ensureChannel(context)

        val title = if (events.size == 1) events[0].title else "${events.size} 条新热点"
        val body = events.joinToString("\n") { "· ${it.title}" }
        val summary = events.joinToString(" / ") { it.title }

        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pending = PendingIntent.getActivity(
            context,
            0,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_radar)
            .setContentTitle(title)
            .setContentText(summary)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setAutoCancel(true)
            .setContentIntent(pending)
            .build()

        return runCatching {
            NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification)
        }.isSuccess
    }
}