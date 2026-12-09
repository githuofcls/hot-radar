package com.hotradar.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import com.hotradar.app.ui.FeedViewModel
import com.hotradar.app.ui.HotRadarTheme
import com.hotradar.app.ui.RadarApp

class MainActivity : ComponentActivity() {

    private val viewModel: FeedViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            HotRadarTheme {
                RadarApp(viewModel)
            }
        }
    }
}