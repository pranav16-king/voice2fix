import 'dart:typed_data';

import 'web_voice_audio_stub.dart'
    if (dart.library.js_interop) 'web_voice_audio_web.dart' as impl;

/// Cross-platform bridge for browser cloud voice WAV playback
/// and 16 kHz mono WAV microphone capture with adaptive VAD.
class WebVoiceAudio {
  bool get isMicSupported => impl.isWebVoiceMicSupported();

  Future<bool> playWav(Uint8List wavBytes) => impl.playWebVoiceWav(wavBytes);

  Future<void> stopWav() => impl.stopWebVoiceWav();

  Future<bool> startMic({
    required int pauseMs,
    required void Function(double level) onLevel,
    required void Function() onSpeechStart,
    required void Function(Uint8List wavBytes) onUtterance,
    required void Function(String code) onError,
    void Function(Uint8List pcm16Bytes)? onRawPcm,
  }) =>
      impl.startWebVoiceMic(
        pauseMs: pauseMs,
        onLevel: onLevel,
        onSpeechStart: onSpeechStart,
        onUtterance: onUtterance,
        onError: onError,
        onRawPcm: onRawPcm,
      );

  void setPauseMs(int pauseMs) => impl.setWebVoicePauseMs(pauseMs);

  void setSuppressed(bool suppressed) =>
      impl.setWebVoiceMicSuppressed(suppressed);

  Future<void> stopMic() => impl.stopWebVoiceMic();
}
