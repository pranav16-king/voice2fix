package com.voice2fix.civic.swag_citizen_mobile

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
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
    private var automatic = false
    private var silenceMs = 1000L
    private var civicTerms = emptyList<String>()
    private val languages = arrayListOf("mr-IN", "hi-IN", "en-IN")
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
                automatic = call.argument<Boolean>("automatic") == true
                silenceMs = (call.argument<Int>("pauseMs") ?: 1000).coerceIn(700, 1500).toLong()
                civicTerms = call.argument<List<String>>("terms").orEmpty().take(50)
                val localeTag = call.argument<String>("localeTag")?.takeIf { it in languages } ?: "en-IN"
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

                    private var detected = localeTag

                    override fun onLanguageDetection(results: Bundle) {
                        if (Build.VERSION.SDK_INT >= 34 && automatic) {
                            results.getString(SpeechRecognizer.DETECTED_LANGUAGE)
                                ?.takeIf { it in languages }?.let { detected = it }
                        }
                    }

                    override fun onResults(results: Bundle?) {
                        isListening = false
                        val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
                        val scores = results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES)
                        val choices = matches.take(5).mapIndexedNotNull { i, text ->
                            val clean = text.trim()
                            if (clean.isEmpty()) null else clean to
                                scores?.getOrNull(i)?.takeIf { it in 0f..1f }?.toDouble()
                        }
                        // A missing score is not evidence against the recognizer's first choice.
                        val best = if (choices.firstOrNull()?.second != null)
                            choices.maxByOrNull { it.second ?: -1.0 } else choices.firstOrNull()
                        lastPartialText = ""
                        emit(mapOf("type" to "final", "text" to best?.first.orEmpty(),
                            "confidence" to best?.second, "localeTag" to detected,
                            "alternatives" to choices.map { it.first }))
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
                    putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
                    if (Build.VERSION.SDK_INT >= 33) {
                        val terms = (civicTerms + listOf("Nanded", "नांदेड", "पाणी", "बिजली", "सड़क",
                            "streetlight", "ward", "taluka", "drainage")).distinct().take(50)
                        putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, ArrayList(terms))
                    }
                    if (Build.VERSION.SDK_INT >= 34 && automatic) {
                        putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_DETECTION, true)
                        putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_SWITCH, RecognizerIntent.LANGUAGE_SWITCH_BALANCED)
                        putStringArrayListExtra(RecognizerIntent.EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES, languages)
                        putStringArrayListExtra(RecognizerIntent.EXTRA_LANGUAGE_SWITCH_ALLOWED_LANGUAGES, languages)
                    }
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, silenceMs)
                    putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, silenceMs * 3 / 4)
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
