import 'dart:async';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/storage/session_storage.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';

class _Client extends Mock implements ApiClient {}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('Android PCM uploads once and drops a transcript after dock close',
      () async {
    const speech = MethodChannel('com.voice2fix.civic/speech');
    const duplex = MethodChannel('com.voice2fix.civic/duplex');
    const codec = StandardMethodCodec();
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    final calls = <String>[];
    messenger.setMockMethodCallHandler(speech, (call) async {
      calls.add(call.method);
      return call.method == 'hasPermission' ? true : null;
    });
    messenger.setMockMethodCallHandler(duplex, (call) async {
      calls.add(call.method);
      return null;
    });
    addTearDown(() {
      messenger.setMockMethodCallHandler(speech, null);
      messenger.setMockMethodCallHandler(duplex, null);
    });
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final storage = SessionStorage(prefs: prefs);
    await storage.writeToken('fixture', persist: false);
    final client = _Client();
    when(() => client.baseUrl).thenReturn('https://test.invalid');
    const caps = '/api/voice/capabilities';
    when(() => client.get<dynamic>(caps, options: any(named: 'options')))
        .thenAnswer((_) async => Response<dynamic>(
              requestOptions: RequestOptions(path: caps),
              data: {
                'stt': {'configured': true},
                'transport': 'utterance'
              },
            ));
    final result = Completer<Response<dynamic>>();
    CancelToken? upload;
    FormData? form;
    var requests = 0;
    const endpoint = '/api/stt/transcribe';
    when(() => client.post<dynamic>(endpoint,
        data: any(named: 'data'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'))).thenAnswer((inv) {
      requests++;
      upload = inv.namedArguments[#cancelToken] as CancelToken;
      form = inv.namedArguments[#data] as FormData;
      return result.future;
    });
    final container = ProviderContainer(overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      sessionStorageProvider.overrideWithValue(storage),
      apiClientProvider.overrideWithValue(client),
    ]);
    addTearDown(container.dispose);
    final chat = container.read(chatProvider.notifier);
    await chat.open3dAgentDock();
    expect(calls.where((c) => c == 'start'), hasLength(1));
    expect(calls, isNot(contains('startListening')));
    for (var i = 0; i < 150; i++) {
      final sample = i < 20 ? 900 : 0;
      final samples = Int16List(320)..fillRange(0, 320, sample);
      await messenger.handlePlatformMessage(
          duplex.name,
          codec.encodeMethodCall(MethodCall('frame', {
            'pcm': samples.buffer.asUint8List(),
            'rms': sample.toDouble(),
          })),
          (_) {});
    }
    await Future<void>.delayed(Duration.zero);
    expect(requests, 1);
    expect(form!.fields.single.key, 'language');
    expect(form!.files.single.key, 'file');
    expect(form!.files.single.value.filename, 'utterance.wav');
    expect(upload!.isCancelled, isFalse);
    await chat.close3dAgentDock();
    expect(calls.where((c) => c == 'stop'), hasLength(1));
    expect(upload!.isCancelled, isTrue);
    result.complete(Response<dynamic>(
        requestOptions: RequestOptions(path: endpoint),
        data: {'text': 'Submit this complaint', 'is_final': true}));
    await Future<void>.delayed(Duration.zero);
    expect(container.read(chatProvider).messages, isEmpty);
    expect(container.read(chatProvider).isListening, isFalse);
  },
      timeout: const Timeout(Duration(seconds: 20)),
      skip: !const bool.fromEnvironment('VOICE_ANDROID_UTTERANCE'));
}
