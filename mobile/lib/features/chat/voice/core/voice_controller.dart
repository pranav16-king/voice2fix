import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/voice_metrics.dart';
import '../diagnostics/voice_trace.dart';
import '../playback/playback_controller.dart';
import '../stt/stt_adapter.dart';
import '../stt/transcript_assembler.dart';
import '../turn/barge_in_controller.dart';
import '../turn/endpoint_policy.dart';
import 'event_envelope.dart';
import 'generation_gate.dart';
import 'voice_capabilities.dart';
import 'voice_state.dart';

final voiceControllerProvider =
    NotifierProvider<VoiceController, VoiceState>(VoiceController.new);

/// Pure-Dart Riverpod orchestrator tying together independent multi-dimensional
/// [VoiceState], synchronous [GenerationGate], serialized [AudioLease],
/// [TranscriptAssembler], [EndpointPolicy], [BargeInController],
/// [PlaybackController], [EventOrderGuard], [VoiceTrace], and
/// [VoiceCapabilities].
class VoiceController extends Notifier<VoiceState> {
  GenerationGate _gate = GenerationGate();
  final AudioLease _audioLease = AudioLease();
  final TranscriptAssembler _transcriptAssembler = TranscriptAssembler();
  final EndpointPolicy _endpointPolicy = const EndpointPolicy();
  final BargeInController _bargeInController = BargeInController();
  late final PlaybackController _playbackController;
  EventOrderGuard _eventGuard = EventOrderGuard(sessionId: '', epoch: 1);
  final VoiceTrace _trace = VoiceTrace();
  VoiceCapabilities _capabilities = const VoiceCapabilities.conservative();
  bool _initialized = false;

  GenerationGate get gate => _gate;
  AudioLease get audioLease => _audioLease;
  TranscriptAssembler get transcriptAssembler => _transcriptAssembler;
  EndpointPolicy get endpointPolicy => _endpointPolicy;
  BargeInController get bargeInController => _bargeInController;
  PlaybackController get playbackController => _playbackController;
  EventOrderGuard get eventGuard => _eventGuard;
  VoiceTrace get trace => _trace;
  VoiceCapabilities get capabilities => _capabilities;

  @override
  VoiceState build() {
    if (!_initialized) {
      _initialized = true;
      _playbackController = PlaybackController(
        gate: _gate,
        onOverflow: (_) {
          VoiceMetrics.record('playback_overflow', failure: 'overflow');
        },
      );
    }
    ref.onDispose(() {
      _gate.end();
      _playbackController.flushAll();
      _bargeInController.reset();
      _trace.reset();
      unawaited(_audioLease.release());
    });
    return const VoiceState();
  }

  void applyCapabilities(VoiceCapabilities capabilities) {
    _capabilities = capabilities;
  }

  /// Starts a live voice session with a fresh [GenerationGate] and
  /// [EventOrderGuard]. Refuses to restart while an active session is ending.
  Future<bool> startSession({
    required String sessionId,
    AudioOwner? micOwner,
    int initialEpoch = 1,
  }) async {
    if (sessionId.trim().isEmpty || initialEpoch < 1 ||
        state.session == SessionState.active || state.session == SessionState.ending) {
      return false;
    }

    // A reopened controller must never accept callbacks from an older session
    // whose first turn also had generation 1.
    final epoch = initialEpoch < _gate.epoch ? _gate.epoch : initialEpoch;
    _gate = GenerationGate(initialEpoch: epoch);
    _playbackController
      ..attachGate(_gate)
      ..clearCheckpoint();
    _eventGuard = EventOrderGuard(sessionId: sessionId, epoch: epoch);
    _bargeInController.reset();
    _trace.reset();
    _transcriptAssembler.reset(turnId: '', generationId: 0);

    state = state.copyWith(
      session: SessionState.active,
      link: LinkState.connecting,
      mic: micOwner == null ? MicState.listening : MicState.starting,
      asr: AsrState.idle,
      ai: AiState.idle,
      play: PlayState.idle,
      isMuted: false,
      activeGeneration: 0,
      clearActiveTurnId: true,
      clearErrorCode: true,
    );

    if (micOwner != null) {
      final acquired = await _audioLease.acquire(micOwner);
      if (!ref.mounted || _gate.isEnded) {
        await _audioLease.release(micOwner);
        return false;
      }
      if (!acquired) {
        _gate.end();
        final failure = _audioLease.isPoisoned ? 'mic_busy' : 'unavailable';
        VoiceMetrics.record('mic_failure', failure: failure);
        state = state.copyWith(
          link: LinkState.failed,
          mic: MicState.unavailable,
          session: SessionState.error,
          activeErrorCode: failure,
        );
        return false;
      }
    }

    if (!ref.mounted || _gate.isEnded) {
      return false;
    }

    state = state.copyWith(
      link: LinkState.connected,
      mic: state.isMuted ? MicState.muted : MicState.listening,
      session: SessionState.active,
    );
    return true;
  }

