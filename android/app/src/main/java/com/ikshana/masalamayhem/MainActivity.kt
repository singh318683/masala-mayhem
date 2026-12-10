package com.ikshana.masalamayhem

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject

/**
 * Runs the bundled web game (assets/web, copied from the repo root at build time)
 * fully offline in a WebView and connects it to AdMob and local reminders.
 *
 * The game talks to us through window.MMAndroid.postMessage(json) — the same messages the
 * iOS app receives through window.webkit.messageHandlers.mm:
 *   { type: "screen", name: "title" | "map" | "game" }   → banner only off the puzzle board
 *   { type: "interstitial" }                              → between levels (game decides when)
 *   { type: "rewarded", id }                              → answered with MMNative.onReward(id, bool)
 *   { type: "notifPermission" }                           → answered with MMNative.onNotifPermission(bool)
 *   { type: "reminders", enabled, livesFullAt, dailyAt, streak }
 *   { type: "privacyOptions" }                            → Google consent (UMP) privacy options form
 */
class MainActivity : ComponentActivity() {

    private lateinit var webView: WebView
    private lateinit var bannerSlot: FrameLayout
    private var screen = "title"

    private val notifPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        reportNotifPermission(granted && NotificationManagerCompat.from(this).areNotificationsEnabled())
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(BACKGROUND)
        }
        webView = WebView(this).apply {
            setBackgroundColor(BACKGROUND)
            overScrollMode = View.OVER_SCROLL_NEVER
            isVerticalScrollBarEnabled = false
            isHorizontalScrollBarEnabled = false
        }
        bannerSlot = FrameLayout(this).apply {
            setBackgroundColor(BACKGROUND)
            visibility = View.GONE
        }
        root.addView(webView, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(bannerSlot, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        setContentView(root)

        // Edge-to-edge: draw behind the system bars in the game's purple, keep content clear of them.
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.updatePadding(left = bars.left, top = bars.top, right = bars.right, bottom = bars.bottom)
            WindowInsetsCompat.CONSUMED
        }

        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG)
        val assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true          // localStorage holds the save (masala-mayhem-v1)
            mediaPlaybackRequiresUserGesture = false
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
            textZoom = 100
            allowFileAccess = false
            allowContentAccess = false
            cacheMode = WebSettings.LOAD_DEFAULT
            setSupportMultipleWindows(false)   // target=_blank links come through shouldOverrideUrlLoading
        }
        webView.addJavascriptInterface(GameBridge(this), "MMAndroid")
        webView.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                assetLoader.shouldInterceptRequest(request.url)

            // Keep the game inside the app; open web links (privacy page, recipe video) in the browser.
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url
                if (url.host == GAME_HOST) return false
                openExternal(url)
                return true
            }
        }
        if (savedInstanceState == null) webView.loadUrl(GAME_URL) else webView.restoreState(savedInstanceState)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                webView.evaluateJavascript(
                    "(window.MMNative && window.MMNative.back) ? String(window.MMNative.back()) : 'false'"
                ) { result ->
                    if (result?.contains("true") != true) {
                        // On the title screen: leave the app the normal way.
                        isEnabled = false
                        onBackPressedDispatcher.onBackPressed()
                        isEnabled = true
                    }
                }
            }
        })

        Reminders.ensureChannel(this)
        AdManager.bootstrap(this) { runOnUiThread { updateBanner() } }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onResume() {
        super.onResume()
        isForeground = true
        webView.onResume()
        AdManager.banner?.resume()
    }

    override fun onPause() {
        isForeground = false
        AdManager.banner?.pause()
        webView.onPause()
        super.onPause()
    }

    override fun onDestroy() {
        AdManager.destroyBanner()
        webView.destroy()
        super.onDestroy()
    }

    // ---- messages from the game (always called on the main thread) ----

    fun onGameMessage(json: String) {
        val msg = try { JSONObject(json) } catch (e: Exception) { return }
        when (msg.optString("type")) {
            "screen" -> { screen = msg.optString("name", "title"); updateBanner() }
            "interstitial" -> AdManager.showInterstitial(this)
            "rewarded" -> {
                val id = msg.optInt("id")
                AdManager.showRewarded(this) { earned -> js("window.MMNative && window.MMNative.onReward($id, $earned)") }
            }
            "notifPermission" -> requestNotifications()
            "reminders" -> Reminders.schedule(
                this,
                enabled = msg.optBoolean("enabled"),
                livesFullAt = msg.optLong("livesFullAt"),
                dailyAt = msg.optLong("dailyAt"),
                streak = msg.optInt("streak"),
            )
            "privacyOptions" -> AdManager.showPrivacyOptions(this) { shown ->
                if (!shown) js("window.MMNative && window.MMNative.toast && window.MMNative.toast('No ad privacy choices are needed where you are')")
            }
        }
    }

    /** Banner on the title and map screens only — never over the puzzle board. */
    private fun updateBanner() {
        val show = AdManager.canShowAds && screen != "game"
        if (show) AdManager.attachBanner(this, bannerSlot)
        bannerSlot.visibility = if (show) View.VISIBLE else View.GONE
    }

    private fun requestNotifications() {
        val enabled = NotificationManagerCompat.from(this).areNotificationsEnabled()
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notifPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
            return
        }
        if (!enabled) {
            // Turned off in system settings (or permanently denied): send the player there.
            openNotificationSettings()
        }
        reportNotifPermission(enabled)
    }

    private fun reportNotifPermission(granted: Boolean) {
        js("window.MMNative && window.MMNative.onNotifPermission($granted)")
    }

    private fun openNotificationSettings() {
        val intent = if (Build.VERSION.SDK_INT >= 26) {
            Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, packageName)
        } else {
            Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))
        }
        try { startActivity(intent) } catch (_: Exception) { }
    }

    private fun openExternal(url: Uri) {
        try { startActivity(Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE)) } catch (_: Exception) { }
    }

    fun js(code: String) {
        runOnUiThread { if (!isDestroyed) webView.evaluateJavascript(code, null) }
    }

    companion object {
        const val GAME_HOST = "appassets.androidplatform.net"
        const val GAME_URL = "https://$GAME_HOST/assets/web/index.html"
        val BACKGROUND = Color.rgb(27, 16, 53)   // #1B1035, the game's purple
        @Volatile var isForeground = false
    }
}
