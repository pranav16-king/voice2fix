import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import 'voice/audio/utterance_capture.dart';
import 'web_speech_helper.dart';

/// Live speech recognition event streamed from Android SpeechRecognizer.
@immutable
class LiveSpeechEvent {
  const LiveSpeechEvent({
    required this.type,
    this.text = '',
    this.partialText = '',
    this.rmsLevel = 0.2,
    this.errorCode,
    this.errorMessage,
    this.localeTag,
    this.confidence,
    this.alternatives = const [],
  });

  final String type;
  final String text;
  final String partialText;
  final double rmsLevel;
  final int? errorCode;
  final String? errorMessage;
  final String? localeTag;
  final double? confidence;
  final List<String> alternatives;

  factory LiveSpeechEvent.fromMap(Map<dynamic, dynamic> map) {
    return LiveSpeechEvent(
      type: (map['type'] ?? '').toString(),
      text: (map['text'] ?? '').toString().trim(),
      partialText: (map['partialText'] ?? '').toString().trim(),
      rmsLevel: (map['level'] is num)
          ? (map['level'] as num).toDouble().clamp(0.05, 1.0)
          : 0.2,
      errorCode: (map['code'] is num) ? (map['code'] as num).toInt() : null,
      errorMessage: map['message']?.toString(),
      localeTag: map['localeTag']?.toString(),
      confidence: (map['confidence'] as num?)?.toDouble(),
      alternatives: (map['alternatives'] as List<Object?>?)
              ?.whereType<String>()
              .take(5)
              .toList() ??
          const [],
    );
  }
}

/// Platform channel bridge to native Android `LiveSpeechBridge` (en-IN / hi-IN / mr-IN).
class LiveSpeechChannel {
  static const MethodChannel _method =
      MethodChannel('com.voice2fix.civic/speech');
  static const EventChannel _events =
      EventChannel('com.voice2fix.civic/speech_events');
  static const MethodChannel _duplexChannel =
      MethodChannel('com.voice2fix.civic/duplex');
  final WebSpeechBridge _webSpeech = WebSpeechBridge();
  void Function()? _onBargeIn;
  void Function(double level)? _onBargeInLevel;
  bool _duplexHandlerAttached = false;
  bool _bargeInActive = false;

  UtteranceCapture? _capture;
  void Function(Uint8List pcm)? _rawPcmSink;
  bool _captureSuppressed = false;
  Future<void>? _releasing;