  /// Synchronously starts a new turn generation, invalidating and flushing any
  /// prior active generation without touching [VoiceState.mic].
  GenerationKey? beginTurn({required String turnId}) {
    if (state.session != SessionState.active || _gate.isEnded) {
      return null;
    }
    final previousKey = _gate.key;
    final nextKey = _gate.start();
    if (previousKey != null) {
      _playbackController.stopAndFlush(previousKey);
    }
    _eventGuard.advanceMinGeneration(nextKey.generationId);
    _transcriptAssembler.reset(
      turnId: turnId,
      generationId: nextKey.generationId,
    );
    _bargeInController.reset();
    _trace.start();

    state = state.copyWith(
      activeGeneration: nextKey.generationId,
      activeTurnId: turnId,
      ai: AiState.idle,
      play: PlayState.idle,
      asr: AsrState.idle,
      hasPendingContinuation: false,
      clearErrorCode: true,
    );
    return nextKey;
  }

  /// Toggles microphone mute independently of playback, AI, and link state.
  void setMuted(bool muted) {
    if (state.session != SessionState.active) return;
    final nextMic = muted
        ? (state.mic == MicState.listening ? MicState.muted : state.mic)
        : (state.mic == MicState.muted ? MicState.listening : state.mic);
    state = state.copyWith(isMuted: muted, mic: nextMic);
  }

  /// Updates [VoiceState.ai] independently without stopping mic capture.
  bool setAiState(AiState aiState, {GenerationKey? key}) {
    if (key != null && !_gate.accepts(key)) {
      return false;
    }
    if (_gate.isEnded) return false;
    if (aiState == AiState.streaming &&
        _trace.stageMs(VoiceStage.llmFirstToken) == null) {
      _trace.mark(VoiceStage.llmFirstToken);
    }
    state = state.copyWith(ai: aiState);
    return true;
  }

  /// Updates [VoiceState.play] independently without stopping mic capture.
  bool setPlayState(PlayState playState, {GenerationKey? key}) {
    if (key != null && !_gate.accepts(key)) {
      return false;
    }
    if (_gate.isEnded) return false;
    if (playState == PlayState.playing &&
        _trace.stageMs(VoiceStage.deviceFirstAudio) == null) {
      _trace.mark(VoiceStage.deviceFirstAudio);
    }
    state = state.copyWith(play: playState);
    return true;
  }

  bool updateOperation(OperationState operation) {
    if (state.session == SessionState.ended) return false;
    state = state.copyWith(operation: operation);
    return true;
  }

  bool ingestEvent(VoiceEventEnvelope envelope) {
    if (_gate.isEnded) return false;
    final decision = _eventGuard.validate(envelope);
    if (!decision.accepted) {
      VoiceMetrics.record(
        'stale_event',
        staleDropped: _eventGuard.droppedCount,
      );
      return false;
    }
    if (envelope.type == VoiceEventType.vadOnset) {
      _trace.mark(VoiceStage.vadOnset);
      state = state.copyWith(asr: AsrState.hearingSpeech);
    }
    return true;
  }

