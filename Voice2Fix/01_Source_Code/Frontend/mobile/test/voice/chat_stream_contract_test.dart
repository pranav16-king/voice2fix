import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/storage/session_storage.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/voice_capabilities.dart';

class _Client extends Mock implements ApiClient {}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('nested capabilities never upgrade file STT to duplex', () {
    const nested = {
      'stt': {
        'configured': true,
        'engine': 'groq_whisper',
        'streaming_native': false
      },
      'tts': {'server_tts_ready': false, 'engine': 'device'},
      'languages': ['mr', 'hi', 'en'],
      'realtime_duplex_ready': 'true',
    };
    final caps = VoiceCapabilities.fromJson(nested);
    expect(caps.serverSttAvailable, isTrue);
    expect(caps.serverTtsAvailable, isFalse);
    expect(caps.sttEngine, 'groq_whisper');
    expect(caps.supportedLanguages, ['mr', 'hi', 'en']);
    expect(caps.realtimeDuplexReady, isFalse);
    expect(caps.streamingPartials, isFalse);
    expect(
        VoiceCapabilities.fromJson({...nested, 'server_stt_available': false})
            .serverSttAvailable,
        isFalse);
  });

  const delta = '{"type":"delta","seq":1,"text":"पाणी"}\n';
  const done = '{"type":"done","data":{"sentence_count":0}}\n';
  for (final scenario in <String, String>{
    'EOF': '',
    'provider failure': '{"type":"error","incomplete":true}\n',
    'malformed event': 'broken\n$done',
    'missing delta': '{"type":"delta","seq":3,"text":"late"}\n$done',
    'missing speech': '{"type":"done","data":{"sentence_count":1}}\n',
    'invalid done': '{"type":"done","data":{"incomplete":true}}\n',
    'duplicate with late error': '$delta$done{"type":"error"}\n',
  }.entries) {
    test('chat stream handles ${scenario.key}', () async {
      SharedPreferences.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      final client = _Client();
      when(() => client.baseUrl).thenReturn('http://localhost');
      var requests = 0;
      when(() => client.post<dynamic>(
            '/api/chat/stream',
            data: any(named: 'data'),
            options: any(named: 'options'),
            queryParameters: any(named: 'queryParameters'),
            cancelToken: any(named: 'cancelToken'),
          )).thenAnswer((_) async {
        requests++;
        final bytes = utf8.encode('$delta${scenario.value}');
        final chunks = Stream<Uint8List>.fromIterable(
          bytes.map((b) => Uint8List.fromList([b])),
        );
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/stream'),
          statusCode: 200,
          data: ResponseBody(chunks, 200),
        );
      });
      final container = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        sessionStorageProvider.overrideWithValue(SessionStorage(prefs: prefs)),
        apiClientProvider.overrideWithValue(client),
      ]);
      addTearDown(container.dispose);
      await container.read(chatProvider.notifier).sendTextMessage(
            'Where is my case?',
            intentHint: 'query',
            speakReplyOverride: false,
          );
      final state = container.read(chatProvider);
      final success = scenario.key == 'duplicate with late error';
      expect(requests, 1);
      expect(state.isSending, isFalse);
      expect(state.messages.any((m) => m.isPending), isFalse);
      expect(state.messages.last.text, 'पाणी');
      expect(state.messages.last.isFailed, !success);
      expect(
          state.messages.lastWhere((m) => m.sender == ChatSender.user).isFailed,
          !success);
    });
  }
}
