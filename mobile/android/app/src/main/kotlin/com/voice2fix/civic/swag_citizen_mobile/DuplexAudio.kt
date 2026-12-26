package com.voice2fix.civic.swag_citizen_mobile

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.media.*
import android.media.audiofx.*
import android.os.Build
import android.os.Handler
import android.os.Looper
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodChannel
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread
import kotlin.math.sqrt

/** One foreground duplex session. Audio never touches disk. */
@Suppress("DEPRECATION")
class DuplexAudio(private val activity: Activity, messenger: BinaryMessenger) {
    private val channel = MethodChannel(messenger, "com.voice2fix.civic/duplex")
    private val manager = activity.getSystemService(AudioManager::class.java)
    private val main = Handler(Looper.getMainLooper())
    private val effects = mutableListOf<AudioEffect>()
    private var mic: AudioRecord? = null
    private var track: AudioTrack? = null
    private var previousMode = AudioManager.MODE_NORMAL
    private var previousSpeakerphone = false
    private var hasFocus = false
    private var focusRequest: AudioFocusRequest? = null
    private val focus = AudioManager.OnAudioFocusChangeListener {
        if (it < 0) main.post { stop(notify = true, event = "lost") }
    }
    private fun isExternalRoute(device: AudioDeviceInfo): Boolean = when (device.type) {
        AudioDeviceInfo.TYPE_WIRED_HEADSET,
        AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
        AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
        AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,
        AudioDeviceInfo.TYPE_USB_HEADSET,
        AudioDeviceInfo.TYPE_USB_DEVICE,
        AudioDeviceInfo.TYPE_HEARING_AID -> true
        else -> Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
            (device.type == AudioDeviceInfo.TYPE_BLE_HEADSET ||
                device.type == AudioDeviceInfo.TYPE_BLE_SPEAKER)
    }
    private val routes = object : AudioDeviceCallback() {
        var armedAtMs = 0L
        override fun onAudioDevicesAdded(devices: Array<out AudioDeviceInfo>) {
            if (System.currentTimeMillis() >= armedAtMs && devices.any(::isExternalRoute)) {
                main.post { if (mic != null || track != null) stop(notify = true, event = "route") }
            }
        }
        override fun onAudioDevicesRemoved(devices: Array<out AudioDeviceInfo>) {
            if (System.currentTimeMillis() >= armedAtMs && devices.any(::isExternalRoute)) {
                main.post { if (mic != null || track != null) stop(notify = true, event = "route") }
            }
        }
    }
    private data class Packet(val epoch: Int, val id: Int, val pcm: ByteArray?)
    private val queue = ArrayBlockingQueue<Packet>(192)
    private val pending = AtomicInteger()
    @Volatile private var epoch = 0
    @Volatile private var session = 0
    @Volatile private var bargeInSession = 0
    private var bargeInMic: AudioRecord? = null
    private val bargeInEffects = mutableListOf<AudioEffect>()
    private var paused = false

    init {
        channel.setMethodCallHandler { call, result ->
            try {
                when (call.method) {
                    "start", "startPlayback" -> { start(call.method == "start", call.argument<Boolean>("bargeIn") ?: true,
                            call.argument<Int>("outputRate") ?: 16000)
                        result.success(true) }
                    "startBargeInMonitor" -> {
                        val ok = startBargeInMonitor()
                        result.success(ok)
                    }
                    "stopBargeInMonitor" -> {
                        stopBargeInMonitor()
                        result.success(null)
                    }
                    "stop" -> { stop(); result.success(null) }
                    "flush" -> { flush(); result.success(null) }
                    "play", "end" -> {
                        val packet = Packet(epoch, call.argument<Int>("id")!!, call.argument<ByteArray>("pcm"))
                        if (track == null || !queue.offer(packet)) {
                            flush()
                            result.error("backpressure", null, null)
                        } else result.success(null)
                    }
                    else -> result.notImplemented()
                }
            } catch (_: Exception) {
                stop()
                result.error("audio_unavailable", null, null)
            }
        }
    }

    fun foreground(active: Boolean) {
        paused = !active
        if (!active) {
            stopBargeInMonitor()
            stop(notify = true, event = "lost")
        }
    }

