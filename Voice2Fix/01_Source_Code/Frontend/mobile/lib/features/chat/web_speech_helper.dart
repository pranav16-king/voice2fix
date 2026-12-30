import 'live_speech_channel.dart';
import 'web_speech_helper_stub.dart'
    if (dart.library.js_interop) 'web_speech_helper_web.dart' as impl;

/// Cross-platform browser Web Speech Recognition bridge + Chrome audio unlock helper.
class WebSpeechBridge {
  bool get isSupported => impl.isWebSpeechSupported();

  Stream<LiveSpeechEvent> events() => impl.webSpeechEvents();

  Future<bool> startListening({required String languageCode}) =>
      impl.startWebSpeechListening(languageCode: languageCode);

  Future<String> stopListening() => impl.stopWebSpeechListening();

  Future<void> cancelListening() => impl.cancelWebSpeechListening();

  /// Must be called inside a user gesture handler on Web so audio & TTS playback never gets muted.
  void unlockAudioGesture() => impl.unlockWebAudioGesture();
}
