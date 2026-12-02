# Keep the JavaScript bridge methods called by the web game.
-keepclassmembers class com.ikshana.masalamayhem.GameBridge {
    @android.webkit.JavascriptInterface <methods>;
}
