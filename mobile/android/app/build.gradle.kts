import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

val signingHome = file(System.getenv("VOICE2FIX_SIGNING_DIR")
    ?: "${System.getProperty("user.home")}/.android/voice2fix-signing")
val uploadProperties = Properties().apply {
    val input = signingHome.resolve("upload.properties")
    if (input.isFile) input.inputStream().use { load(it) }
}

android {
    namespace = "com.voice2fix.civic.swag_citizen_mobile"
    compileSdk {
        version = release(37) {
            minorApiLevel = 0
        }
    }
    ndkVersion = flutter.ndkVersion

    // Smaller direct-download APKs. Android extracts the libraries at install time.
    if (providers.gradleProperty("compressApkLibs").orNull.toBoolean()) {
        packaging {
            jniLibs.useLegacyPackaging = true
        }
    }

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "com.voice2fix.civic.swag_citizen_mobile"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = maxOf(flutter.minSdkVersion, 24)
        targetSdk = flutter.targetSdkVersion
        multiDexEnabled = true
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        create("upload") {
            storeFile = signingHome.resolve("voice2fix-upload.p12")
            storeType = "PKCS12"
            storePassword = uploadProperties.getProperty("password")
            keyPassword = storePassword
            keyAlias = "voice2fix-upload"
        }
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.getByName("upload")
        }
    }
}

tasks.matching { it.name == "preReleaseBuild" }.configureEach {
    doFirst {
        check(signingHome.resolve("voice2fix-upload.p12").isFile &&
              !uploadProperties.getProperty("password").isNullOrBlank()) {
            "Missing Voice2Fix upload keystore or upload.properties"
        }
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
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
