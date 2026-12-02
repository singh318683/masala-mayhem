package com.ikshana.masalamayhem

import android.webkit.JavascriptInterface
import org.json.JSONObject

/**
 * Exposed to the game as window.MMAndroid. Only the bundled game page can call it:
 * every other URL is opened in the browser, never inside this WebView.
 */
class GameBridge(private val activity: MainActivity) {

    /** Same messages the iOS app gets. JavaScript-interface calls arrive on a background thread. */
    @JavascriptInterface
    fun postMessage(json: String) {
        activity.runOnUiThread { activity.onGameMessage(json) }
    }

    /** What this shell supports, read once when the game starts. */
    @JavascriptInterface
    fun caps(): String = JSONObject()
        .put("platform", "android")
        .put("notifications", true)
        .put("privacyOptions", true)
        .put("version", BuildConfig.VERSION_NAME)
        .toString()
}
