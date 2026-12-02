package com.ikshana.masalamayhem

import android.app.Activity
import android.os.SystemClock
import android.util.Log
import android.view.ViewGroup
import android.widget.FrameLayout
import com.google.android.gms.ads.AdListener
import com.google.android.gms.ads.AdRequest
import com.google.android.gms.ads.AdSize
import com.google.android.gms.ads.AdView
import com.google.android.gms.ads.FullScreenContentCallback
import com.google.android.gms.ads.LoadAdError
import com.google.android.gms.ads.MobileAds
import com.google.android.gms.ads.AdError
import com.google.android.gms.ads.interstitial.InterstitialAd
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback
import com.google.android.gms.ads.rewarded.RewardedAd
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback
import com.google.android.ump.ConsentInformation
import com.google.android.ump.ConsentRequestParameters
import com.google.android.ump.UserMessagingPlatform
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Mirrors ios/MasalaMayhem/AdManager.swift:
 *  1. Google UMP consent form (only shown where the law requires it, e.g. EU/UK)
 *  2. start the Google Mobile Ads SDK
 *  3. keep one interstitial and one rewarded ad preloaded
 * Debug builds use Google's test ad units (BuildConfig, see app/build.gradle.kts).
 */
object AdManager {
    private const val TAG = "MasalaAds"
    /** Minimum time between two interstitials (the game also only asks every 2nd level). */
    private const val INTERSTITIAL_COOLDOWN_MS = 90_000L

    @Volatile var canShowAds = false
        private set

    var banner: AdView? = null
        private set

    private var interstitial: InterstitialAd? = null
    private var rewarded: RewardedAd? = null
    private var lastInterstitial = 0L
    private var loadingInterstitial = false
    private var loadingRewarded = false
    private val started = AtomicBoolean(false)
    private var consent: ConsentInformation? = null

    fun bootstrap(activity: Activity, onReady: () -> Unit) {
        val info = UserMessagingPlatform.getConsentInformation(activity)
        consent = info
        val params = ConsentRequestParameters.Builder().build()
        info.requestConsentInfoUpdate(activity, params, {
            UserMessagingPlatform.loadAndShowConsentFormIfRequired(activity) { error ->
                if (error != null) Log.w(TAG, "Consent form: ${error.message}")
                if (info.canRequestAds()) start(activity, onReady)
            }
        }, { error ->
            Log.w(TAG, "Consent info update failed: ${error.message}")
            if (info.canRequestAds()) start(activity, onReady)
        })
        // Consent from an earlier session lets ads start straight away.
        if (info.canRequestAds()) start(activity, onReady)
    }

    private fun start(activity: Activity, onReady: () -> Unit) {
        if (!started.compareAndSet(false, true)) return
        val app = activity.applicationContext
        Thread {
            MobileAds.initialize(app) {
                activity.runOnUiThread {
                    canShowAds = true
                    loadInterstitial(activity)
                    loadRewarded(activity)
                    onReady()
                }
            }
        }.start()
    }

    // ---- privacy options (required entry point when UMP says so) ----

    fun showPrivacyOptions(activity: Activity, done: (Boolean) -> Unit) {
        val info = consent ?: UserMessagingPlatform.getConsentInformation(activity)
        if (info.privacyOptionsRequirementStatus != ConsentInformation.PrivacyOptionsRequirementStatus.REQUIRED) {
            done(false); return
        }
        UserMessagingPlatform.showPrivacyOptionsForm(activity) { error ->
            if (error != null) Log.w(TAG, "Privacy options: ${error.message}")
            done(true)
        }
    }

    // ---- banner (title + map screens only) ----