    /**
     * Lightweight hardware-AEC voice-activity monitor that runs alongside
     * flutter_tts playback WITHOUT sending speaker audio to SpeechRecognizer.
     * Emits "barge_in" when sustained citizen speech rises clearly above the
     * adaptive speaker-bleed floor for >= 180 ms (9 consecutive 20 ms frames).
     */
    private fun startBargeInMonitor(): Boolean {
        stopBargeInMonitor()
        if (paused || mic != null) return false
        if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            return false
        }
        if (manager.mode == AudioManager.MODE_IN_CALL) return false
        return try {
            val rate = 16000
            val pcm = AudioFormat.ENCODING_PCM_16BIT
            val input = AudioFormat.CHANNEL_IN_MONO
            val recBuf = maxOf(6400, AudioRecord.getMinBufferSize(rate, input, pcm) * 2)
            val recorder = AudioRecord(
                MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                rate,
                input,
                pcm,
                recBuf,
            )
            if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                runCatching { recorder.release() }
                return false
            }
            val id = recorder.audioSessionId
            if (AcousticEchoCanceler.isAvailable()) {
                runCatching { AcousticEchoCanceler.create(id) }.getOrNull()?.let { eff ->
                    runCatching { eff.enabled = true }
                    bargeInEffects.add(eff)
                }
            }
            if (NoiseSuppressor.isAvailable()) {
                runCatching { NoiseSuppressor.create(id) }.getOrNull()?.let { eff ->
                    runCatching { eff.enabled = true }
                    bargeInEffects.add(eff)
                }
            }
            if (AutomaticGainControl.isAvailable()) {
                runCatching { AutomaticGainControl.create(id) }.getOrNull()?.let { eff ->
                    runCatching { eff.enabled = true }
                    bargeInEffects.add(eff)
                }
            }
            recorder.startRecording()
            if (recorder.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
                bargeInEffects.forEach { runCatching { it.release() } }
                bargeInEffects.clear()
                runCatching { recorder.release() }
                return false
            }
            bargeInMic = recorder
            val current = ++bargeInSession
            thread(isDaemon = true) {
                val samples = ShortArray(320) // 20 ms at 16 kHz
                var floorRms = 420.0
                var warmupFrames = 0
                var consecutiveHits = 0
                var levelTick = 0
                var triggered = false
                try {
                    while (bargeInSession == current && !triggered) {
                        val n = recorder.read(samples, 0, samples.size, AudioRecord.READ_BLOCKING)
                        if (n <= 0) {
                            Thread.sleep(5)
                            continue
                        }
                        var sum = 0.0
                        for (i in 0 until n) {
                            val v = samples[i].toDouble()
                            sum += v * v
                        }
                        val rms = sqrt(sum / n)
                        warmupFrames++
                        if (warmupFrames <= 15) {
                            // First ~300 ms: learn ambient + TTS speaker bleed baseline.
                            floorRms = 0.80 * floorRms + 0.20 * rms
                        } else {
                            val threshold = maxOf(floorRms * 2.8, 1250.0)
                            if (rms >= threshold) {
                                consecutiveHits++
                                if (consecutiveHits >= 9) {
                                    triggered = true
                                    main.post {
                                        if (bargeInSession == current) {
                                            stopBargeInMonitor()
                                            channel.invokeMethod(
                                                "barge_in",
                                                mapOf("rms" to rms, "floor" to floorRms),
                                            )
                                        }
                                    }
                                }
                            } else {
                                consecutiveHits = (consecutiveHits - 1).coerceAtLeast(0)
                                // Track slow drift in steady speaker/room noise only when idle.
                                floorRms = 0.96 * floorRms + 0.04 * rms
                            }
                        }
                        if (++levelTick % 5 == 0) {
                            val norm = ((rms - 100.0) / 3500.0).coerceIn(0.05, 1.0)
                            main.post {
                                if (bargeInSession == current) {
                                    channel.invokeMethod("barge_in_level", norm)
                                }
                            }
                        }
                    }
                } catch (_: Exception) {
                    main.post {
                        if (bargeInSession == current) stopBargeInMonitor()
                    }
                }
            }
            true
        } catch (_: Exception) {
            stopBargeInMonitor()
            false
        }
    }

    private fun stopBargeInMonitor() {
        bargeInSession++
        runCatching { bargeInMic?.stop() }
        bargeInEffects.forEach { runCatching { it.release() } }
        bargeInEffects.clear()
        runCatching { bargeInMic?.release() }
        bargeInMic = null
    }

    private fun start(captureMic: Boolean, allowInterrupt: Boolean, outputRate: Int) {
        require(outputRate == 16000 || outputRate == 24000)
        val bargeIn = captureMic && allowInterrupt
        check(!paused)
        // Tear down any lingering previous session cleanly before starting a new one.
        if (mic != null || track != null) stop(notify = false)
        if (captureMic) check(activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
        check(manager.mode != AudioManager.MODE_IN_CALL)
        val usageAttr = if (bargeIn) AudioAttributes.USAGE_VOICE_COMMUNICATION else AudioAttributes.USAGE_MEDIA
        val attrs = AudioAttributes.Builder()
            .setUsage(usageAttr)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
            .build()
        hasFocus = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val req = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(attrs)
                .setOnAudioFocusChangeListener(focus, main)
                .build()
            focusRequest = req
            manager.requestAudioFocus(req) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED
        } else {
            val stream = if (bargeIn) AudioManager.STREAM_VOICE_CALL else AudioManager.STREAM_MUSIC
            manager.requestAudioFocus(focus, stream, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT) ==
                AudioManager.AUDIOFOCUS_REQUEST_GRANTED
        }
        check(hasFocus)
        previousMode = manager.mode
        previousSpeakerphone = manager.isSpeakerphoneOn
        if (bargeIn) {
            manager.mode = AudioManager.MODE_IN_COMMUNICATION
            // Default to loudspeaker when no wired/USB/Bluetooth headset is attached
            // so cloud voice replies are clearly audible instead of routed to earpiece.
            val hasExternal = manager.getDevices(AudioManager.GET_DEVICES_OUTPUTS).any(::isExternalRoute)
            if (!hasExternal) {
                var routed = false
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    val speaker = manager.availableCommunicationDevices
                        .firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
                    if (speaker != null) {
                        routed = runCatching { manager.setCommunicationDevice(speaker) }.getOrDefault(false)
                    }
                }
                if (!routed) {
                    runCatching { manager.isSpeakerphoneOn = true }
                }
            }
        }
        val rate = 16000
        val pcm = AudioFormat.ENCODING_PCM_16BIT
        val input = AudioFormat.CHANNEL_IN_MONO
        val output = AudioFormat.CHANNEL_OUT_MONO
        val recorder = if (captureMic) {
            val recBuf = maxOf(6400, AudioRecord.getMinBufferSize(rate, input, pcm) * 2)
            val source = if (bargeIn) MediaRecorder.AudioSource.VOICE_COMMUNICATION
                else MediaRecorder.AudioSource.VOICE_RECOGNITION
            val recorder = AudioRecord(source, rate, input, pcm, recBuf)
            mic = recorder
            val id = recorder.audioSessionId
            if (bargeIn && AcousticEchoCanceler.isAvailable()) runCatching { AcousticEchoCanceler.create(id) }.getOrNull()?.let(effects::add)
            if (NoiseSuppressor.isAvailable()) runCatching { NoiseSuppressor.create(id) }.getOrNull()?.let(effects::add)
            if (AutomaticGainControl.isAvailable()) runCatching { AutomaticGainControl.create(id) }.getOrNull()?.let(effects::add)
            effects.forEach { effect ->
                runCatching {
                    effect.enabled = when (effect) {
                        is AcousticEchoCanceler -> bargeIn
                        is NoiseSuppressor -> true
                        is AutomaticGainControl -> true
                        else -> false
                    }
                }
            }
            recorder.startRecording()
            check(recorder.recordingState == AudioRecord.RECORDSTATE_RECORDING)
            recorder
        } else null
        val trackBuf = maxOf(6400, AudioTrack.getMinBufferSize(outputRate, output, pcm) * 2)
        val outFormat = AudioFormat.Builder()
            .setSampleRate(outputRate)
            .setEncoding(pcm)
            .setChannelMask(output)
            .build()
        val player = AudioTrack.Builder()
            .setAudioAttributes(attrs)
            .setAudioFormat(outFormat)
            .setBufferSizeInBytes(trackBuf)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()
        track = player
        check(player.state == AudioTrack.STATE_INITIALIZED)
        runCatching { player.setVolume(AudioTrack.getMaxVolume()) }
        routes.armedAtMs = System.currentTimeMillis() + 1200L
        manager.registerAudioDeviceCallback(routes, main)
        val current = ++session
        if (recorder != null) worker(current) { capture(recorder, current) }
        worker(current) { playback(player, current) }
    }

    private fun worker(current: Int, work: () -> Unit) = thread(isDaemon = true) {
        try { work() } catch (_: Exception) {
            main.post { if (current == session) stop(notify = true, event = "lost") }
        }
    }

    private fun capture(recorder: AudioRecord, current: Int) {
        // 320 samples = 20 ms at 16 kHz mono PCM16 (halves framing latency vs 40 ms).
        val samples = ShortArray(320)
        while (session == current) {
            var filled = 0
            while (filled < samples.size && session == current) {
                val read = recorder.read(samples, filled, samples.size - filled, AudioRecord.READ_BLOCKING)
                check(read >= 0)
                if (read == 0) Thread.sleep(2)
                filled += read
            }
            if (session != current) return
            val bytes = ByteArray(samples.size * 2)
            var sum = 0.0
            for (i in samples.indices) {
                val raw = samples[i].toInt()
                bytes[i * 2] = raw.toByte()
                bytes[i * 2 + 1] = (raw shr 8).toByte()
                sum += raw.toDouble() * raw
            }
            // Metering affects only the waveform. Always forward the original PCM.
            val rms = sqrt(sum / samples.size)
            if (pending.incrementAndGet() > 24) {
                pending.decrementAndGet()
                error("audio backpressure")
            }
            main.post {
                pending.decrementAndGet()
                if (session == current) channel.invokeMethod("frame", mapOf("pcm" to bytes, "rms" to rms))
            }
        }
    }

    private fun playback(player: AudioTrack, current: Int) {
        var written = 0L
        var startHead = player.playbackHeadPosition.toLong() and 0xFFFFFFFFL
        var lastEpoch = epoch
        while (session == current) {
            val packet = queue.poll(100, java.util.concurrent.TimeUnit.MILLISECONDS) ?: continue
            if (session != current || packet.epoch != epoch) continue
            if (lastEpoch != epoch) {
                written = 0L
                startHead = player.playbackHeadPosition.toLong() and 0xFFFFFFFFL
                lastEpoch = epoch
            }
            val data = packet.pcm
            if (data == null) {
                var lastPlayed = -1L
                var stalledMs = 0
                var waitedMs = 0
                while (session == current && packet.epoch == epoch && waitedMs < 15_000) {
                    val played = ((player.playbackHeadPosition.toLong() and 0xFFFFFFFFL) - startHead)
                        .coerceAtLeast(0L)
                    if (played >= written) break
                    if (played == lastPlayed) {
                        stalledMs += 10
                        if (stalledMs >= 1200 && written > 0L) break
                    } else {
                        lastPlayed = played
                        stalledMs = 0
                    }
                    Thread.sleep(10)
                    waitedMs += 10
                }
                main.post {
                    if (current == session && packet.epoch == epoch) channel.invokeMethod("drained", packet.id)
                }
            } else {
                var offset = 0
                while (session == current && packet.epoch == epoch && offset < data.size) {
                    val n = synchronized(player) {
                        if (packet.epoch != epoch || current != session) return@synchronized 0
                        if (player.playState != AudioTrack.PLAYSTATE_PLAYING) player.play()
                        player.write(data, offset, data.size - offset, AudioTrack.WRITE_NON_BLOCKING)
                    }
                    check(n >= 0)
                    written += n / 2
                    offset += n
                    if (n == 0) Thread.sleep(5)
                }
            }
        }
    }

    private fun flush() {
        epoch++
        queue.clear()
        track?.let { player ->
            synchronized(player) {
                runCatching { player.pause() }
                runCatching { player.flush() }
                runCatching { player.stop() }
            }
        }
    }

    fun stop(notify: Boolean = false, event: String = "lost") {
        val active = mic != null || track != null
        session++
        runCatching { flush() }
        runCatching { manager.unregisterAudioDeviceCallback(routes) }
        runCatching { mic?.stop() }
        effects.forEach { runCatching { it.release() } }
        effects.clear()
        mic?.release()
        mic = null
        track?.release()
        track = null
        if (hasFocus) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                runCatching { manager.clearCommunicationDevice() }
            }
            runCatching { manager.isSpeakerphoneOn = previousSpeakerphone }
            runCatching { manager.mode = previousMode }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                focusRequest?.let { runCatching { manager.abandonAudioFocusRequest(it) } }
                focusRequest = null
            } else {
                manager.abandonAudioFocus(focus)
            }
            hasFocus = false
        }
        if (active && notify) channel.invokeMethod(event, null)
    }
}
