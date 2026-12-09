package com.hotradar.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import com.hotradar.app.data.Settings
import com.hotradar.app.push.PushScheduler
import com.hotradar.app.ui.FeedViewModel
import com.hotradar.app.ui.HotRadarTheme
import com.hotradar.app.ui.RadarApp

class MainActivity : ComponentActivity() {

    private val viewModel: FeedViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // 每次启动都重新对齐一次排程：用户可能刚在设置里改过开关
        PushScheduler.apply(this, Settings.pushEnabled(this))
        if (Settings.pushEnabled(this)) {
            requestNotificationPermissionIfNeeded()
        }

        setContent {
            HotRadarTheme {
                RadarApp(viewModel)
            }
        }
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
            return
        }
        requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQUEST_CODE_NOTIFY)
    }

    private companion object {
        const val REQUEST_CODE_NOTIFY = 1001
    }
}