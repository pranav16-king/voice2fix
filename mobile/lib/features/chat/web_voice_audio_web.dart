import 'dart:async';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:web/web.dart' as web;

const int _targetSampleRate = 16000;
const int _maxPreRollSamples = 5760; // 360 ms at 16 kHz
const int _minSpeechSamples = 5600; // 350 ms at 16 kHz
const int _maxUtteranceSamples = _targetSampleRate * 24; // leave room below the 25s REST limit
const double _targetSpeechRms = 0.08; // ~-22 dBFS comfortable STT level
const double _peakCeiling = 0.946; // ±31000 in Int16 — zero clipping

web.HTMLAudioElement? _activeAudio;
String? _activeAudioUrl;
Completer<bool>? _activeAudioDone;

JSObject? _mediaStream;
JSObject? _audioCtx;
JSObject? _sourceNode;
JSObject? _processorNode;
JSObject? _gainNode;

int _pauseMs = 2000;
bool _suppressed = false;
bool _micActive = false;
bool _inSpeech = false;
double _noiseFloor = 0.006;
double _smoothGain = 1.0;
double _prevRaw = 0.0;
double _prevHp = 0.0;
bool _prevSign = false;
int _onsetStreak = 0;
int _speechSamples = 0;
int _silenceSamples = 0;
DateTime _lastLevelAt = DateTime.fromMillisecondsSinceEpoch(0);
final List<int> _preRoll = <int>[];
final List<int> _utterance = <int>[];

bool isWebVoiceMicSupported() {
  try {
    final nav = web.window.navigator as JSObject;
    final media = nav['mediaDevices'] as JSObject?;
    final getUserMedia = media?['getUserMedia'];
    final hasAudioCtx = globalContext['AudioContext'] != null ||
        globalContext['webkitAudioContext'] != null;
    return media != null &&
        getUserMedia != null &&
        getUserMedia.isA<JSFunction>() &&
        hasAudioCtx;
  } catch (_) {
    return false;
  }
}

void _finishAudio(bool ok) {
  final url = _activeAudioUrl;
  final el = _activeAudio;
  final done = _activeAudioDone;
  _activeAudioUrl = null;
  _activeAudio = null;
  _activeAudioDone = null;
  if (el != null) {
    try {
      el.pause();
      el.src = '';
    } catch (_) {}
  }
  if (url != null) {
    try {
      web.URL.revokeObjectURL(url);
    } catch (_) {}
  }
  if (done != null && !done.isCompleted) {
    done.complete(ok);
  }
}

Future<bool> playWebVoiceWav(Uint8List wavBytes) async {
  await stopWebVoiceWav();
  if (wavBytes.isEmpty) return false;
  try {
    final blob = web.Blob(
      <JSAny>[wavBytes.toJS].toJS,
      web.BlobPropertyBag(type: 'audio/wav'),
    );
    final url = web.URL.createObjectURL(blob);
    final audio = web.HTMLAudioElement();
    final done = Completer<bool>();
    _activeAudioUrl = url;
    _activeAudio = audio;
    _activeAudioDone = done;

    final elObj = audio as JSObject;
    elObj['onended'] = (() {
      if (identical(_activeAudio, audio)) _finishAudio(true);
    }).toJS;
    elObj['onerror'] = (() {
      if (identical(_activeAudio, audio)) _finishAudio(false);
    }).toJS;
    audio.src = url;
    audio.load();
    await audio.play().toDart;
    return await done.future.timeout(
      const Duration(seconds: 45),
      onTimeout: () {
        if (identical(_activeAudio, audio)) _finishAudio(true);
        return true;
      },
    );
  } catch (_) {
    _finishAudio(false);
    return false;
  }
}

Future<void> stopWebVoiceWav() async {
  _finishAudio(false);
}

void setWebVoicePauseMs(int pauseMs) {
  _pauseMs = pauseMs.clamp(600, 3500);
}

void setWebVoiceMicSuppressed(bool suppressed) {
  _suppressed = suppressed;
  if (suppressed && !_inSpeech) {
    _preRoll.clear();
  }
}

