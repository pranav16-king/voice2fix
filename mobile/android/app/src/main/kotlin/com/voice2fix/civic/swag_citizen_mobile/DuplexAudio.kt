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
    private var paused = false

    init {
        channel.setMethodCallHandler { call, result ->
            try {
                when (call.method) {
                    "start", "startPlayback" -> { start(call.method == "start"); result.success(true) }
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
        if (!active) stop(notify = true, event = "lost")
    }

    private fun start(captureMic: Boolean) {
        check(!paused)
        // Tear down any lingering previous session cleanly before starting a new one.
        if (mic != null || track != null) stop(notify = false)
        if (captureMic) check(activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
        check(manager.mode != AudioManager.MODE_IN_CALL)
        val usageAttr = if (captureMic) AudioAttributes.USAGE_VOICE_COMMUNICATION else AudioAttributes.USAGE_MEDIA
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
            val stream = if (captureMic) AudioManager.STREAM_VOICE_CALL else AudioManager.STREAM_MUSIC
            manager.requestAudioFocus(focus, stream, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT) ==
                AudioManager.AUDIOFOCUS_REQUEST_GRANTED
        }
        check(hasFocus)
        previousMode = manager.mode
        previousSpeakerphone = manager.isSpeakerphoneOn
        if (captureMic) {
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
            val recBuf = maxOf(3200, AudioRecord.getMinBufferSize(rate, input, pcm) * 2)
            val recorder = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, rate, input, pcm, recBuf)
            mic = recorder
            val id = recorder.audioSessionId
            if (AcousticEchoCanceler.isAvailable()) runCatching { AcousticEchoCanceler.create(id) }.getOrNull()?.let(effects::add)
            if (NoiseSuppressor.isAvailable()) runCatching { NoiseSuppressor.create(id) }.getOrNull()?.let(effects::add)
            if (AutomaticGainControl.isAvailable()) runCatching { AutomaticGainControl.create(id) }.getOrNull()?.let(effects::add)
            effects.forEach { runCatching { it.enabled = true } }
            recorder.startRecording()
            check(recorder.recordingState == AudioRecord.RECORDSTATE_RECORDING)
            recorder
        } else null
        val trackBuf = maxOf(6400, AudioTrack.getMinBufferSize(rate, output, pcm) * 2)
        val outFormat = AudioFormat.Builder()
            .setSampleRate(rate)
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
        var prevRaw = 0.0
        var prevHp = 0.0
        var prevSign = false
        var noiseHpFloor = 24.0
        var smoothGain = 1.0
        val peakCeiling = 31000.0
        val targetRms = 2600.0
        while (session == current) {
            var filled = 0
            while (filled < samples.size && session == current) {
                val count = recorder.read(samples, filled, samples.size - filled, AudioRecord.READ_BLOCKING)
                if (count < 0) throw IllegalStateException("AudioRecord read error: $count")
                if (count == 0) {
                    Thread.sleep(2)
                    continue
                }
                filled += count
            }
            if (filled < samples.size || session != current) break

            var rawPower = 0.0
            var hpPower = 0.0
            var peak = 0.0
            var zeroCrossings = 0
            for (i in 0 until filled) {
                val x = samples[i].toDouble()
                rawPower += x * x
                val absX = if (x < 0.0) -x else x
                if (absX > peak) peak = absX
                // 1st-order DC-blocking high-pass (fc ~265 Hz at 16 kHz) suppresses fan/traffic rumble.
                val hp = 0.90 * (prevHp + x - prevRaw)
                prevRaw = x
                prevHp = hp
                hpPower += hp * hp
                val sign = hp >= 0.0
                if (i > 0 && sign != prevSign) zeroCrossings++
                prevSign = sign
            }
            val rawRms = sqrt(rawPower / filled)
            val hpRms = sqrt(hpPower / filled)
            val zcr = zeroCrossings.toDouble() / (filled - 1).coerceAtLeast(1)

            val threshold = (noiseHpFloor * 2.1).coerceIn(28.0, 320.0)
            // Spectral tilt (hpRms/rawRms >= 0.55) + ZCR cleanly rejects <200 Hz fan/hum rumble
            // while keeping quiet male/female speech (typically 0.74-0.86, ZCR 0.03-0.30).
            val hpRatio = if (rawRms > 1.0) hpRms / rawRms else 0.0
            val isVoice = hpRms > threshold && hpRatio >= 0.55 && zcr in 0.025..0.50
            if (!isVoice) {
                // Asymmetric noise floor: fall quickly on silence, rise slowly on steady noise.
                noiseHpFloor = if (hpRms < noiseHpFloor) {
                    noiseHpFloor * 0.85 + hpRms * 0.15
                } else {
                    noiseHpFloor * 0.992 + hpRms * 0.008
                }
                noiseHpFloor = noiseHpFloor.coerceIn(10.0, 260.0)
            }

            // Soft-knee adaptive makeup gain ONLY for detected speech (never amplifies noise).
            val targetGain = if (isVoice && rawRms in 20.0..2400.0) {
                (targetRms / rawRms.coerceAtLeast(60.0)).coerceIn(1.0, 5.5)
            } else {
                1.0
            }
            val alpha = if (targetGain < smoothGain) 0.35 else if (isVoice) 0.14 else 0.12
            smoothGain += (targetGain - smoothGain) * alpha
            val maxSafeGain = if (peak > 1.0) peakCeiling / peak else 1.0
            val frameGain = smoothGain.coerceAtMost(maxSafeGain).coerceAtLeast(1.0)

            var outPower = 0.0
            val bytes = ByteArray(filled * 2)
            for (i in 0 until filled) {
                val scaled = (samples[i].toDouble() * frameGain).toInt().coerceIn(-31000, 31000)
                outPower += scaled.toDouble() * scaled.toDouble()
                bytes[2 * i] = scaled.toByte()
                bytes[2 * i + 1] = (scaled shr 8).toByte()
            }
            val outRms = sqrt(outPower / filled)
            // Keep ~1.6 s pending headroom (80 x 20 ms) before dropping a frame under UI jank.
            if (pending.incrementAndGet() > 80) {
                pending.decrementAndGet()
                continue
            }
            main.post {
                pending.decrementAndGet()
                if (session == current) {
                    channel.invokeMethod(
                        "frame",
                        mapOf(
                            "pcm" to bytes,
                            "rms" to outRms,
                            "hpRms" to hpRms,
                            "zcr" to zcr,
                            "voice" to isVoice,
                            "gain" to frameGain,
                        )
                    )
                }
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
