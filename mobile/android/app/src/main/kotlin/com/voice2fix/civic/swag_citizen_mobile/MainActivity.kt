package com.voice2fix.civic.swag_citizen_mobile

import android.location.Geocoder
import io.flutter.plugin.common.MethodChannel
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine

class MainActivity : FlutterActivity() {
    private var duplex: DuplexAudio? = null
    private var liveSpeechBridge: LiveSpeechBridge? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        duplex = DuplexAudio(this, flutterEngine.dartExecutor.binaryMessenger)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "com.voice2fix.civic/geocode")
            .setMethodCallHandler { call, result ->
                val latitude = call.argument<Double>("latitude")
                val longitude = call.argument<Double>("longitude")
                if (call.method != "resolve" || latitude == null || longitude == null) {
                    result.notImplemented()
                } else {
                    val context = applicationContext
                    Thread {
                        val labels = runCatching {
                            @Suppress("DEPRECATION")
                            val address = Geocoder(context).getFromLocation(latitude, longitude, 1)?.firstOrNull()
                            // District is not a taluka. Only use an explicitly named subdivision.
                            val taluka = address?.subAdminArea?.takeIf {
                                Regex("(?i)taluk|tehsil|tahsil|तालुका|तहसील").containsMatchIn(it)
                            }
                            mapOf("taluka" to taluka, "locality" to listOfNotNull(
                                address?.subLocality, address?.locality
                            ).distinct().joinToString(", "))
                        }.getOrNull()
                        runOnUiThread { result.success(labels) }
                    }.start()
                }
            }
        liveSpeechBridge = LiveSpeechBridge(
            activity = this,
            messenger = flutterEngine.dartExecutor.binaryMessenger,
        )
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        if (liveSpeechBridge?.handleRequestPermissionsResult(requestCode, grantResults) == true) {
            return
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
    }

    override fun onPause() {
        duplex?.foreground(false)
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        duplex?.foreground(true)
    }

    override fun onDestroy() {
        duplex?.stop()
        liveSpeechBridge?.dispose()
        liveSpeechBridge = null
        super.onDestroy()
    }
}