Uint8List _encodePcm16Wav(List<int> samples, int sampleRate) {
  final byteLen = samples.length * 2;
  final out = Uint8List(44 + byteLen);
  final bd = ByteData.view(out.buffer);
  void writeAscii(int offset, String s) {
    for (var i = 0; i < s.length; i++) {
      out[offset + i] = s.codeUnitAt(i);
    }
  }

  writeAscii(0, 'RIFF');
  bd.setUint32(4, 36 + byteLen, Endian.little);
  writeAscii(8, 'WAVE');
  writeAscii(12, 'fmt ');
  bd.setUint32(16, 16, Endian.little); // PCM header size
  bd.setUint16(20, 1, Endian.little); // linear PCM
  bd.setUint16(22, 1, Endian.little); // mono
  bd.setUint32(24, sampleRate, Endian.little);
  bd.setUint32(28, sampleRate * 2, Endian.little); // byte rate
  bd.setUint16(32, 2, Endian.little); // block align
  bd.setUint16(34, 16, Endian.little); // bits per sample
  writeAscii(36, 'data');
  bd.setUint32(40, byteLen, Endian.little);
  for (var i = 0; i < samples.length; i++) {
    bd.setInt16(44 + i * 2, samples[i], Endian.little);
  }
  return out;
}

List<int> _downsampleTo16k(Float32List input, double inputRate, double gain) {
  if (input.isEmpty) return const <int>[];
  final effGain = gain.clamp(1.0, 5.0);
  if ((inputRate - _targetSampleRate).abs() < 100) {
    return List<int>.generate(
      input.length,
      (i) => ((input[i] * effGain).clamp(-_peakCeiling, _peakCeiling) * 32767.0)
          .round()
          .clamp(-31000, 31000),
      growable: false,
    );
  }
  final ratio = inputRate / _targetSampleRate;
  final outLen = (input.length / ratio).floor();
  if (outLen <= 0) return const <int>[];
  final out = List<int>.filled(outLen, 0, growable: false);
  for (var i = 0; i < outLen; i++) {
    final start = (i * ratio).floor();
    var end = ((i + 1) * ratio).floor();
    if (end <= start) end = start + 1;
    if (end > input.length) end = input.length;
    var sum = 0.0;
    for (var j = start; j < end; j++) {
      sum += input[j];
    }
    final avg = (sum / (end - start)) * effGain;
    out[i] = (avg.clamp(-_peakCeiling, _peakCeiling) * 32767.0)
        .round()
        .clamp(-31000, 31000);
  }
  return out;
}

void _flushUtterance(void Function(Uint8List wavBytes) onUtterance) {
  final captured = _utterance.length >= _minSpeechSamples && _speechSamples >= 3200
      ? List<int>.from(_utterance, growable: false)
      : null;
  _utterance.clear();
  _preRoll.clear();
  _inSpeech = false;
  _speechSamples = 0;
  _silenceSamples = 0;
  if (captured != null) {
    onUtterance(_encodePcm16Wav(captured, _targetSampleRate));
  }
}