  bool ingestHypothesis(TranscriptHypothesis hypothesis) {
    final activeKey = _gate.key;
    if (_gate.isEnded ||
        activeKey == null ||
        hypothesis.generationId != activeKey.generationId) {
      return false;
    }
    final applied = _transcriptAssembler.apply(hypothesis);
    if (!applied) return false;

    if (hypothesis.isFinal) {
      _trace.mark(VoiceStage.sttFinal);
      state = state.copyWith(asr: AsrState.finalizing);
    } else {
      state = state.copyWith(asr: AsrState.interim);
    }
    return true;
  }

  EndpointEvaluation evaluateEndpoint(EndpointSignals signals) {
    final evaluation = _endpointPolicy.evaluate(signals);
    if (evaluation.decision == EndpointDecision.commit) {
      _trace.mark(VoiceStage.endpoint);
    } else if (evaluation.decision == EndpointDecision.waitContinuation) {
      state = state.copyWith(hasPendingContinuation: true);
    }
    return evaluation;
  }

  BargeInResult processBargeIn(BargeInInput input) {
    final activeKey = _gate.key;
    if (_gate.isEnded ||
        activeKey == null ||
        input.generationId != activeKey.generationId) {
      return BargeInResult(
        action: BargeInAction.none,
        stage: _bargeInController.stage,
        generationId: input.generationId,
        reason: 'generation_changed',
      );
    }

    final result = _bargeInController.evaluate(input);
    switch (result.action) {
      case BargeInAction.duck:
        if (state.play == PlayState.playing) {
          state = state.copyWith(play: PlayState.ducked);
        }
      case BargeInAction.resumePlayback:
        if (state.play == PlayState.ducked && _gate.accepts(activeKey)) {
          state = state.copyWith(play: PlayState.playing);
        }
        VoiceMetrics.record('barge_in', bargeInRejected: true);
      case BargeInAction.confirmInterrupt:
        interruptCurrentGeneration();
      case BargeInAction.none:
        break;
    }
    return result;
  }

  /// Synchronously stops playback for the active generation and supersedes it
  /// while keeping [VoiceState.mic] state untouched.
  GenerationKey? interruptCurrentGeneration() {
    if (_gate.isEnded) return null;
    final previousKey = _gate.supersede();
    if (previousKey != null) {
      _playbackController.stopAndFlush(previousKey);
    }
    _trace.mark(VoiceStage.audibleStop);
    _bargeInController.reset();
    state = state.copyWith(
      ai: AiState.interrupted,
      play: PlayState.idle,
    );
    return previousKey;
  }

  /// Atomically interrupts the prior generation and starts a fresh successor
  /// turn generation, ensuring only the newest generation remains accepted.
  GenerationKey? interruptAndStartNext({required String turnId}) {
    if (_gate.isEnded || state.session != SessionState.active) {
      return null;
    }
    interruptCurrentGeneration();
    return beginTurn(turnId: turnId);
  }

  /// Attempts to auto-restart listening after transient recovery.
  /// Always returns `false` once [endSession] has been called.
  bool canAutoRestart() =>
      !_gate.isEnded && state.session == SessionState.active;

  /// Terminally ends the active session, locks out [gate], flushes playback,
  /// and releases the microphone lease.
  Future<void> endSession() async {
    if (state.session == SessionState.ending || state.session == SessionState.ended) return;
    state = state.copyWith(
      session: SessionState.ending,
      mic: MicState.stopping,
      play: PlayState.stopping,
    );
    _gate.end();
    _playbackController.flushAll();
    _bargeInController.reset();
    _trace.reset();
    await _audioLease.release();
    if (!ref.mounted) return;
    state = state.copyWith(
      session: SessionState.ended,
      link: LinkState.disconnected,
      mic: MicState.off,
      isMuted: false,
      asr: AsrState.idle,
      ai: AiState.idle,
      play: PlayState.idle,
      hasPendingContinuation: false,
      clearActiveTurnId: true,
    );
  }
}
