import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:swag_citizen_mobile/core/voice_metrics.dart';
import 'package:swag_citizen_mobile/features/chat/voice/audio/pcm_frame_assembler.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/event_envelope.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/generation_gate.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/voice_capabilities.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/voice_controller.dart';
import 'package:swag_citizen_mobile/features/chat/voice/core/voice_state.dart';
import 'package:swag_citizen_mobile/features/chat/voice/diagnostics/voice_trace.dart';
import 'package:swag_citizen_mobile/features/chat/voice/playback/playback_controller.dart';
import 'package:swag_citizen_mobile/features/chat/voice/stt/stt_adapter.dart';
import 'package:swag_citizen_mobile/features/chat/voice/stt/transcript_assembler.dart';
import 'package:swag_citizen_mobile/features/chat/voice/turn/barge_in_controller.dart';
import 'package:swag_citizen_mobile/features/chat/voice/turn/endpoint_policy.dart';

class _FakeAudioOwner implements AudioOwner {
  _FakeAudioOwner(
    this.ownerId, {
    this.startResult = true,
    this.throwOnStart = false,
    this.throwOnStop = false,
  });

  @override
  final String ownerId;
  bool startResult;
  bool throwOnStart;
  bool throwOnStop;
  int startCalls = 0;
  int stopCalls = 0;

  @override
  Future<bool> start() async {
    startCalls += 1;
    if (throwOnStart) throw StateError('start boom');
    return startResult;
  }

  @override
  Future<void> stop() async {
    stopCalls += 1;
    if (throwOnStop) throw StateError('stop boom');
  }
}

