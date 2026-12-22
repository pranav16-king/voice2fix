import 'dart:convert';
import 'dart:io';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/live_duplex.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('silence is bounded, retains onset and lets VAD finalize a pause', () {
    final gate = AudioGate();
    final frame = Uint8List(1280);
    for (var i = 0; i < 200; i++) {
      expect(gate.push(frame, 0), isEmpty);
    }
    expect(gate.push(frame, 500), hasLength(11));
    expect(gate.push(frame, 0), hasLength(1));
    for (var i = 0; i < 40; i++) {
      gate.push(frame, 0).toList();
    }
    expect(gate.push(frame, 0), isEmpty);

    // Soft Android VOICE_COMMUNICATION speech (rms=50) must still open the gate.
    final softGate = AudioGate();
    for (var i = 0; i < 20; i++) {
      expect(softGate.push(frame, 10), isEmpty);
    }
    expect(softGate.push(frame, 50), hasLength(11));

    // 20 ms gate: 18-frame (360 ms) pre-roll, rejects low-ZCR hum & hiss,
    // ignores 1-frame marginal click, opens on 2 consecutive marginal frames.
    final gate20 = AudioGate(frameMs: 20);
    final frame20 = Uint8List(640);
    for (var i = 0; i < 25; i++) {
      expect(gate20.push(frame20, 12, hpRms: 12, zcr: 0.12), isEmpty);
    }
    // Low-frequency hum (zcr=0.005) and broadband hiss (zcr=0.72) stay closed.
    expect(gate20.push(frame20, 50, hpRms: 48, zcr: 0.005), isEmpty);
    expect(gate20.push(frame20, 50, hpRms: 48, zcr: 0.72), isEmpty);
    // Single marginal click frame stays closed; 2nd consecutive voiced frame opens with pre-roll.
    expect(gate20.push(frame20, 36, hpRms: 36, zcr: 0.14), isEmpty);
    expect(gate20.push(frame20, 36, hpRms: 36, zcr: 0.14), hasLength(19));
  });

  test('deduplicates turn IDs and rejects audio after cancellation', () {
    final order = VoiceOrder();
    bool send(String kind, int sequence, int turn, [String id = 's']) =>
        order.accept({
          'type': kind,
          'seq': sequence,
          'session': id,
          'turn': turn,
          'generation': 1
        });
    expect(send('session.ready', 1, 0), isTrue);
    expect(send('transcript.partial', 2, 0), isTrue);
    expect(send('transcript.final', 3, 1), isTrue);
    expect(send('transcript.final', 4, 1), isFalse);
    expect(send('transcript.final', 5, 2, 'other'), isFalse);
    order.playing = 1;
    expect(send('audio.chunk', 5, 1), isTrue);
    order.playing = null;
    expect(send('audio.chunk', 6, 1), isFalse);
    expect(send('transcript.final', 7, 2), isTrue);
    expect(send('transcript.final', 6, 1), isFalse);
    expect(send('audio.ack', 8, 2), isTrue);
  });

  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  test('missing permission leaves the legacy permission path available',
      () async {
    messenger.setMockMethodCallHandler(
        LiveDuplex.permissions, (_) async => false);
    expect(await LiveDuplex.permitted(), isFalse);
    messenger.setMockMethodCallHandler(LiveDuplex.permissions, null);
  });

  test(
      'loopback duplex acknowledges one final, interrupts playback, reconnects without replay',
      () async {
    final native = <String>[];
    final transcripts = <String>[];
    final partials = <String>[];
    final states = <VoicePhase>[];
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final clients = <WebSocket>[];
    final requests = <String>[];
    final failures = <String>[];
    final audioErrors = <String>[];
    messenger.setMockMethodCallHandler(LiveDuplex.channel, (call) async {
      native.add(call.method);
      return null;
    });
    void send(String type, int seq, int turn,
        [Map<String, dynamic> extra = const {}]) {
      clients.last.add(jsonEncode({
        'type': type,
        'seq': seq,
        'session': clients.length.toString(),
        'turn': turn,
        ...extra
      }));
    }

    server.listen((request) async {
      final ws = await WebSocketTransformer.upgrade(request);
      clients.add(ws);
      ws.listen((dynamic s) {
        if (s is String) {
          requests
              .add((jsonDecode(s) as Map<String, dynamic>)['type'] as String);
        }
      });
      send('session.ready', 1, 0, {'codec': 'linear16', 'rate': 16000});
    });
    final live = LiveDuplex(
        connect: (uri, headers) {
          expect(uri.scheme, 'wss');
          expect(uri.query, isEmpty);
          expect(headers['Authorization'], 'Bearer mock');
          expect(headers['X-Speech-Language'], 'mr-IN');
          return WebSocket.connect('ws://127.0.0.1:${server.port}');
        },
        onLevel: (_) {},
        onFailure: failures.add,
        onAudioError: audioErrors.add,
        onPhase: states.add,
        onPartial: partials.add,
        onFinal: (text, lang, turn) async {
          expect(lang, 'mr-IN');
          transcripts.add(text);
        });
    addTearDown(() async {
      await live.close();
      for (final ws in clients) {
        await ws.close();
      }
      await server.close(force: true);
      messenger.setMockMethodCallHandler(LiveDuplex.channel, null);
    });
    Future<void> waitFor(bool Function() predicate) async {
      for (var i = 0; i < 300 && !predicate(); i++) {
        await Future<void>.delayed(const Duration(milliseconds: 10));
      }
      expect(predicate(), isTrue);
    }

    expect(await live.open('http://unsafe', 'mock', 'chat'), isFalse);
    expect(await live.open('https://test', 'mock', 'chat', speechLanguage: 'mr'), isTrue);
    send('transcript.partial', 2, 0, {'text': 'पाणी'});
    final details = {
      'text': 'पाणी नाही',
      'verbatim_transcript': 'पाणी  नाही',
      'needs_clarification': false,
      'language': 'mr-IN',
    };
    send('transcript.final', 3, 1, details);
    send('transcript.final', 4, 1, details);
    await waitFor(() => transcripts.isNotEmpty);
    expect(transcripts, ['पाणी नाही']);
    expect(live.lastVerbatimTranscript, 'पाणी  नाही');
    expect(live.lastNeedsClarification, isFalse);
    expect(partials, ['पाणी', '']);
    // Stray noise while thinking (not speaking) must not drop the upcoming reply.
    send('state.changed', 5, 1, {'state': 'transcribing'});
    await waitFor(() => states.contains(VoicePhase.transcribing));
    final playback = live.speak('Hello', 'en', 1);
    await waitFor(() => requests.contains('assistant.final'));
    final chunk = {
      'generation': 1,
      'pcm': base64Encode([0, 0])
    };
    send('audio.chunk', 6, 1, chunk);
    await waitFor(() => native.contains('play'));
    send('state.changed', 7, 1, {'state': 'transcribing'});
    send('audio.chunk', 8, 1, chunk);
    await playback.timeout(const Duration(seconds: 3));
    await waitFor(() => native.contains('flush'));
    // Server audio.error on a new turn notifies callback without tearing down the live session.
    send('transcript.final', 9, 2, {'text': 'पुन्हा सांगा', 'language': 'mr-IN'});
    await waitFor(() => transcripts.length == 2);
    final errPlayback = live.speak('Second', 'en', 2);
    send('audio.error', 10, 2, {'generation': 2, 'code': 'speaker'});
    await errPlayback.timeout(const Duration(seconds: 3));
    expect(audioErrors, ['speaker']);
    expect(live.active, isTrue);
    await clients.first.close();
    await waitFor(() => clients.length == 2 && live.active);
    expect(native.where((e) => e == 'play'), hasLength(1));
    expect(requests, ['assistant.final', 'assistant.final']);
    expect(states, contains(VoicePhase.reconnecting));
    expect(live.current('1', 2), isFalse);
    live.setLanguage('mr');
    await waitFor(() => requests.contains('language.set'));
    await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage(
      'com.voice2fix.civic/duplex',
      const StandardMethodCodec().encodeMethodCall(const MethodCall('route')),
      (_) {},
    );
    await waitFor(() => clients.length == 3 && live.active);
    expect(failures, isEmpty);
    await live.close();
    expect(native.last, 'stop');
    expect(live.phase, VoicePhase.ended);
  });
}
