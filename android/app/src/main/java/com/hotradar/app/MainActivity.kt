package com.hotradar.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import com.hotradar.app.data.Settings
import com.hotradar.app.push.PushScheduler
import com.hotradar.app.ui.FeedViewModel
import com.hotradar.app.ui.HotRadarTheme
import com.hotradar.app.ui.RadarApp

class MainActivity : ComponentActivity() {

    private val viewModel: FeedViewModel by viewModels()

    /**
     * 必须在 onCreate 之前注册（属性初始化阶段）。
     * 用户一打开「热点提醒」就请求授权——只在启动时请求的话，
     * Android 13+ 上用户中途开开关会一直没授权，通知静默丢失。
     */
    private val notifyPermissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { /* 授权结果不影响主流程 */ }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // 每次启动都重新对齐一次排程：用户可能刚在设置里改过开关
        PushScheduler.apply(this, Settings.pushEnabled(this))
        if (Settings.pushEnabled(this)) {
            ensureNotificationPermission()
        }

        setContent {
            HotRadarTheme {
                RadarApp(
                    vm = viewModel,
                    onRequestNotificationPermission = ::ensureNotificationPermission,
                )
            }
        }
    }

    private fun ensureNotificationPermission() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
            return
        }
        notifyPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
}