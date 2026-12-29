plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val syncPythonSources by tasks.registering {
    doLast {
        val repoRoot = rootProject.projectDir.parentFile
        val dst = project.file("src/main/python/bundled")
        if (dst.exists()) dst.deleteRecursively()
        dst.mkdirs()

        val pyFiles = listOf(
            "app.py",
            "qr_svg.py",
            "compendium_catalog.py",
            "compendium_i18n.py",
            "guides_catalog.py",
            "animal_images_map.json",
            "sync_data.py",
            "download_hq.py",
            "download_trophies.py",
            "download_animals.py",
            "import_save.py",
            "save_manager.py",
            "ps5_manager.py",
        )
        for (name in pyFiles) {
            val f = File(repoRoot, name)
            if (f.exists()) f.copyTo(File(dst, name), overwrite = true)
        }

        val staticSrc = File(repoRoot, "static")
        if (staticSrc.exists()) {
            staticSrc.copyRecursively(File(dst, "static"), overwrite = true)
        }

        // 内置图片包（分类图标 + 奖杯/成就图 + 255张真实动物图）
        val bundledDataSrc = File(repoRoot, "bundled_data")
        if (bundledDataSrc.exists()) {
            bundledDataSrc.copyRecursively(File(dst, "bundled_data"), overwrite = true)
        }

        val sgCandidates = listOf(
            File(repoRoot, "vendor/save-garage"),
            File(repoRoot.parentFile, "save-garage"),
        )
        val sgSrc = sgCandidates.firstOrNull { File(it, "engine").exists() }
        if (sgSrc != null) {
            val sgDst = File(dst, "vendor/save-garage")
            File(sgSrc, "engine").copyRecursively(File(sgDst, "engine"), overwrite = true)
            val artSrc = File(sgSrc, "ui/art")
            if (artSrc.exists()) {
                val artDst = File(sgDst, "ui/art")
                artDst.mkdirs()
                val keepDirs = setOf("vehicles", "weapons", "standouts")
                artSrc.listFiles()?.forEach { f ->
                    if (f.isFile) {
                        f.copyTo(File(artDst, f.name), overwrite = true)
                    } else if (f.isDirectory && f.name in keepDirs) {
                        f.copyRecursively(File(artDst, f.name), overwrite = true)
                    }
                }
            }
            for (doc in listOf("LICENSE", "NOTICE", "CREDITS.md")) {
                val df = File(sgSrc, doc)
                if (df.exists()) df.copyTo(File(sgDst, doc), overwrite = true)
            }
        }
    }
}

tasks.named("preBuild") {
    dependsOn(syncPythonSources)
}

android {
    namespace = "com.gta6map.companion"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.gta6map.companion"
        minSdk = 26
        targetSdk = 34
        versionCode = 141
        versionName = "1.4.1"

        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a")
        }
    }

    signingConfigs {
        getByName("debug") {
            storeFile = file("gta6map.keystore")
            storePassword = "gta6mapcompanion"
            keyAlias = "gta6map"
            keyPassword = "gta6mapcompanion"
        }
    }

    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.getByName("debug")
        }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"
        pip {
            install("cryptography")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.webkit:webkit:1.11.0")
}
