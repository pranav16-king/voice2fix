import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/voice_capabilities.dart';
import 'package:swag_citizen_mobile/features/chat/voice/stt/ws_stt_client.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

class _FakeWebSocketSink implements WebSocketSink {
  _FakeWebSocketSink(this.sent);
  final List<Object?> sent;
  bool closed = false;

  @override
  void add(dynamic data) => sent.add(data);

  @override
  void addError(Object error, [StackTrace? stackTrace]) {}

  @override
  Future<dynamic> addStream(Stream<dynamic> stream) async {
    await for (final item in stream) {
      sent.add(item);
    }
  }

  @override
  Future<dynamic> close([int? closeCode, String? closeReason]) async {
    closed = true;
  }

  @override
  Future<dynamic> get done => Future<void>.value();
}

class _FakeWebSocketChannel implements WebSocketChannel {
  _FakeWebSocketChannel(this.incoming, this.sent)
      : _sink = _FakeWebSocketSink(sent);

  final StreamController<dynamic> incoming;
  final List<Object?> sent;
  final _FakeWebSocketSink _sink;

  @override
  int? get closeCode => null;

  @override
  String? get closeReason => null;

  @override
  String? get protocol => null;

  @override
  Future<void> get ready => Future<void>.value();

  @override
  WebSocketSink get sink => _sink;

  @override
  Stream<dynamic> get stream => incoming.stream;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('isTrustedVoiceOrigin enforces HTTPS in release and allows LAN in debug', () {
    expect(isTrustedVoiceOrigin('https://api.example.com', allowDebugLanHttp: false), isTrue);
    expect(isTrustedVoiceOrigin('http://127.0.0.1:8000', allowDebugLanHttp: false), isTrue);
    expect(isTrustedVoiceOrigin('http://10.132.76.61:8000', allowDebugLanHttp: false), isFalse);
    expect(isTrustedVoiceOrigin('http://10.132.76.61:8000', allowDebugLanHttp: true), isTrue);
    expect(isTrustedVoiceOrigin('http://192.168.1.40:8000', allowDebugLanHttp: true), isTrue);
    expect(isTrustedVoiceOrigin('http://172.16.5.2:8000', allowDebugLanHttp: true), isTrue);
    expect(isTrustedVoiceOrigin('http://public.example.com:8000', allowDebugLanHttp: true), isFalse);
    expect(isTrustedVoiceOrigin('http://user:pass@10.0.0.2:8000', allowDebugLanHttp: true), isFalse);

    final uri = buildVoiceWsUri(
      'http://10.132.76.61:8000',
      '/api/voice/stt/ws',
      allowDebugLanHttp: true,
    );
    expect(uri.toString(), 'ws://10.132.76.61:8000/api/voice/stt/ws');
  });

  test('VoiceCapabilities parses new WS STT fields conservatively', () {
    final caps = VoiceCapabilities.fromJson(<String, dynamic>{
      'stt': <String, dynamic>{
        'engine': 'groq_whisper',
        'configured': true,
        'streaming_native': true,
        'ws_available': true,
        'ws_endpoint': '/api/voice/stt/ws',
        'vad_engine': 'silero_onnx',
        'audio_preprocessing': true,
      },
      'realtime_duplex_ready': false,
      'transport': 'ws_stt',
    });
    expect(caps.wsSttAvailable, isTrue);
    expect(caps.wsSttEndpoint, '/api/voice/stt/ws');
    expect(caps.vadEngine, 'silero_onnx');
    expect(caps.audioPreprocessing, isTrue);
    expect(caps.realtimeDuplexReady, isFalse);

    final minimal = VoiceCapabilities.fromJson(<String, dynamic>{});
    expect(minimal.wsSttAvailable, isFalse);
    expect(minimal.audioPreprocessing, isFalse);
    expect(minimal.vadEngine, isNull);
  });

  test('WsSttClient authenticates via first frame and streams partial/final', () async {
    final incoming = StreamController<dynamic>.broadcast();
    final sent = <Object?>[];
    final events = <WsSttEvent>[];
    final client = WsSttClient(
      connector: (_) => _FakeWebSocketChannel(incoming, sent),
    );

    final connectFuture = client.connect(
      baseUrl: 'https://voice.example.com',
      token: 'jwt-test-token',
      language: 'mr',
      pauseMs: 900,
      onEvent: events.add,
      onClosed: (_) {},
    );

    // Respond with ready immediately after auth frame arrives
    await Future<void>.delayed(Duration.zero);
    final authFrame = jsonDecode(sent.first as String) as Map<String, dynamic>;
    expect(authFrame['type'], 'auth');
    expect(authFrame['token'], 'jwt-test-token');
    expect(authFrame['language'], 'mr');
    incoming.add(jsonEncode(<String, dynamic>{
      'type': 'ready',
      'seq': 1,
      'vad_engine': 'silero_onnx',
    }));

    expect(await connectFuture, isTrue);
    expect(client.isConnected, isTrue);

    client.sendPcm16(Uint8List(640));
    expect(sent.last, isA<Uint8List>());

    client.updateConfig(language: 'hi', pauseMs: 1200);
    final cfg = jsonDecode(sent.last as String) as Map<String, dynamic>;
    expect(cfg['type'], 'config');
    expect(cfg['language'], 'hi');
    expect(cfg['pause_ms'], 1200);

    incoming.add(jsonEncode(<String, dynamic>{
      'type': 'stt.partial',
      'seq': 2,
      'turn_id': 1,
      'text': 'पाणी गळती',
      'language': 'mr',
    }));
    incoming.add(jsonEncode(<String, dynamic>{
      'type': 'stt.final',
      'seq': 3,
      'turn_id': 1,
      'text': 'अर्धापूर मध्ये पाणी गळती आहे',
      'verbatim_transcript': 'अर्धापुर मध्ये पाणी गळती आहे',
      'language': 'mr',
      'confidence': 0.91,
      'denoised': true,
      'snr_db': 9.4,
      'vad_engine': 'silero_onnx',
    }));
    await Future<void>.delayed(Duration.zero);

    expect(events.any((e) => e.type == 'stt.partial'), isTrue);
    final fin = events.firstWhere((e) => e.type == 'stt.final');
    expect(fin.text, 'अर्धापूर मध्ये पाणी गळती आहे');
    expect(fin.denoised, isTrue);
    expect(fin.snrDb, 9.4);

    client.cancel();
    expect(sent.last, '{"type":"cancel"}');
    await client.close();
    await incoming.close();
    expect(client.isConnected, isFalse);
  });
}
