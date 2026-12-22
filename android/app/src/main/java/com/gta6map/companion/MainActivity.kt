package com.gta6map.companion

import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private var filePathCallback: ValueCallback<Array<Uri>>? = null
    private var lastBackPressedAt: Long = 0L
    private var appLoaded: Boolean = false
    private var pendingInstallApkPath: String? = null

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
        applySystemBars(resources.configuration)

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
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                    val u = request?.url?.toString() ?: return false
                    if (u.startsWith("http://127.0.0.1") || u.startsWith("http://localhost")) {
                        return false
                    }
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u)))
                    } catch (_: Exception) {}
                    return true
                }

                override fun onPageFinished(view: WebView?, url: String?) {
                    super.onPageFinished(view, url)
                    if (url != null && url.startsWith("http://127.0.0.1")) {
                        // 清空开屏页历史记录，彻底避免边缘返回手势退回开屏转圈页
                        if (!appLoaded) {
                            appLoaded = true
                            view?.clearHistory()
                        }
                    }
                }
            }
            setDownloadListener { url, _, _, _, _ ->
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                } catch (_: Exception) {}
            }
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

                @JavascriptInterface
                fun installApk(apkPath: String): Boolean {
                    runOnUiThread {
                        launchApkInstaller(apkPath)
                    }
                    return true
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

        // 单次边缘左滑/右滑不动作，2 秒内连续滑动 2 次退出应用
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val now = System.currentTimeMillis()
                if (now - lastBackPressedAt <= 2000L) {
                    finish()
                } else {
                    lastBackPressedAt = now
                    Toast.makeText(this@MainActivity, "再滑一次退出 GTA VI 互动地图", Toast.LENGTH_SHORT).show()
                }
            }
        })

        // 显示适配手机 DPI 的暗色大字启动开屏页
        webView.loadDataWithBaseURL(
            null,
            """
            <!DOCTYPE html><html lang="zh-CN"><head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
            <style>
              * { box-sizing: border-box; margin: 0; padding: 0; }
              body {
                height: 100vh; display: flex; align-items: center; justify-content: center;
                background: radial-gradient(circle at 50% 35%, #241f30 0%, #14161a 70%);
                color: #eceef2; font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
                padding: 24px;
              }
              .wrap { text-align: center; max-width: 90vw; }
              .badge {
                width: 78px; height: 78px; margin: 0 auto 20px; border-radius: 50%;
                background: #1b1e26; border: 3px solid #f0c05a;
                display: flex; align-items: center; justify-content: center;
                font-size: 32px; font-weight: 800; color: #f0c05a; letter-spacing: 1px;
                box-shadow: 0 8px 28px rgba(240, 192, 90, 0.25);
              }
              h1 { font-size: 28px; font-weight: 700; color: #f0c05a; margin-bottom: 12px; letter-spacing: 0.5px; }
              p { font-size: 16px; color: #b8c0d2; line-height: 1.6; }
              .sp {
                width: 34px; height: 34px; margin: 24px auto 0;
                border: 3px solid rgba(255,255,255,0.14); border-top-color: #f0c05a;
                border-radius: 50%; animation: s 0.8s linear infinite;
              }
              @keyframes s { to { transform: rotate(360deg); } }
            </style></head>
            <body><div class="wrap">
              <div class="badge">VI</div>
              <h1>GTA VI 全收集互动地图</h1>
              <p>正在启动本地离线引擎与存档解析器...</p>
              <div class="sp"></div>
            </div></body></html>
            """.trimIndent(),
            "text/html",
            "UTF-8",
            null
        )

        thread(isDaemon = true) {
            try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(applicationContext))
                }
                val py = Python.getInstance()
                val entry = py.getModule("android_entry")
                val url = entry.callAttr("start", filesDir.absolutePath, 8765).toString()

                val ready = waitForServer("$url/api/init-status", 30000)
                runOnUiThread {
                    if (ready) {
                        webView.loadUrl(url)
                    } else {
                        showStartupError("本地离线服务启动超时（端口 8765 未响应），请彻底关闭 App 后重试。")
                    }
                }
            } catch (t: Throwable) {
                val msg = (t.message ?: t.javaClass.simpleName).replace("<", "&lt;").replace(">", "&gt;")
                runOnUiThread {
                    showStartupError("本地离线引擎启动异常：<br>$msg")
                }
            }
        }
    }

    private fun showStartupError(detailHtml: String) {
        webView.loadDataWithBaseURL(
            null,
            """
            <!DOCTYPE html><html lang="zh-CN"><head>
            <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
            <style>
              body { margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
                background: #14161a; color: #eceef2; font-family: sans-serif; padding: 24px; }
              .box { max-width: 92vw; background: #1c1f27; border: 1px solid #3a3f4e; border-radius: 14px; padding: 22px; }
              h2 { color: #ff7b86; margin: 0 0 12px; font-size: 20px; }
              p { color: #cbd2e0; font-size: 14px; line-height: 1.6; word-break: break-word; }
            </style></head><body><div class="box">
              <h2>启动失败</h2><p>$detailHtml</p>
            </div></body></html>
            """.trimIndent(),
            "text/html",
            "UTF-8",
            null
        )
    }

    private fun applySystemBars(cfg: Configuration) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            window.attributes = window.attributes.apply {
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
        }
        val isLand = cfg.orientation == Configuration.ORIENTATION_LANDSCAPE
        WindowCompat.setDecorFitsSystemWindows(window, !isLand)
        val controller = WindowCompat.getInsetsController(window, window.decorView)
        controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        if (isLand) {
            controller.hide(WindowInsetsCompat.Type.systemBars())
        } else {
            controller.show(WindowInsetsCompat.Type.systemBars())
            controller.isAppearanceLightStatusBars = false
            controller.isAppearanceLightNavigationBars = false
        }
    }

    override fun onResume() {
        super.onResume()
        val pending = pendingInstallApkPath
        if (pending != null && (Build.VERSION.SDK_INT < Build.VERSION_CODES.O || packageManager.canRequestPackageInstalls())) {
            pendingInstallApkPath = null
            launchApkInstaller(pending)
        }
    }

    private fun launchApkInstaller(apkPath: String) {
        try {
            val apkFile = File(apkPath)
            if (!apkFile.exists()) {
                Toast.makeText(this, "未找到下载的 APK 文件，请重试", Toast.LENGTH_SHORT).show()
                return
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !packageManager.canRequestPackageInstalls()) {
                pendingInstallApkPath = apkPath
                Toast.makeText(this, "请开启「允许来自此来源的应用」后返回，将自动弹出安装界面", Toast.LENGTH_LONG).show()
                val intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))
                startActivity(intent)
                return
            }
            val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", apkFile)
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, "application/vnd.android.package-archive")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            startActivity(intent)
        } catch (e: Exception) {
            Toast.makeText(this, "拉起系统安装器失败：${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            applySystemBars(resources.configuration)
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        applySystemBars(newConfig)
        if (::webView.isInitialized) {
            webView.post {
                webView.evaluateJavascript("window.dispatchEvent(new Event('resize'));", null)
            }
        }
    }

    private fun waitForServer(healthUrl: String, timeoutMs: Long): Boolean {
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
                if (code in 200..499) return true
            } catch (_: Exception) {
            }
            Thread.sleep(200)
        }
        return false
    }
}
