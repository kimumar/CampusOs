plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Never silently sign a release with a debug key. Supply the existing reviewed
// release key via local environment only; do not create or export signing material.
val cwSigning = listOf("CW_ANDROID_KEYSTORE", "CW_ANDROID_STORE_PASSWORD", "CW_ANDROID_KEY_ALIAS", "CW_ANDROID_KEY_PASSWORD").associateWith { providers.environmentVariable(it).orNull }
val cwSigningReady = cwSigning.values.all { !it.isNullOrBlank() }
val cwPreviousVersion = providers.environmentVariable("CW_ANDROID_PREVIOUS_VERSION_CODE").orNull?.toIntOrNull()

android {
    namespace = "com.example.campusos_mobile"
    compileSdk = maxOf(36, flutter.compileSdkVersion)
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // Preserve the installed application identity; independently confirm the Play Console package before upload.
        applicationId = "com.example.campusos_mobile"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        // ML Kit text recognition needs Android API 23 or later.
        minSdk = flutter.minSdkVersion
        targetSdk = maxOf(36, flutter.targetSdkVersion)
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (cwSigningReady) {
            create("campusWalkRelease") {
                storeFile = file(cwSigning.getValue("CW_ANDROID_KEYSTORE")!!)
                storePassword = cwSigning.getValue("CW_ANDROID_STORE_PASSWORD")
                keyAlias = cwSigning.getValue("CW_ANDROID_KEY_ALIAS")
                keyPassword = cwSigning.getValue("CW_ANDROID_KEY_PASSWORD")
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (cwSigningReady) signingConfig = signingConfigs.getByName("campusWalkRelease")
        }
    }
}

// Release packaging requires an independently observed previous version code.
// This is a build guard, not proof of signer identity or deployment approval.
tasks.matching { it.name == "preReleaseBuild" }.configureEach {
    doFirst {
        check(cwSigningReady && file(cwSigning["CW_ANDROID_KEYSTORE"]!!).isFile) { "Existing reviewed release signing configuration is required." }
        check(cwPreviousVersion != null && cwPreviousVersion >= 0 && flutter.versionCode > cwPreviousVersion) { "Set the observed previous version code and build with a higher --build-number." }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

 dependencies {
    implementation("com.google.android.play:integrity:1.6.0")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("androidx.credentials:credentials:1.6.0")
    implementation("androidx.credentials:credentials-play-services-auth:1.6.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
}
