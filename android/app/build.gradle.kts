import java.time.Duration
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "local.ebk.hub"
    compileSdk = 36

    defaultConfig {
        applicationId = "local.ebk.hub"
        minSdk = 26
        targetSdk = 36
        // Every build gets a higher versionCode (minutes since 2026), so updates always install.
        val built = LocalDateTime.now()
        versionCode = Duration.between(LocalDateTime.of(2026, 1, 1, 0, 0), built).toMinutes().toInt()
        versionName = "1.1 (" + built.format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")) + ")"
        ndk { abiFilters += listOf("arm64-v8a") }
    }

    // Releases are signed by GitHub Actions with the key in the repository's secrets
    // (.github/workflows/build.yml). Without it (a local test build), the debug key is used.
    val keystore = System.getenv("EBK_KEYSTORE")
    signingConfigs {
        if (keystore != null) {
            create("ebk") {
                storeFile = file(keystore)
                storePassword = System.getenv("EBK_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("EBK_KEY_ALIAS")
                keyPassword = System.getenv("EBK_KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (keystore != null) "ebk" else "debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

chaquopy {
    defaultConfig {
        version = "3.13"
        buildPython(providers.gradleProperty("ebk.buildPython").getOrElse("python3.13"))  // or set ebk.buildPython in ~/.gradle/gradle.properties
        pip {
            install("lxml")
            install("pycryptodome")
            install("certifi")
        }
        extractPackages("certifi")
    }
    sourceSets {
        getByName("main") {
            srcDir("../../core")        // the same Python code as the computer version
        }
    }
}