  Future<bool> startUtteranceCapture({
    required int pauseMs,
    required void Function(double) onLevel,
    required void Function() onSpeechStart,
    required void Function(Uint8List) onUtterance,
    required void Function(String) onError,
    void Function(Uint8List pcm16Bytes)? onRawPcm,
  }) async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return false;
    await _releasing;
    if (_capture != null || _rawPcmSink != null || _bargeInActive) return false;
    _captureSuppressed = false;
    if (onRawPcm != null) {
      _rawPcmSink = onRawPcm;
      _capture = UtteranceCapture(
        pauseMs: pauseMs,
        onLevel: onLevel,
        onSpeechStart: () {},
        onUtterance: (_) {},
        onError: onError,
      );
    } else {
      _capture = UtteranceCapture(
        pauseMs: pauseMs, onLevel: onLevel, onSpeechStart: onSpeechStart,
        onUtterance: onUtterance, onError: onError,
      );
    }
    final activeCapture = _capture;
    _ensureDuplexHandler();
    try {
      await _duplexChannel.invokeMethod<void>('start', {
        'bargeIn': false, 'outputRate': 24000,
      });
      return identical(_capture, activeCapture);
    } on Exception {
      await stopUtteranceCapture();
      return false;
    }
  }

  Future<void> stopUtteranceCapture() async {
    if (_capture == null && _rawPcmSink == null) {
      await _releasing;
      return;
    }
    _capture?.reset();
    _capture = null;
    _rawPcmSink = null;
    _captureSuppressed = false;
    final release = _duplexChannel.invokeMethod<void>('stop').catchError((_) {});
    _releasing = release;
    await release;
    if (identical(_releasing, release)) _releasing = null;
  }

  void suppressCapture(bool value) {
    _captureSuppressed = value;
    _capture?.suppressed = value;
  }
  void setCapturePause(int pauseMs) => _capture?.pauseMs = pauseMs;

  void _ensureDuplexHandler() {
    if (_duplexHandlerAttached || kIsWeb) return;
    _duplexHandlerAttached = true;
    _duplexChannel.setMethodCallHandler((call) async {
      switch (call.method) {
        case 'frame':
          final sink = _rawPcmSink;
          if (sink != null) {
            if (_captureSuppressed) break;
            final frame = call.arguments;
            final pcm = frame is Map ? frame['pcm'] : null;
            final rms = frame is Map ? frame['rms'] : null;
            if (pcm is Uint8List && pcm.length == 640) {
              if (rms is num && rms.isFinite && rms >= 0) {
                _capture?.onLevel((rms.toDouble() / 4000).clamp(.05, 1.0));
              }
              sink(pcm);
            }
          } else {
            _capture?.accept(call.arguments);
          }
          break;
        case 'route':
        case 'lost':
          _capture?.onError(call.method);
          break;
        case 'barge_in':
          _bargeInActive = false;
          _onBargeIn?.call();
          break;
        case 'barge_in_level':
          final raw = call.arguments;
          if (raw is num) {
            _onBargeInLevel?.call(raw.toDouble().clamp(0.05, 1.0));
          }
          break;
        default:
          break;
      }
    });
  }

  /// Starts native Android hardware-AEC barge-in VAD monitor while TTS plays.
  /// Audio never touches disk or SpeechRecognizer (zero self-listening).
  Future<bool> startBargeInMonitor({
    required void Function() onBargeIn,
    void Function(double level)? onLevel,
  }) async {
    if (kIsWeb || _capture != null || _releasing != null) return false;
    _onBargeIn = onBargeIn;
    _onBargeInLevel = onLevel;
    _ensureDuplexHandler();
    try {
      final ok = await _duplexChannel.invokeMethod<bool>('startBargeInMonitor');
      _bargeInActive = ok == true;
      return _bargeInActive;
    } on MissingPluginException {
      _bargeInActive = false;
      return false;
    } catch (_) {
      _bargeInActive = false;
      return false;
    }
  }

  Future<void> stopBargeInMonitor() async {
    _onBargeIn = null;
    _onBargeInLevel = null;
    if (kIsWeb || !_bargeInActive) return;
    _bargeInActive = false;
    try {
      await _duplexChannel.invokeMethod<void>('stopBargeInMonitor');
    } catch (_) {}
  }

  void unlockAudioGesture() {
    if (kIsWeb) {
      _webSpeech.unlockAudioGesture();
    }
  }

  static String toSpeechLocaleTag(String languageCode) {
    switch (languageCode.trim().toLowerCase()) {
      case 'mr':
        return 'mr-IN';
      case 'hi':
        return 'hi-IN';
      default:
        return 'en-IN';
    }
  }

  Stream<LiveSpeechEvent> events() {
    if (kIsWeb) {
      return _webSpeech.events();
    }
    try {
      return _events.receiveBroadcastStream().map((dynamic raw) {
        if (raw is Map) {
          return LiveSpeechEvent.fromMap(raw);
        }
        return const LiveSpeechEvent(type: 'unknown');
      });
    } on MissingPluginException {
      return const Stream<LiveSpeechEvent>.empty();
    } catch (_) {
      return const Stream<LiveSpeechEvent>.empty();
    }
  }

  Future<bool> isAvailable() async {
    if (kIsWeb) {
      return _webSpeech.isSupported;
    }
    try {
      final res = await _method.invokeMethod<bool>('isAvailable');
      return res == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  Future<bool> startListening(
      {required String languageCode,
      String displayLanguage = 'en',
      int pauseMs = 1000,
      List<String> terms = const []}) async {
    if (kIsWeb) {
      return _webSpeech.startListening(languageCode: languageCode);
    }
    try {
      final localeTag = toSpeechLocaleTag(
          languageCode == 'auto' ? displayLanguage : languageCode);
      final res = await _method.invokeMethod<bool>(
        'startListening',
        <String, dynamic>{
          'localeTag': localeTag,
          'automatic': languageCode == 'auto',
          'pauseMs': pauseMs,
          'terms': terms
        },
      );
      return res == true;
    } on MissingPluginException {
      return false;
    } on PlatformException {
      return false;
    } catch (_) {
      return false;
    }
  }

  Future<String> stopListening() async {
    if (kIsWeb) {
      return _webSpeech.stopListening();
    }
    try {
      final res = await _method.invokeMethod<String>('stopListening');
      return (res ?? '').trim();
    } catch (_) {
      return '';
    }
  }

  Future<void> cancelListening() async {
    if (kIsWeb) {
      await _webSpeech.cancelListening();
      return;
    }
    try {
      await _method.invokeMethod<void>('cancelListening');
    } catch (_) {
      // Ignore on unsupported/test platforms.
    }
  }
}