    fun attachBanner(activity: Activity, slot: FrameLayout) {
        if (!canShowAds) return
        val existing = banner
        if (existing != null) {
            if (existing.parent !== slot) {
                (existing.parent as? ViewGroup)?.removeView(existing)
                slot.addView(existing)
            }
            return
        }
        val metrics = activity.resources.displayMetrics
        val widthDp = (metrics.widthPixels / metrics.density).toInt().coerceAtMost(500)
        val view = AdView(activity).apply {
            adUnitId = BuildConfig.AD_BANNER
            setAdSize(AdSize.getLargeAnchoredAdaptiveBannerAdSize(activity, widthDp))
            adListener = object : AdListener() {
                override fun onAdFailedToLoad(error: LoadAdError) { Log.w(TAG, "Banner failed: ${error.message}") }
            }
        }
        slot.addView(view, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, android.view.Gravity.CENTER_HORIZONTAL
        ))
        view.loadAd(AdRequest.Builder().build())
        banner = view
    }

    fun destroyBanner() {
        banner?.let { (it.parent as? ViewGroup)?.removeView(it); it.destroy() }
        banner = null
    }

    // ---- interstitial ----

    private fun loadInterstitial(activity: Activity) {
        if (!canShowAds || loadingInterstitial || interstitial != null) return
        loadingInterstitial = true
        InterstitialAd.load(activity, BuildConfig.AD_INTERSTITIAL, AdRequest.Builder().build(),
            object : InterstitialAdLoadCallback() {
                override fun onAdLoaded(ad: InterstitialAd) { loadingInterstitial = false; interstitial = ad }
                override fun onAdFailedToLoad(error: LoadAdError) {
                    loadingInterstitial = false
                    Log.w(TAG, "Interstitial failed to load: ${error.message}")
                }
            })
    }

    /** Called by the game between levels. Silently does nothing if no ad is ready or one was shown recently. */
    fun showInterstitial(activity: Activity) {
        if (!canShowAds) return
        if (SystemClock.elapsedRealtime() - lastInterstitial < INTERSTITIAL_COOLDOWN_MS && lastInterstitial != 0L) return
        val ad = interstitial
        if (ad == null) { loadInterstitial(activity); return }
        interstitial = null
        lastInterstitial = SystemClock.elapsedRealtime()
        ad.fullScreenContentCallback = object : FullScreenContentCallback() {
            override fun onAdDismissedFullScreenContent() { loadInterstitial(activity) }
            override fun onAdFailedToShowFullScreenContent(error: AdError) {
                Log.w(TAG, "Interstitial failed to show: ${error.message}")
                loadInterstitial(activity)
            }
        }
        ad.show(activity)
    }

    // ---- rewarded ----

    private fun loadRewarded(activity: Activity) {
        if (!canShowAds || loadingRewarded || rewarded != null) return
        loadingRewarded = true
        RewardedAd.load(activity, BuildConfig.AD_REWARDED, AdRequest.Builder().build(),
            object : RewardedAdLoadCallback() {
                override fun onAdLoaded(ad: RewardedAd) { loadingRewarded = false; rewarded = ad }
                override fun onAdFailedToLoad(error: LoadAdError) {
                    loadingRewarded = false
                    Log.w(TAG, "Rewarded failed to load: ${error.message}")
                }
            })
    }

    /** `done(true)` only if the player watched long enough to earn the reward. */
    fun showRewarded(activity: Activity, done: (Boolean) -> Unit) {
        val ad = rewarded
        if (!canShowAds || ad == null) { done(false); loadRewarded(activity); return }
        rewarded = null
        var earned = false
        var finished = false
        val finish = { ok: Boolean -> if (!finished) { finished = true; done(ok) } }
        ad.fullScreenContentCallback = object : FullScreenContentCallback() {
            override fun onAdDismissedFullScreenContent() { finish(earned); loadRewarded(activity) }
            override fun onAdFailedToShowFullScreenContent(error: AdError) {
                Log.w(TAG, "Rewarded failed to show: ${error.message}")
                finish(false); loadRewarded(activity)
            }
        }
        ad.show(activity) { earned = true }
    }
}
