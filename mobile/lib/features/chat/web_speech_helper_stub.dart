import 'live_speech_channel.dart';

bool isWebSpeechSupported() => false;

Stream<LiveSpeechEvent> webSpeechEvents() => const Stream<LiveSpeechEvent>.empty();

Future<bool> startWebSpeechListening({required String languageCode}) async => false;

Future<String> stopWebSpeechListening() async => '';

Future<void> cancelWebSpeechListening() async {}

void unlockWebAudioGesture() {}
