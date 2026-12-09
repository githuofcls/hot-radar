package com.hotradar.app.push

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

object PushScheduler {

    /**
     * 周期任务用 UPDATE 而不是 REPLACE：
     * REPLACE 会重置周期，导致「每次打开 App 都从零开始计时」，永远等不到提醒。
     */
    fun apply(context: Context, enabled: Boolean) {
        val manager = WorkManager.getInstance(context)
        if (!enabled) {
            manager.cancelUniqueWork(RadarWorker.WORK_NAME)
            return
        }
        val request = PeriodicWorkRequestBuilder<RadarWorker>(30, TimeUnit.MINUTES)
            .setConstraints(networkConstraint())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 10, TimeUnit.MINUTES)
            .build()
        manager.enqueueUniquePeriodicWork(
            RadarWorker.WORK_NAME,
            ExistingPeriodicWorkPolicy.UPDATE,
            request,
        )
    }

    /** 开启推送或保存设置时立刻查一次，不用干等 30 分钟。 */
    fun checkNow(context: Context) {
        val request = OneTimeWorkRequestBuilder<RadarWorker>()
            .setConstraints(networkConstraint())
            .build()
        WorkManager.getInstance(context).enqueue(request)
    }

    private fun networkConstraint() = Constraints.Builder()
        .setRequiredNetworkType(NetworkType.CONNECTED)
        .build()
}