Future<bool> startWebVoiceMic({
  required int pauseMs,
  required void Function(double level) onLevel,
  required void Function() onSpeechStart,
  required void Function(Uint8List wavBytes) onUtterance,
  required void Function(String code) onError,
  void Function(Uint8List pcm16Bytes)? onRawPcm,
}) async {
  await stopWebVoiceMic();
  if (!isWebVoiceMicSupported()) return false;
  _pauseMs = pauseMs.clamp(600, 3500);
  _suppressed = false;
  _inSpeech = false;
  _noiseFloor = 0.006;
  _smoothGain = 1.0;
  _prevRaw = 0.0;
  _prevHp = 0.0;
  _prevSign = false;
  _onsetStreak = 0;
  _speechSamples = 0;
  _silenceSamples = 0;
  _preRoll.clear();
  _utterance.clear();

  try {
    final audioConstraints = JSObject();
    audioConstraints['echoCancellation'] = true.toJS;
    audioConstraints['noiseSuppression'] = true.toJS;
    audioConstraints['autoGainControl'] = true.toJS;
    audioConstraints['channelCount'] = 1.toJS;
    audioConstraints['sampleRate'] = _targetSampleRate.toJS;

    final constraints = JSObject();
    constraints['audio'] = audioConstraints;
    constraints['video'] = false.toJS;

    final nav = web.window.navigator as JSObject;
    final media = nav['mediaDevices'] as JSObject;
    final streamPromise =
        media.callMethod<JSPromise<JSObject>>('getUserMedia'.toJS, constraints);
    final stream = await streamPromise.toDart;

    final ctxCtorAny = globalContext['AudioContext'] ??
        globalContext['webkitAudioContext'];
    if (ctxCtorAny == null || !ctxCtorAny.isA<JSFunction>()) {
      _stopTracks(stream);
      return false;
    }
    final ctx = (ctxCtorAny as JSFunction).callAsConstructor<JSObject>();
    try {
      await ctx.callMethod<JSPromise<JSAny?>>('resume'.toJS).toDart;
    } catch (_) {}

    final source =
        ctx.callMethod<JSObject>('createMediaStreamSource'.toJS, stream);
    // 1024 samples (~21 ms at 48 kHz) cuts local speech detection & barge-in
    // latency by ~4x compared with 4096 samples (~85 ms).
    final processor = ctx.callMethod<JSObject>(
      'createScriptProcessor'.toJS,
      1024.toJS,
      1.toJS,
      1.toJS,
    );
    // Route through a zero-gain node so captured mic audio is never echoed to speakers.
    final muteGain = ctx.callMethod<JSObject>('createGain'.toJS);
    final gainParam = muteGain['gain'] as JSObject;
    gainParam['value'] = 0.0.toJS;

    final sampleRateAny = ctx['sampleRate'];
    final inputRate = (sampleRateAny != null && sampleRateAny.isA<JSNumber>())
        ? (sampleRateAny as JSNumber).toDartDouble
        : 48000.0;
    final hpAlpha = math.exp(-2.0 * math.pi * 260.0 / math.max(8000.0, inputRate));

    processor['onaudioprocess'] = ((JSAny? evAny) {
      if (!_micActive || evAny == null) return;
      final ev = evAny as JSObject;
      final inputBuf = ev['inputBuffer'] as JSObject?;
      if (inputBuf == null) return;
      final jsData = inputBuf.callMethod<JSFloat32Array>(
        'getChannelData'.toJS,
        0.toJS,
      );
      final floatSamples = jsData.toDart;
      var rawPower = 0.0;
      var hpPower = 0.0;
      var peak = 0.0;
      var zc = 0;
      for (var i = 0; i < floatSamples.length; i++) {
        final v = floatSamples[i];
        rawPower += v * v;
        final absV = v < 0 ? -v : v;
        if (absV > peak) peak = absV;
        // 1st-order DC-blocking high-pass (fc ~260 Hz) reduces fan/hum rumble before VAD scoring.
        final hp = hpAlpha * (_prevHp + v - _prevRaw);
        _prevRaw = v;
        _prevHp = hp;
        hpPower += hp * hp;
        final sign = hp >= 0.0;
        if (i > 0 && sign != _prevSign) zc++;
        _prevSign = sign;
      }
      final n = math.max(1, floatSamples.length);
      final rms = math.sqrt(rawPower / n);
      final hpRms = math.sqrt(hpPower / n);
      final zcr = (zc / math.max(1, floatSamples.length - 1)) *
          (inputRate / _targetSampleRate);
      final hpRatio = rms > 0.0001 ? hpRms / rms : 0.0;

      final threshold = (_noiseFloor * 2.05).clamp(0.008, 0.11);
      final bandOk = (hpRatio >= 0.55 && zcr >= 0.025 && zcr <= 0.50) ||
          (hpRatio >= 0.45 && hpRms > threshold * 4.0);
      final isVoice = hpRms > threshold && bandOk;

      // Soft-knee adaptive gain ONLY during active voice (prevents amplifying noise).
      final targetGain = (isVoice && rms >= 0.002 && rms < 0.075)
          ? (_targetSpeechRms / math.max(rms, 0.012)).clamp(1.0, 4.5)
          : 1.0;
      final alpha =
          targetGain < _smoothGain ? 0.35 : (isVoice ? 0.14 : 0.12);
      _smoothGain += (targetGain - _smoothGain) * alpha;
      final maxSafeGain = peak > 0.001 ? _peakCeiling / peak : 1.0;
      final frameGain = math.max(1.0, math.min(_smoothGain, maxSafeGain));

      final now = DateTime.now();
      if (now.difference(_lastLevelAt).inMilliseconds >= 100) {
        _lastLevelAt = now;
        onLevel(((rms * frameGain) * 8.0).clamp(0.05, 1.0));
      }

      if (_suppressed) {
        return;
      }

      final pcm16 = _downsampleTo16k(floatSamples, inputRate, frameGain);
      if (pcm16.isEmpty) return;
      if (onRawPcm != null) {
        final rawBytes = Uint8List(pcm16.length * 2);
        final bd = ByteData.view(rawBytes.buffer);
        for (var i = 0; i < pcm16.length; i++) {
          bd.setInt16(i * 2, pcm16[i], Endian.little);
        }
        onRawPcm(rawBytes);
        return;
      }

      if (!_inSpeech) {
        if (!isVoice) {
          _onsetStreak = 0;
          _noiseFloor = hpRms < _noiseFloor
              ? (_noiseFloor * 0.85 + hpRms * 0.15).clamp(0.002, 0.08)
              : (_noiseFloor * 0.99 + hpRms * 0.01).clamp(0.002, 0.08);
        } else {
          _onsetStreak++;
        }
        _preRoll.addAll(pcm16);
        if (_preRoll.length > _maxPreRollSamples) {
          _preRoll.removeRange(0, _preRoll.length - _maxPreRollSamples);
        }
        if (isVoice && (hpRms >= threshold * 1.4 || _onsetStreak >= 2)) {
          _inSpeech = true;
          _onsetStreak = 0;
          _speechSamples = pcm16.length;
          _silenceSamples = 0;
          _utterance.addAll(_preRoll);
          _preRoll.clear();
          onSpeechStart();
        }
      } else {
        _utterance.addAll(pcm16);
        if (isVoice) {
          _speechSamples += pcm16.length;
          _silenceSamples = 0;
        } else {
          _silenceSamples += pcm16.length;
        }
        final requiredSilenceSamples =
            (_pauseMs * _targetSampleRate / 1000).round();
        if (_silenceSamples >= requiredSilenceSamples) {
          _flushUtterance(onUtterance);
        } else if (_utterance.length >= _maxUtteranceSamples) {
          _utterance.clear();
          _inSpeech = false;
          onError('turn_too_long');
        }
      }
    }).toJS;

    source.callMethod<JSAny?>('connect'.toJS, processor);
    processor.callMethod<JSAny?>('connect'.toJS, muteGain);
    final dest = ctx['destination'] as JSObject;
    muteGain.callMethod<JSAny?>('connect'.toJS, dest);

    _mediaStream = stream;
    _audioCtx = ctx;
    _sourceNode = source;
    _processorNode = processor;
    _gainNode = muteGain;
    _micActive = true;
    return true;
  } catch (err) {
    final msg = err.toString().toLowerCase();
    if (msg.contains('notallowed') ||
        msg.contains('permission') ||
        msg.contains('denied')) {
      onError('not-allowed');
    } else {
      onError('unavailable');
    }
    await stopWebVoiceMic();
    return false;
  }
}

