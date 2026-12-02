import java.util.Properties

plugins {
    id("com.android.application")
}

// ---------------------------------------------------------------------------
// The game itself is the shared web game at the repo root. It is copied into
// the APK's assets at build time, so Android can never drift from the website.
// ---------------------------------------------------------------------------
val sharedWebFiles = listOf("index.html", "game.js", "levels.js", "style.css", "favicon.svg")

abstract class SyncWebAssets : DefaultTask() {
    @get:InputFiles
    abstract val webFiles: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun sync() {
        val out = outputDir.get().asFile.resolve("web")
        out.deleteRecursively()
        out.mkdirs()
        webFiles.forEach { f ->
            require(f.isFile) { "Missing web file ${f.path} — run the build from a full checkout" }
            f.copyTo(out.resolve(f.name), overwrite = true)
        }
    }
}

val syncWebAssets = tasks.register<SyncWebAssets>("syncWebAssets") {
    webFiles.from(sharedWebFiles.map { name -> rootProject.rootDir.resolve("../$name") })
}

// Release AdMob IDs (see android/gradle.properties). Debug always uses Google's test IDs.
fun prop(name: String): String = (project.findProperty(name) as String?)?.trim().orEmpty()
val releaseAppId = prop("mm.admob.appId")
val releaseBanner = prop("mm.admob.banner")
val releaseInterstitial = prop("mm.admob.interstitial")
val releaseRewarded = prop("mm.admob.rewarded")

// Optional release signing: android/keystore.properties (never committed) with
// storeFile, storePassword, keyAlias, keyPassword. Without it the release build is unsigned.
val keystoreProps = Properties().apply {
    val f = rootProject.file("keystore.properties")
    if (f.isFile) f.inputStream().use { load(it) }
}

android {
    namespace = "com.ikshana.masalamayhem"
    compileSdk = 36
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "com.ikshana.masalamayhem"
        // Google Mobile Ads 25 requires API 24 (Android 7.0).
        minSdk = 24
        // Google Play requires new apps and updates to target Android 16 (API 36) from 31 August 2026.
        targetSdk = 36
        versionCode = 1
        versionName = "1.0.0"
    }

    signingConfigs {
        if (keystoreProps.getProperty("storeFile") != null) {
            create("release") {
                storeFile = rootProject.file(keystoreProps.getProperty("storeFile"))
                storePassword = keystoreProps.getProperty("storePassword")
                keyAlias = keystoreProps.getProperty("keyAlias")
                keyPassword = keystoreProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        debug {
            // Google's public TEST IDs — safe to tap. https://developers.google.com/admob/android/test-ads
            manifestPlaceholders["admobAppId"] = "ca-app-pub-3940256099942544~3347511713"
            buildConfigField("String", "AD_BANNER", "\"ca-app-pub-3940256099942544/9214589741\"")
            buildConfigField("String", "AD_INTERSTITIAL", "\"ca-app-pub-3940256099942544/1033173712\"")
            buildConfigField("String", "AD_REWARDED", "\"ca-app-pub-3940256099942544/5224354917\"")
        }
        release {
            manifestPlaceholders["admobAppId"] = releaseAppId
            buildConfigField("String", "AD_BANNER", "\"$releaseBanner\"")
            buildConfigField("String", "AD_INTERSTITIAL", "\"$releaseInterstitial\"")
            buildConfigField("String", "AD_REWARDED", "\"$releaseRewarded\"")
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfigs.findByName("release")?.let { signingConfig = it }
        }
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(syncWebAssets, SyncWebAssets::outputDir)
    }
}

// Refuse to build a release while the Android AdMob IDs are still placeholders.
val checkReleaseAdIds = tasks.register("checkReleaseAdIds") {
    val ids = listOf(releaseAppId, releaseBanner, releaseInterstitial, releaseRewarded)
    doLast {
        val bad = ids.any { it.isEmpty() || it.contains("REPLACE_ME") || it.contains("3940256099942544") }
        if (bad) throw GradleException(
            "Release AdMob IDs are not set. Create the Android app in AdMob and fill mm.admob.* in android/gradle.properties."
        )
    }
}
tasks.configureEach {
    if (name == "preReleaseBuild") dependsOn(checkReleaseAdIds)
}

dependencies {
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.activity:activity-ktx:1.11.0")
    implementation("androidx.webkit:webkit:1.14.0")
    // Ads pulls in an old Fragment; 1.3+ is needed for registerForActivityResult (notification permission).
    implementation("androidx.fragment:fragment-ktx:1.8.9")
    implementation("com.google.android.gms:play-services-ads:25.5.0")
    implementation("com.google.android.ump:user-messaging-platform:4.0.0")
}
