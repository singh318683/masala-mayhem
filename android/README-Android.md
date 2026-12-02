# Masala Mayhem — Android app

A native Kotlin shell that runs the shared web game fully offline in a WebView and earns through
**Google AdMob**, the same way the iOS app does. Package: `com.ikshana.masalamayhem`. Portrait, phones.

The game is **not copied into this folder**. Every build copies `index.html`, `game.js`, `levels.js`,
`style.css` and `favicon.svg` from the repo root into the APK's assets (Gradle task `:app:syncWebAssets`),
so the Android game is always the same as the website. (For iOS run `scripts/sync-web.sh`.)

Toolchain: Android Gradle Plugin 9.1.0, Gradle 9.3.1, built-in Kotlin, JDK 17+, `compileSdk`/`targetSdk` 36
(Google Play requires API 36 for new apps and updates since 31 Aug 2026), `minSdk` 24 (Google Mobile Ads 25 needs 24).

## Open and run
1. Android Studio → **File → Open** → choose this `android` folder (the one with `settings.gradle.kts`).
2. Let it sync (first sync downloads Gradle 9.3.1 and the libraries).
3. Pick a phone or emulator (API 24+) and press **Run**. Debug builds show Google's **test** ads — safe to tap.

Command line: `cd android && ./gradlew assembleDebug` → `app/build/outputs/apk/debug/app-debug.apk`.

## What the app does around the game
| Piece | Where | Notes |
|---|---|---|
| WebView | `MainActivity.kt` | Bundled assets served from `https://appassets.androidplatform.net/assets/web/` (WebViewAssetLoader), localStorage on, zoom off. Links (privacy page, recipe video) open in the browser. |
| JS bridge | `GameBridge.kt` → `window.MMAndroid` | Same messages as iOS (`screen`, `interstitial`, `rewarded`) plus `notifPermission`, `reminders`, `privacyOptions`. |
| Back button | `MainActivity.kt` + `MMNative.back()` in `game.js` | Closes dialogs → leaves a level (with the "uses a life" warning) → map → title → exits. |
| Edge-to-edge | `MainActivity.kt` | Draws behind the system bars in the game's purple; content padded by the bar insets. |
| Ads | `AdManager.kt` | UMP consent form first (only where required), then Mobile Ads. Banner on title/map only, interstitial from the 3rd finished level every 2nd level with a 90 s cooldown, rewarded for +5 moves / boosters / +1 life / free booster. |
| Reminders | `Reminders.kt` | Opt-in. "Lives are full" + one Daily Masala reminder a day at 6 pm. The game asks after the player first loses a life or clears 3 levels — never on first launch. The 🔔 on the map turns them on/off. Inexact alarms, re-armed after reboot. |

## Before the Play Store release
1. **AdMob:** add an *Android* app "Masala Mayhem" in AdMob (the iOS one can't be reused), create Banner,
   Interstitial and Rewarded units, and paste the four IDs into `android/gradle.properties`
   (`mm.admob.appId`, `mm.admob.banner`, `mm.admob.interstitial`, `mm.admob.rewarded`).
   A release build **fails on purpose** until they are filled in. Then link the app to its Play listing in AdMob
   and make sure `https://ikshana-solutions.com/app-ads.txt` lists the publisher (it's the same publisher ID as iOS).
2. **AdMob → Privacy & messaging:** publish a GDPR (EU/UK) consent message for the Android app. Without it the
   UMP form can't show and ads won't serve in those regions. The title screen shows "Ad privacy choices" so players can change consent.
3. **Upload key:** create a keystore (Android Studio → Build → Generate Signed App Bundle → Create new), keep it and its passwords
   somewhere safe (not in git), and enrol in Play App Signing. Optionally create `android/keystore.properties`
   (git-ignored) with `storeFile`, `storePassword`, `keyAlias`, `keyPassword` so `./gradlew bundleRelease` signs automatically.
4. **Build the bundle:** `./gradlew bundleRelease` → `app/build/outputs/bundle/release/app-release.aab`.
   Bump `versionCode` in `app/build.gradle.kts` for every upload.
5. **Play Console:** create the app, store listing (512 px icon, feature graphic 1024×500, phone screenshots),
   content rating questionnaire, target audience (pick 13+ unless you want the Families programme, which has stricter ad rules),
   **Ads: Yes**, privacy policy URL `https://masala-mayhem.vercel.app/privacy.html`, and the **Data safety** form
   (the app itself collects nothing; declare what the Google Mobile Ads SDK collects: device/advertising ID,
   approximate location from IP, app interactions, diagnostics — shared with Google for advertising/analytics, encrypted in transit).
   Make sure the privacy policy mentions ads and the advertising ID, and add Android to it.
6. Optional: in Play Console → Device catalog, exclude tablets if you only want phones (Android 16 ignores the
   portrait lock on large screens; the game still works there).
