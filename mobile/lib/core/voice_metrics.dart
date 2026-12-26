import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:sentry/sentry.dart';

/// Reporting is off in builds without an operator-supplied DSN.
/// Keep messages, request bodies, account data and utterances out of events.
abstract final class VoiceMetrics {
  static const _dsn = String.fromEnvironment('SENTRY_DSN');
  static bool _enabled = false;

  static Future<void> initialize() async {
    if (_dsn.isEmpty) return;
    try {
      await Sentry.init((options) {
        options.dsn = _dsn;
        options.sendDefaultPii = false;
        options.sendClientReports = false;
        options.maxBreadcrumbs = 0;
      });
      _enabled = true;
    } catch (_) {
      return;
    }
    final previous = FlutterError.onError;
    FlutterError.onError = (details) {
      previous?.call(details);
      unawaited(Sentry.captureException(
          details.exception.runtimeType.toString(),
          stackTrace: details.stack));
    };
    final platform = PlatformDispatcher.instance;
    final before = platform.onError;
    platform.onError = (exception, stack) {
      unawaited(Sentry.captureException(exception.runtimeType.toString(),
          stackTrace: stack));
      return before?.call(exception, stack) ?? false;
    };
  }

  static void record(String event,
      {String? engine,
      String? language,
      String? failure,
      int? latency,
      bool? interruptions}) {
    final values = <String, dynamic>{
      if (engine != null)
        'engine': const ['gemini', 'groq_whisper', 'android', 'web', 'local_tts']
                .contains(engine)
            ? engine
            : 'cloud',
      if (language != null)
        'language':
            const ['mr', 'hi', 'en'].contains(language) ? language : 'auto',
      if (failure != null)
        'failure': const [
          'quota',
          'unauthorized',
          'rate_limit',
          'timeout',
          'protocol',
          'provider_rejected',
          'disabled',
          'forbidden'
        ].contains(failure)
            ? failure
            : 'unavailable',
      if (latency != null) 'latency_ms': latency,
      if (interruptions != null) 'barge_in': interruptions,
    };
    if (kDebugMode) debugPrint('voice $event $values');
    if (_enabled) {
      unawaited(Sentry.captureEvent(SentryEvent(
        message: SentryMessage('voice.$event'),
        level: failure == null ? SentryLevel.info : SentryLevel.warning,
        tags: values.map((key, value) => MapEntry(key, value.toString())),
      )));
    }
  }
}
