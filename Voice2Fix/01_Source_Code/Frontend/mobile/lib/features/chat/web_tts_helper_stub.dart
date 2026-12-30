import 'web_tts_helper.dart';

bool isWebTtsSupported() => false;

Future<List<Map<String, String>>> getWebTtsVoices() async =>
    const <Map<String, String>>[];

Future<WebTtsResult> speakWebTts({
  required String text,
  required String localeTag,
  String? voiceName,
  double rate = 0.96,
  double pitch = 1.05,
  double volume = 1.0,
}) async =>
    const WebTtsResult(ok: false, errorCode: 'unsupported');

Future<void> stopWebTts() async {}