void _stopTracks(JSObject stream) {
  try {
    final tracks = stream.callMethod<JSArray<JSObject>>('getTracks'.toJS).toDart;
    for (final track in tracks) {
      try {
        track.callMethod<JSAny?>('stop'.toJS);
      } catch (_) {}
    }
  } catch (_) {}
}

Future<void> stopWebVoiceMic() async {
  _micActive = false;
  _inSpeech = false;
  _suppressed = false;
  _preRoll.clear();
  _utterance.clear();
  _speechSamples = 0;
  _silenceSamples = 0;

  final proc = _processorNode;
  final src = _sourceNode;
  final gain = _gainNode;
  final ctx = _audioCtx;
  final stream = _mediaStream;
  _processorNode = null;
  _sourceNode = null;
  _gainNode = null;
  _audioCtx = null;
  _mediaStream = null;

  if (proc != null) {
    try {
      proc['onaudioprocess'] = null;
      proc.callMethod<JSAny?>('disconnect'.toJS);
    } catch (_) {}
  }
  if (src != null) {
    try {
      src.callMethod<JSAny?>('disconnect'.toJS);
    } catch (_) {}
  }
  if (gain != null) {
    try {
      gain.callMethod<JSAny?>('disconnect'.toJS);
    } catch (_) {}
  }
  if (stream != null) {
    _stopTracks(stream);
  }
  if (ctx != null) {
    try {
      ctx.callMethod<JSAny?>('close'.toJS);
    } catch (_) {}
  }
}
