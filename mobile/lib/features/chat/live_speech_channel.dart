import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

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
  });

  final String type;
  final String text;
  final String partialText;
  final double rmsLevel;
  final int? errorCode;
  final String? errorMessage;
  final String? localeTag;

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
    );
  }
}

/// Platform channel bridge to native Android `LiveSpeechBridge` (en-IN / hi-IN / mr-IN).
class LiveSpeechChannel {
  static const MethodChannel _method =
      MethodChannel('com.voice2fix.civic/speech');
  static const EventChannel _events =
      EventChannel('com.voice2fix.civic/speech_events');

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
    try {
      final res = await _method.invokeMethod<bool>('isAvailable');
      return res == true;
    } on MissingPluginException {
      return false;
    } catch (_) {
      return false;
    }
  }

  Future<bool> startListening({required String languageCode}) async {
    try {
      final localeTag = toSpeechLocaleTag(languageCode);
      final res = await _method.invokeMethod<bool>(
        'startListening',
        <String, dynamic>{'localeTag': localeTag},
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
    try {
      final res = await _method.invokeMethod<String>('stopListening');
      return (res ?? '').trim();
    } catch (_) {
      return '';
    }
  }

  Future<void> cancelListening() async {
    try {
      await _method.invokeMethod<void>('cancelListening');
    } catch (_) {
      // Ignore on unsupported/test platforms.
    }
  }
}