void main() {
  group('GenerationGate', () {
    test('synchronously invalidates previous generation and rejects stale keys', () {
      final gate = GenerationGate();
      final g1 = gate.start();
      expect(gate.key, g1);
      expect(gate.accepts(g1), isTrue);

      final superseded = gate.supersede();
      expect(superseded, g1);
      expect(gate.key, isNull);
      expect(gate.accepts(g1), isFalse);

      final g2 = gate.start();
      expect(g2.generationId, greaterThan(g1.generationId));
      expect(gate.accepts(g1), isFalse);
      expect(gate.accepts(g2), isTrue);
    });

    test('end() permanently locks out starts and active keys', () {
      final gate = GenerationGate();
      final g1 = gate.start();
      gate.end();

      expect(gate.isEnded, isTrue);
      expect(gate.key, isNull);
      expect(gate.accepts(g1), isFalse);
      expect(gate.start, throwsStateError);
    });
  });

  group('AudioLease', () {
    test('serializes single owner transitions cleanly', () async {
      final lease = AudioLease();
      final a = _FakeAudioOwner('a');
      final b = _FakeAudioOwner('b');

      expect(await lease.acquire(a), isTrue);
      expect(lease.currentOwner, a);
      expect(a.startCalls, 1);

      expect(await lease.acquire(b), isTrue);
      expect(a.stopCalls, 1);
      expect(b.startCalls, 1);
      expect(lease.currentOwner, b);

      // Releasing stale owner does not drop current owner.
      expect(await lease.release(a), isTrue);
      expect(lease.currentOwner, b);
      expect(b.stopCalls, 0);

      expect(await lease.release(b), isTrue);
      expect(lease.currentOwner, isNull);
      expect(b.stopCalls, 1);
    });

    test('failed teardown prevents new owner from starting until recovered', () async {
      final lease = AudioLease();
      final broken = _FakeAudioOwner('broken', throwOnStop: true);
      final next = _FakeAudioOwner('next');

      expect(await lease.acquire(broken), isTrue);
      expect(await lease.acquire(next), isFalse);
      expect(lease.isPoisoned, isTrue);
      expect(lease.failedOwnerId, 'broken');
      expect(next.startCalls, 0);

      broken.throwOnStop = false;
      expect(await lease.retryRelease(), isTrue);
      expect(lease.isPoisoned, isFalse);
      expect(await lease.acquire(next), isTrue);
      expect(next.startCalls, 1);
    });

    test('cleans up when start fails or throws', () async {
      final lease = AudioLease();
      final failFalse = _FakeAudioOwner('failFalse', startResult: false);
      final failThrow = _FakeAudioOwner('failThrow', throwOnStart: true);

      expect(await lease.acquire(failFalse), isFalse);
      expect(failFalse.stopCalls, 1);
      expect(lease.currentOwner, isNull);

      expect(await lease.acquire(failThrow), isFalse);
      expect(failThrow.stopCalls, 1);
      expect(lease.currentOwner, isNull);
    });
  });

  group('EventOrderGuard & VoiceEventEnvelope v1', () {
    test('round-trips v1 JSON and rejects duplicate, stale, and out-of-order events', () {
      final guard = EventOrderGuard(sessionId: 'sess-1', epoch: 2);

      final e1 = VoiceEventEnvelope.fromJson(<String, dynamic>{
        'schemaVersion': 1,
        'sessionId': 'sess-1',
        'epoch': 2,
        'seq': 1,
        'turnId': 't1',
        'generationId': 1,
        'revision': 1,
        'type': 'sttInterim',
        'timestampMs': 100,
        'payload': <String, Object?>{'text': 'hello'},
      });
      expect(guard.validate(e1).accepted, isTrue);
      expect(e1.toJson()['schemaVersion'], 1);

      // Duplicate seq rejected.
      expect(
        guard.validate(e1).status,
        EventAcceptStatus.duplicateSeq,
      );

      // Wrong session rejected.
      const wrongSession = VoiceEventEnvelope(
        sessionId: 'sess-2',
        epoch: 2,
        seq: 2,
        turnId: 't1',
        generationId: 1,
        revision: 2,
        type: VoiceEventType.sttInterim,
        timestampMs: 120,
      );
      expect(
        guard.validate(wrongSession).status,
        EventAcceptStatus.wrongSession,
      );

      // Wrong epoch rejected.
      const wrongEpoch = VoiceEventEnvelope(
        sessionId: 'sess-1',
        epoch: 1,
        seq: 2,
        turnId: 't1',
        generationId: 1,
        revision: 2,
        type: VoiceEventType.sttInterim,
        timestampMs: 120,
      );
      expect(
        guard.validate(wrongEpoch).status,
        EventAcceptStatus.staleEpoch,
      );

      // Out-of-order revision rejected without blocking valid next seq/rev.
      const regressedRev = VoiceEventEnvelope(
        sessionId: 'sess-1',
        epoch: 2,
        seq: 2,
        turnId: 't1',
        generationId: 1,
        revision: 1,
        type: VoiceEventType.sttInterim,
        timestampMs: 130,
      );
      expect(
        guard.validate(regressedRev).status,
        EventAcceptStatus.outOfOrderRevision,
      );

      const validRev = VoiceEventEnvelope(
        sessionId: 'sess-1',
        epoch: 2,
        seq: 2,
        turnId: 't1',
        generationId: 1,
        revision: 2,
        type: VoiceEventType.sttInterim,
        timestampMs: 140,
      );
      expect(guard.validate(validRev).accepted, isTrue);

      // Stale generation rejected after advancing min generation.
      guard.advanceMinGeneration(2);
      const staleGen = VoiceEventEnvelope(
        sessionId: 'sess-1',
        epoch: 2,
        seq: 3,
        turnId: 't2',
        generationId: 1,
        revision: 1,
        type: VoiceEventType.aiToken,
        timestampMs: 160,
      );
      expect(
        guard.validate(staleGen).status,
        EventAcceptStatus.staleGeneration,
      );
      expect(guard.droppedCount, 5);
    });

    test('rejects unsupported schema version in fromJson', () {
      expect(
        () => VoiceEventEnvelope.fromJson(<String, dynamic>{
          'schemaVersion': 2,
          'sessionId': 's',
          'epoch': 1,
          'seq': 1,
          'turnId': 't',
          'generationId': 1,
          'revision': 0,
          'type': 'status',
          'timestampMs': 0,
        }),
        throwsFormatException,
      );
    });
  });

  group('PcmFrameAssembler & pcm16ToFloat', () {
    test('reassembles arbitrary chunks into exact 640-byte frames', () {
      final assembler = PcmFrameAssembler();
      final emitted = <Uint8List>[];

      emitted.addAll(assembler.push(Uint8List(100)));
      expect(emitted, isEmpty);
      expect(assembler.bufferedRemainderBytes, 100);

      emitted.addAll(assembler.push(Uint8List(540)));
      expect(emitted.length, 1);
      expect(emitted.first.length, 640);
      expect(assembler.bufferedRemainderBytes, 0);

      emitted.addAll(assembler.push(Uint8List(700)));
      expect(emitted.length, 2);
      expect(emitted[1].length, 640);
      expect(assembler.bufferedRemainderBytes, 60);

      // Odd split stays safe mid-stream.
      emitted.addAll(assembler.push(Uint8List(581)));
      expect(emitted.length, 3);
      expect(emitted[2].length, 640);
      expect(assembler.bufferedRemainderBytes, 1);

      final remainder = assembler.flushRemainder();
      expect(remainder?.length, 1);
      expect(assembler.bufferedRemainderBytes, 0);
    });

    test('enforces bounded 500 ms pre-roll ring eviction', () {
      final assembler = PcmFrameAssembler(preRollMs: 500);
      expect(assembler.preRollCapacityFrames, 25);

      for (var i = 0; i < 30; i++) {
        final frame = Uint8List(640)..[0] = i;
        assembler.push(frame);
      }

      expect(assembler.preRollFrameCount, 25);
      expect(assembler.preRollEvictedCount, 5);
      final drained = assembler.drainPreRoll();
      expect(drained.length, 25);
      expect(drained.first[0], 5);
      expect(drained.last[0], 29);
      expect(assembler.preRollFrameCount, 0);
    });

    test('pcm16ToFloat rejects odd byte lengths and converts samples accurately', () {
      expect(() => pcm16ToFloat(Uint8List(3)), throwsFormatException);

      final bytes = Uint8List(4);
      ByteData.view(bytes.buffer)
        ..setInt16(0, 0, Endian.little)
        ..setInt16(2, -32768, Endian.little);
      final floats = pcm16ToFloat(bytes);
      expect(floats[0], closeTo(0.0, 1e-6));
      expect(floats[1], closeTo(-1.0, 1e-6));
    });
  });

  group('TranscriptAssembler', () {
    test('replaces interims without duplication, enforces monotonic revisions, and keeps finals immutable', () {
      final assembler = TranscriptAssembler(turnId: 'turn-1', generationId: 3);

      expect(
        assembler.apply(
          TranscriptHypothesis(
            segmentId: 'seg-2',
            turnId: 'turn-1',
            generationId: 3,
            frameIndex: 20,
            timestampMs: 400,
            revision: 1,
            text: 'drain blocked',
            isFinal: false,
          ),
        ),
        isTrue,
      );

      expect(
        assembler.apply(
          TranscriptHypothesis(
            segmentId: 'seg-1',
            turnId: 'turn-1',
            generationId: 3,
            frameIndex: 5,
            timestampMs: 100,
            revision: 1,
            text: 'Main road',
            isFinal: false,
          ),
        ),
        isTrue,
      );

      // Stale revision rejected.
      expect(
        assembler.apply(
          TranscriptHypothesis(
            segmentId: 'seg-1',
            turnId: 'turn-1',
            generationId: 3,
            frameIndex: 5,
            timestampMs: 100,
            revision: 1,
            text: 'Old duplicate',
            isFinal: false,
          ),
        ),
        isFalse,
      );

      // Replace interim in-place with higher revision.
      expect(
        assembler.apply(
          TranscriptHypothesis(
            segmentId: 'seg-1',
            turnId: 'turn-1',
            generationId: 3,
            frameIndex: 5,
            timestampMs: 100,
            revision: 2,
            text: 'Main road near school',
            normalizedText: 'Main road, near school.',
            isFinal: true,
          ),
        ),
        isTrue,
      );

      // Finalized segment is immutable even with higher revision.
      expect(
        assembler.apply(
          TranscriptHypothesis(
            segmentId: 'seg-1',
            turnId: 'turn-1',
            generationId: 3,
            frameIndex: 5,
            timestampMs: 100,
            revision: 3,
            text: 'Mutated final',
            isFinal: true,
          ),
        ),
        isFalse,
      );

      final snap = assembler.snapshot();
      expect(snap.verbatimText, 'Main road near school');
      expect(snap.normalizedText, 'Main road, near school.');
      expect(snap.interimText, 'drain blocked');
      expect(snap.displayText, 'Main road near school drain blocked');
      expect(snap.segments.first.segmentId, 'seg-1');
      expect(snap.segments.last.segmentId, 'seg-2');
      expect(snap.rejectedCount, 2);
    });
  });

  group('EndpointPolicy', () {
    const policy = EndpointPolicy();

    test('applies bounded command, normal, and incomplete windows', () {
      final cmdWait = policy.evaluate(
        const EndpointSignals(
          silenceMs: 200,
          isShortCompleteCommand: true,
          sensitivity: EndpointSensitivity.fast,
        ),
      );
      expect(cmdWait.decision, EndpointDecision.keepListening);
      expect(cmdWait.targetHangoverMs, inInclusiveRange(250, 400));

      final cmdCommit = policy.evaluate(
        const EndpointSignals(
          silenceMs: 400,
          isShortCompleteCommand: true,
          sensitivity: EndpointSensitivity.relaxed,
        ),
      );
      expect(cmdCommit.decision, EndpointDecision.commit);
      expect(cmdCommit.targetHangoverMs, 400);

      final normalWait = policy.evaluate(
        const EndpointSignals(
          silenceMs: 300,
          sensitivity: EndpointSensitivity.adaptive,
        ),
      );
      expect(normalWait.decision, EndpointDecision.keepListening);
      expect(normalWait.targetHangoverMs, inInclusiveRange(450, 700));

      final normalCommit = policy.evaluate(
        const EndpointSignals(
          silenceMs: 700,
          sensitivity: EndpointSensitivity.relaxed,
        ),
      );
      expect(normalCommit.decision, EndpointDecision.commit);
      expect(normalCommit.targetHangoverMs, 700);

      final incompleteWait = policy.evaluate(
        const EndpointSignals(
          silenceMs: 800,
          isIncomplete: true,
          sensitivity: EndpointSensitivity.relaxed,
        ),
      );
      expect(incompleteWait.decision, EndpointDecision.waitContinuation);
      expect(incompleteWait.targetHangoverMs, inInclusiveRange(900, 1500));

      final incompleteCap = policy.evaluate(
        const EndpointSignals(
          silenceMs: 1600,
          isIncomplete: true,
          sensitivity: EndpointSensitivity.relaxed,
        ),
      );
      expect(incompleteCap.decision, EndpointDecision.commit);
      expect(incompleteCap.targetHangoverMs, 1500);
      expect(incompleteCap.reason, 'max_hangover_reached');
    });
  });

  group('BargeInController', () {
    test('accepts repeated assistant words on near-end AEC confirmation', () {
      final controller = BargeInController();
      final duck = controller.evaluate(
        const BargeInInput(
          timestampMs: 1000,
          generationId: 1,
          energy: 0.45,
          nearEndSpeechProbability: 0.78,
          aecAvailable: true,
          assistantSpeaking: true,
          allowInterruptions: true,
          echoesAssistantWords: true,
        ),
      );
      expect(duck.action, BargeInAction.duck);

      final confirm = controller.evaluate(
        const BargeInInput(
          timestampMs: 1120,
          generationId: 1,
          energy: 0.50,
          nearEndSpeechProbability: 0.84,
          aecAvailable: true,
          assistantSpeaking: true,
          allowInterruptions: true,
          echoesAssistantWords: true,
        ),
      );
      expect(confirm.action, BargeInAction.confirmInterrupt);
      expect(confirm.reason, 'aec_near_end_confirmed');
    });

    test('ducks on transient noise and resumes playback when noise drops', () {
      final controller = BargeInController();
      final duck = controller.evaluate(
        const BargeInInput(
          timestampMs: 2000,
          generationId: 2,
          energy: 0.40,
          nearEndSpeechProbability: 0.2,
          aecAvailable: true,
          assistantSpeaking: true,
          allowInterruptions: true,
        ),
      );
      expect(duck.action, BargeInAction.duck);

      final resume = controller.evaluate(
        const BargeInInput(
          timestampMs: 2300,
          generationId: 2,
          energy: 0.05,
          nearEndSpeechProbability: 0.05,
          aecAvailable: true,
          assistantSpeaking: true,
          allowInterruptions: true,
        ),
      );
      expect(resume.action, BargeInAction.resumePlayback);
      expect(controller.stage, BargeInStage.idle);
      expect(controller.rejectedCount, 1);
    });

    test('confirms sustained energy when AEC is unavailable', () {
      final controller = BargeInController();
      expect(
        controller.evaluate(
          const BargeInInput(
            timestampMs: 3000,
            generationId: 3,
            energy: 0.65,
            nearEndSpeechProbability: 0.0,
            aecAvailable: false,
            assistantSpeaking: true,
            allowInterruptions: true,
          ),
        ).action,
        BargeInAction.duck,
      );
      final confirm = controller.evaluate(
        const BargeInInput(
          timestampMs: 3200,
          generationId: 3,
          energy: 0.68,
          nearEndSpeechProbability: 0.0,
          aecAvailable: false,
          assistantSpeaking: true,
          allowInterruptions: true,
        ),
      );
      expect(confirm.action, BargeInAction.confirmInterrupt);
      expect(confirm.reason, 'sustained_energy_confirmed');
    });
  });

  group('PlaybackController', () {
    test('plays in order, enforces bounded eviction, flushes only prior key, and tracks checkpoints', () {
      final gate = GenerationGate();
      final stoppedKeys = <GenerationKey>[];
      final queue = PlaybackController(
        gate: gate,
        maxPendingPhrases: 3,
        maxQueuedMs: 1000,
        onHardwareStop: stoppedKeys.add,
      );

      final g1 = gate.start();
      queue.enqueue(PlaybackPhrase(
        id: 'p1',
        generationKey: g1,
        sequence: 2,
        text: 'second',
        estimatedDurationMs: 250,
      ));
      queue.enqueue(PlaybackPhrase(
        id: 'p0',
        generationKey: g1,
        sequence: 1,
        text: 'first',
        estimatedDurationMs: 250,
      ));
      queue.enqueue(PlaybackPhrase(
        id: 'p2',
        generationKey: g1,
        sequence: 3,
        text: 'third',
        estimatedDurationMs: 250,
      ));
      queue.enqueue(PlaybackPhrase(
        id: 'p3',
        generationKey: g1,
        sequence: 4,
        text: 'fourth',
        estimatedDurationMs: 250,
      ));

      expect(queue.pendingCount, 3);
      expect(queue.evictedCount, 1);

      final active = queue.startNext();
      expect(active?.id, 'p1');
      expect(queue.markActiveCompleted('p1'), isTrue);

      final cp = queue.checkpoint(forGeneration: g1);
      expect(cp.playedIds, ['p1']);
      expect(cp.pendingIds, ['p2', 'p3']);
      expect(cp.remainingText, 'third fourth');

      // Start successor generation g2 before flushing g1.
      final g2 = gate.start();
      queue.enqueue(PlaybackPhrase(
        id: 'n1',
        generationKey: g2,
        sequence: 1,
        text: 'new reply',
        estimatedDurationMs: 300,
      ));

      final removed = queue.stopAndFlush(g1);
      expect(removed, 2);
      expect(stoppedKeys, [g1]);
      expect(queue.pendingCount, 1);
      expect(queue.startNext()?.id, 'n1');
    });
  });

  group('VoiceController (Riverpod)', () {
    test('keeps mic independent during AI researching/speaking and mute toggle', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final controller = container.read(voiceControllerProvider.notifier);
      final mic = _FakeAudioOwner('mic-1');
      expect(await controller.startSession(sessionId: 's1', micOwner: mic), isTrue);

      final key = controller.beginTurn(turnId: 't1')!;
      expect(controller.setAiState(AiState.researching, key: key), isTrue);
      var st = container.read(voiceControllerProvider);
      expect(st.mic, MicState.listening);
      expect(st.ai, AiState.researching);
      expect(st.deriveLegacyPhase(), LegacyVoicePhase.processing);

      expect(controller.setPlayState(PlayState.playing, key: key), isTrue);
      st = container.read(voiceControllerProvider);
      expect(st.mic, MicState.listening);
      expect(st.play, PlayState.playing);
      expect(st.deriveLegacyPhase(), LegacyVoicePhase.aiSpeaking);

      controller.setMuted(true);
      st = container.read(voiceControllerProvider);
      expect(st.isMuted, isTrue);
      expect(st.mic, MicState.muted);
      expect(st.play, PlayState.playing);

      controller.setMuted(false);
      st = container.read(voiceControllerProvider);
      expect(st.mic, MicState.listening);
      expect(st.play, PlayState.playing);
    });

    test('handles 10 rapid interruptions leaving only newest generation', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final controller = container.read(voiceControllerProvider.notifier);
      await controller.startSession(sessionId: 's-rapid');

      final keys = <GenerationKey>[controller.beginTurn(turnId: 't-0')!];
      for (var i = 1; i <= 10; i++) {
        keys.add(controller.interruptAndStartNext(turnId: 't-$i')!);
      }

      final newest = keys.last;
      for (var i = 0; i < keys.length - 1; i++) {
        expect(controller.gate.accepts(keys[i]), isFalse);
        expect(
          controller.setAiState(AiState.streaming, key: keys[i]),
          isFalse,
        );
      }
      expect(controller.gate.accepts(newest), isTrue);
      expect(container.read(voiceControllerProvider).activeGeneration, newest.generationId);
    });

    test('20 restarts reject previous callbacks and avoid concurrent mic owners', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final controller = container.read(voiceControllerProvider.notifier);
      final mic = _FakeAudioOwner('mic');
      GenerationKey? previous;
      for (var i = 0; i < 20; i++) {
        expect(await controller.startSession(sessionId: 's$i', micOwner: mic), isTrue);
        expect(await controller.startSession(sessionId: 'overlap'), isFalse);
        final key = controller.beginTurn(turnId: 'first')!;
        if (previous != null) {
          expect(controller.setAiState(AiState.streaming, key: previous), isFalse);
          expect(controller.setPlayState(PlayState.playing, key: previous), isFalse);
        }
        previous = key;
        await controller.endSession();
        expect(mic.stopCalls, i + 1);
      }
    });

    test('endSession locks out auto-restart and stale callbacks', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final controller = container.read(voiceControllerProvider.notifier);
      final mic = _FakeAudioOwner('mic-end');
      await controller.startSession(sessionId: 's-end', micOwner: mic);
      final key = controller.beginTurn(turnId: 't-end')!;

      await controller.endSession();
      expect(mic.stopCalls, 1);
      expect(controller.canAutoRestart(), isFalse);
      expect(controller.beginTurn(turnId: 't-after'), isNull);
      expect(controller.setPlayState(PlayState.playing, key: key), isFalse);
      expect(container.read(voiceControllerProvider).session, SessionState.ended);
      expect(
        container.read(voiceControllerProvider).deriveLegacyPhase(),
        LegacyVoicePhase.idle,
      );
    });
  });

  group('VoiceCapabilities', () {
    test('defaults conservatively to false for missing or non-boolean flags', () {
      const empty = VoiceCapabilities.conservative();
      expect(empty.realtimeDuplexReady, isFalse);
      expect(empty.serverSttAvailable, isFalse);
      expect(empty.serverTtsAvailable, isFalse);

      final malformed = VoiceCapabilities.fromJson(<String, dynamic>{
        'realtimeDuplexReady': 'true',
        'serverSttAvailable': 1,
        'serverTtsAvailable': null,
      });
      expect(malformed.realtimeDuplexReady, isFalse);
      expect(malformed.serverSttAvailable, isFalse);
      expect(malformed.serverTtsAvailable, isFalse);

      final confirmed = VoiceCapabilities.fromJson(<String, dynamic>{
        'realtime_duplex_ready': true,
        'server_stt_available': true,
        'server_tts_available': false,
        'transport': 'livekit',
        'supported_languages': <String>['mr', 'hi', 'en'],
      });
      expect(confirmed.realtimeDuplexReady, isTrue);
      expect(confirmed.serverSttAvailable, isTrue);
      expect(confirmed.serverTtsAvailable, isFalse);
      expect(confirmed.transport, 'livekit');
      expect(confirmed.supportedLanguages, ['mr', 'hi', 'en']);
    });
  });

  group('VoiceTrace & VoiceMetrics privacy/allowlists', () {
    test('tracks monotonic stage deltas and strips non-allowlisted values', () {
      final captured = <({String event, Map<String, dynamic> tags})>[];
      VoiceMetrics.debugSink = (event, tags) {
        captured.add((event: event, tags: tags));
      };
      addTearDown(() => VoiceMetrics.debugSink = null);

      final trace = VoiceTrace()..start();
      final t0 = trace.mark(VoiceStage.vadOnset);
      final t1 = trace.mark(VoiceStage.audibleStop);
      expect(t1, greaterThanOrEqualTo(t0));
      expect(trace.elapsedBetween(VoiceStage.vadOnset, VoiceStage.audibleStop),
          greaterThanOrEqualTo(0));

      trace.emitStageMetric(
        VoiceStage.audibleStop,
        engine: 'livekit',
        language: 'mr',
        failure: 'route_change',
        staleDropped: 2,
        bargeInRejected: true,
      );
      VoiceMetrics.record(
        'test_sanitize',
        engine: 'user raw transcript secret',
        failure: 'phone +91 9999999999',
        stage: 'private utterance',
      );

      expect(captured.length, 2);
      expect(captured[0].tags['engine'], 'livekit');
      expect(captured[0].tags['failure'], 'route_change');
      expect(captured[0].tags['stage'], 'audible_stop');
      expect(captured[0].tags['stale_dropped'], 2);
      expect(captured[0].tags['barge_in_rejected'], isTrue);

      expect(captured[1].tags['engine'], 'cloud');
      expect(captured[1].tags['failure'], 'unavailable');
      expect(captured[1].tags['stage'], 'unknown');
    });
  });
}
