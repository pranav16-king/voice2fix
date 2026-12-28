import 'web_tts_helper_stub.dart'
    if (dart.library.js_interop) 'web_tts_helper_web.dart' as impl;

/// Result of a browser SpeechSynthesis utterance without leaking raw JS events.
class WebTtsResult {
  const WebTtsResult({required this.ok, this.errorCode, this.canceled = false});

  final bool ok;
  final String? errorCode;
  final bool canceled;
}

/// Cross-platform bridge for browser SpeechSynthesis on Flutter Web.
/// Avoids `flutter_tts_web`'s raw `print(SpeechSynthesisErrorEvent)` output.
abstract final class WebTtsBridge {
  static bool get isSupported => impl.isWebTtsSupported();

  static Future<List<Map<String, String>>> getVoices() => impl.getWebTtsVoices();

  static Future<WebTtsResult> speak({
    required String text,
    required String localeTag,
    String? voiceName,
    double rate = 0.96,
    double pitch = 1.05,
    double volume = 1.0,
  }) =>
      impl.speakWebTts(
        text: text,
        localeTag: localeTag,
        voiceName: voiceName,
        rate: rate,
        pitch: pitch,
        volume: volume,
      );

  static Future<void> stop() => impl.stopWebTts();
}
