package com.voice2fix.civic.swag_citizen_mobile

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel

/**
 * Native Android live SpeechRecognizer bridge streaming real-time partial words
 * and microphone RMS amplitude for English (en-IN), Hindi (hi-IN), and Marathi (mr-IN).
 */
class LiveSpeechBridge(
    private val activity: Activity,
    messenger: BinaryMessenger,
) : MethodChannel.MethodCallHandler, EventChannel.StreamHandler {

    companion object {
        const val METHOD_CHANNEL = "com.voice2fix.civic/speech"
        const val EVENT_CHANNEL = "com.voice2fix.civic/speech_events"
        private const val REQ_AUDIO_PERMISSION = 4401
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    private val methodChannel = MethodChannel(messenger, METHOD_CHANNEL)
    private val eventChannel = EventChannel(messenger, EVENT_CHANNEL)

    private var eventSink: EventChannel.EventSink? = null
    private var recognizer: SpeechRecognizer? = null
    private var isListening = false
    private var lastPartialText = ""
    private var pendingStartCall: Pair<String, MethodChannel.Result>? = null

    init {
        methodChannel.setMethodCallHandler(this)
        eventChannel.setStreamHandler(this)
    }

    override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
        eventSink = events
    }

    override fun onCancel(arguments: Any?) {
        eventSink = null
    }

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "isAvailable" -> {
                val available = SpeechRecognizer.isRecognitionAvailable(activity)
                result.success(available)
            }
            "hasPermission" -> {
                result.success(hasAudioPermission())
            }
            "startListening" -> {
                val localeTag = call.argument<String>("localeTag") ?: "en-IN"
                if (!SpeechRecognizer.isRecognitionAvailable(activity)) {
                    result.error("UNAVAILABLE", "Android SpeechRecognizer is unavailable on this device.", null)
                    return
                }
                if (!hasAudioPermission()) {
                    pendingStartCall = localeTag to result
                    ActivityCompat.requestPermissions(
                        activity,
                        arrayOf(Manifest.permission.RECORD_AUDIO),
                        REQ_AUDIO_PERMISSION,
                    )
                    return
                }
                startInternal(localeTag, result)
            }
            "stopListening" -> {
                mainHandler.post {
                    try {
                        recognizer?.stopListening()
                    } catch (_: Exception) {
                    }
                    isListening = false
                    result.success(lastPartialText)
                }
            }
            "cancelListening" -> {
                mainHandler.post {
                    destroyRecognizer()
                    isListening = false
                    lastPartialText = ""
                    result.success(null)
                }
            }
            else -> result.notImplemented()
        }
    }

    fun handleRequestPermissionsResult(requestCode: Int, grantResults: IntArray): Boolean {
        if (requestCode != REQ_AUDIO_PERMISSION) return false
        val pending = pendingStartCall
        pendingStartCall = null
        if (pending != null) {
            val granted = grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED
            if (granted) {
                startInternal(pending.first, pending.second)
            } else {
                pending.second.error("PERMISSION_DENIED", "Microphone permission denied.", null)
            }
        }
        return true
    }

    fun dispose() {
        mainHandler.post {
            destroyRecognizer()
        }
        methodChannel.setMethodCallHandler(null)
        eventChannel.setStreamHandler(null)
    }

    private fun hasAudioPermission(): Boolean {
        return ContextCompat.checkSelfPermission(
            activity,
            Manifest.permission.RECORD_AUDIO,
        ) == PackageManager.PERMISSION_GRANTED
    }

    private fun emit(payload: Map<String, Any?>) {
        mainHandler.post {
            eventSink?.success(payload)
        }
    }

    private fun destroyRecognizer() {
        try {
            recognizer?.cancel()
            recognizer?.destroy()
        } catch (_: Exception) {
        }
        recognizer = null
    }

    private fun startInternal(localeTag: String, result: MethodChannel.Result) {
        mainHandler.post {
            destroyRecognizer()
            lastPartialText = ""
            try {
                val sr = SpeechRecognizer.createSpeechRecognizer(activity)
                recognizer = sr
                sr.setRecognitionListener(object : RecognitionListener {
                    override fun onReadyForSpeech(params: Bundle?) {
                        isListening = true
                        emit(mapOf("type" to "ready", "localeTag" to localeTag))
                    }

                    override fun onBeginningOfSpeech() {
                        emit(mapOf("type" to "speech_start"))
                    }

                    override fun onRmsChanged(rmsdB: Float) {
                        val norm = ((rmsdB + 2.0f) / 12.0f).coerceIn(0.08f, 1.0f).toDouble()
                        emit(mapOf("type" to "rms", "level" to norm))
                    }

                    override fun onBufferReceived(buffer: ByteArray?) {}

                    override fun onEndOfSpeech() {
                        isListening = false
                        emit(mapOf("type" to "end"))
                    }

                    override fun onError(error: Int) {
                        isListening = false
                        val message = when (error) {
                            SpeechRecognizer.ERROR_AUDIO -> "Audio recording error"
                            SpeechRecognizer.ERROR_CLIENT -> "Speech client error"
                            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Microphone permission required"
                            SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "Network error during recognition"
                            SpeechRecognizer.ERROR_NO_MATCH -> "No speech recognized"
                            SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "Recognizer busy"
                            SpeechRecognizer.ERROR_SERVER -> "Speech server error"
                            SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "No speech input"
                            else -> "Speech recognition error ($error)"
                        }
                        emit(
                            mapOf(
                                "type" to "error",
                                "code" to error,
                                "message" to message,
                                "partialText" to lastPartialText,
                            ),
                        )
                    }

                    override fun onResults(results: Bundle?) {
                        isListening = false
                        val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val text = matches?.firstOrNull()?.trim().orEmpty()
                        val effective = if (text.isNotEmpty()) text else lastPartialText
                        lastPartialText = effective
                        emit(
                            mapOf(
                                "type" to "final",
                                "text" to effective,
                                "localeTag" to localeTag,
                            ),
                        )
                    }

                    override fun onPartialResults(partialResults: Bundle?) {
                        val matches = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val text = matches?.firstOrNull()?.trim().orEmpty()
                        if (text.isNotEmpty()) {
                            lastPartialText = text
                            emit(
                                mapOf(
                                    "type" to "partial",
                                    "text" to text,
                                    "localeTag" to localeTag,
                                ),
                            )
                        }
                    }

                    override fun onEvent(eventType: Int, params: Bundle?) {}
                })

                val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, localeTag)
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, localeTag)
                    putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                    putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
                    if (android.os.Build.VERSION.SDK_INT >= 33) {
                        putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, arrayListOf(
                            "grievance history", "my grievances", "complaint status",
                            "track complaint", "ticket ID", "ward number", "pothole",
                            "garbage collection", "water supply", "streetlight", "drainage",
                            "तक्रार", "तक्रारींची स्थिती", "शिकायत", "शिकायत की स्थिति"
                        ))
                    }
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1600L)
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1200L)
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 4500L)
                }
                sr.startListening(intent)
                result.success(true)
            } catch (exc: Exception) {
                isListening = false
                result.error("START_FAILED", exc.message ?: "Failed to start live speech recognizer.", null)
            }
        }
    }
}
