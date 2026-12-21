package com.gta6map.companion

import android.annotation.SuppressLint
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val filePickerLauncher =
        registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
            val cb = filePathCallback
            filePathCallback = null
            if (cb != null) {
                cb.onReceiveValue(if (uri != null) arrayOf(uri) else null)
            }
        }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        webView = WebView(this).apply {
            setBackgroundColor(Color.parseColor("#14161a"))
            setLayerType(View.LAYER_TYPE_HARDWARE, null)
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                allowFileAccess = true
                allowContentAccess = true
                mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
                useWideViewPort = true
                loadWithOverviewMode = true
                builtInZoomControls = false
                displayZoomControls = false
            }
            webViewClient = WebViewClient()
            addJavascriptInterface(object {
                @JavascriptInterface
                fun toggleOrientation() {
                    runOnUiThread {
                        val isLand = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
                        requestedOrientation = if (isLand) {
                            ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
                        } else {
                            ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                        }
                    }
                }
            }, "AndroidApp")
            webChromeClient = object : WebChromeClient() {
                override fun onShowFileChooser(
                    view: WebView?,
                    filePathCb: ValueCallback<Array<Uri>>?,
                    fileChooserParams: FileChooserParams?
                ): Boolean {
                    filePathCallback?.onReceiveValue(null)
                    filePathCallback = filePathCb
                    filePickerLauncher.launch(arrayOf("*/*"))
                    return true
                }
            }
        }
        setContentView(webView)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) {
                    webView.goBack()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })

        // 显示轻量暗色启动过渡页
        webView.loadDataWithBaseURL(
            null,
            """
            <html><body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:#14161a;color:#eceef2;font-family:sans-serif;">
            <div style="text-align:center;">
              <div style="font-size:20px;font-weight:700;color:#f0c05a;margin-bottom:8px;">GTA VI 全收集互动地图</div>
              <div style="font-size:13px;color:#9aa0ae;">正在启动本地离线引擎与存档解析器...</div>
            </div></body></html>
            """.trimIndent(),
            "text/html",
            "UTF-8",
            null
        )

        thread(isDaemon = true) {
            if (!Python.isStarted()) {
                Python.start(AndroidPlatform(applicationContext))
            }
            val py = Python.getInstance()
            val entry = py.getModule("android_entry")
            val url = entry.callAttr("start", filesDir.absolutePath, 8765).toString()

            waitForServer("$url/api/init-status", 15000)
            runOnUiThread {
                webView.loadUrl(url)
            }
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (::webView.isInitialized) {
            webView.post {
                webView.evaluateJavascript("window.dispatchEvent(new Event('resize'));", null)
            }
        }
    }

    private fun waitForServer(healthUrl: String, timeoutMs: Long) {
        val start = System.currentTimeMillis()
        while (System.currentTimeMillis() - start < timeoutMs) {
            try {
                val conn = (URL(healthUrl).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 500
                    readTimeout = 500
                    requestMethod = "GET"
                }
                val code = conn.responseCode
                conn.disconnect()
                if (code in 200..499) return
            } catch (_: Exception) {
            }
            Thread.sleep(200)
        }
    }
}
