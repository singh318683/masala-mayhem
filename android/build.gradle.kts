plugins {
    // Same toolchain as Ikshana's other Android projects: AGP 9.1.0 + Gradle 9.3.1.
    // AGP 9 has Kotlin built in, so org.jetbrains.kotlin.android is not applied.
    id("com.android.application") version "9.1.0" apply false
}
