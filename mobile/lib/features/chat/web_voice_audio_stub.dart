import 'dart:typed_data';

bool isWebVoiceMicSupported() => false;

Future<bool> playWebVoiceWav(Uint8List wavBytes) async => false;

Future<void> stopWebVoiceWav() async {}

Future<bool> startWebVoiceMic({
  required int pauseMs,
  required void Function(double level) onLevel,
  required void Function() onSpeechStart,
  required void Function(Uint8List wavBytes) onUtterance,
  required void Function(String code) onError,
  void Function(Uint8List pcm16Bytes)? onRawPcm,
}) async =>
    false;

void setWebVoicePauseMs(int pauseMs) {}

void setWebVoiceMicSuppressed(bool suppressed) {}

Future<void> stopWebVoiceMic() async {}
