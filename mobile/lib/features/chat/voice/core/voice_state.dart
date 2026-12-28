import 'package:flutter/foundation.dart';

/// Independent transport/connection lifecycle state for live voice.
enum LinkState {
  disconnected,
  connecting,
  connected,
  degraded,
  reconnecting,
  failed,
}

/// Independent microphone capture lifecycle state.
enum MicState {
  off,
  starting,
  listening,
  muted,
  unavailable,
  permissionDenied,
  stopping,
}

/// Independent speech recognition lifecycle state.
enum AsrState {
  idle,
  hearingSpeech,
  interim,
  finalizing,
  unavailable,
  error,
}

/// Independent assistant reasoning/generation lifecycle state.
enum AiState {
  idle,
  thinking,
  researching,
  streaming,
  interrupted,
  error,
}

/// Independent audio output playback lifecycle state.
enum PlayState {
  idle,
  buffering,
  playing,
  ducked,
  paused,
  stopping,
  error,
}

/// Independent overall conversation session state.
enum SessionState {
  idle,
  active,
  ending,
  ended,
  error,
}

/// Independent non-voice side-effect operation state.
enum OperationState {
  none,
  savingDraft,
  confirming,
  modifying,
  locating,
}

/// 1-to-1 mirror of the legacy UI `VoiceConversationPhase` enum so the new
/// multi-dimensional [VoiceState] stays decoupled from `chat_provider.dart`.
enum LegacyVoicePhase {
  idle,
  connecting,
  listening,
  userSpeaking,
  waitingForContinuation,
  finalizingTranscript,
  validatingLanguage,
  processing,
  aiSpeaking,
  interrupted,
  reconnecting,
  error,
}

/// Immutable multi-dimensional state for concurrent full-duplex voice.
///
/// Each dimension evolves independently so, for example, [mic] can remain
/// [MicState.listening] while [ai] is [AiState.researching] or [play] is
/// [PlayState.playing], and [isMuted] can toggle without touching playback.
@immutable
class VoiceState {
  const VoiceState({
    this.link = LinkState.disconnected,
    this.mic = MicState.off,
    this.asr = AsrState.idle,
    this.ai = AiState.idle,
    this.play = PlayState.idle,
    this.session = SessionState.idle,
    this.operation = OperationState.none,
    this.activeGeneration = 0,
    this.activeTurnId,
    this.hasPendingContinuation = false,
    this.isMuted = false,
    this.activeErrorCode,
  });

  final LinkState link;
  final MicState mic;
  final AsrState asr;
  final AiState ai;
  final PlayState play;
  final SessionState session;
  final OperationState operation;
  final int activeGeneration;
  final String? activeTurnId;
  final bool hasPendingContinuation;
  final bool isMuted;
  final String? activeErrorCode;

  bool get isMicActive => mic == MicState.listening || mic == MicState.muted;

  VoiceState copyWith({
    LinkState? link,
    MicState? mic,
    AsrState? asr,
    AiState? ai,
    PlayState? play,
    SessionState? session,
    OperationState? operation,
    int? activeGeneration,
    String? activeTurnId,
    bool clearActiveTurnId = false,
    bool? hasPendingContinuation,
    bool? isMuted,
    String? activeErrorCode,
    bool clearErrorCode = false,
  }) {
    return VoiceState(
      link: link ?? this.link,
      mic: mic ?? this.mic,
      asr: asr ?? this.asr,
      ai: ai ?? this.ai,
      play: play ?? this.play,
      session: session ?? this.session,
      operation: operation ?? this.operation,
      activeGeneration: activeGeneration ?? this.activeGeneration,
      activeTurnId:
          clearActiveTurnId ? null : (activeTurnId ?? this.activeTurnId),
      hasPendingContinuation:
          hasPendingContinuation ?? this.hasPendingContinuation,
      isMuted: isMuted ?? this.isMuted,
      activeErrorCode:
          clearErrorCode ? null : (activeErrorCode ?? this.activeErrorCode),
    );
  }

  /// Derives the single legacy phase for existing UI widgets without
  /// collapsing the underlying concurrent dimensions.
  LegacyVoicePhase deriveLegacyPhase() {
    if (link == LinkState.reconnecting) {
      return LegacyVoicePhase.reconnecting;
    }
    if (link == LinkState.failed ||
        mic == MicState.permissionDenied ||
        mic == MicState.unavailable ||
        asr == AsrState.error ||
        ai == AiState.error ||
        play == PlayState.error ||
        session == SessionState.error) {
      return LegacyVoicePhase.error;
    }
    if (link == LinkState.connecting || mic == MicState.starting) {
      return LegacyVoicePhase.connecting;
    }
    if (session == SessionState.ended) {
      return LegacyVoicePhase.idle;
    }
    if (ai == AiState.interrupted) {
      return LegacyVoicePhase.interrupted;
    }
    if (play == PlayState.playing ||
        play == PlayState.ducked ||
        play == PlayState.buffering) {
      return LegacyVoicePhase.aiSpeaking;
    }
    if (ai == AiState.thinking ||
        ai == AiState.researching ||
        ai == AiState.streaming) {
      return LegacyVoicePhase.processing;
    }
    if (asr == AsrState.finalizing) {
      return LegacyVoicePhase.finalizingTranscript;
    }
    if (asr == AsrState.hearingSpeech || asr == AsrState.interim) {
      return LegacyVoicePhase.userSpeaking;
    }
    if (hasPendingContinuation && mic == MicState.listening) {
      return LegacyVoicePhase.waitingForContinuation;
    }
    if (mic == MicState.listening) {
      return LegacyVoicePhase.listening;
    }
    return LegacyVoicePhase.idle;
  }

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is VoiceState &&
        other.link == link &&
        other.mic == mic &&
        other.asr == asr &&
        other.ai == ai &&
        other.play == play &&
        other.session == session &&
        other.operation == operation &&
        other.activeGeneration == activeGeneration &&
        other.activeTurnId == activeTurnId &&
        other.hasPendingContinuation == hasPendingContinuation &&
        other.isMuted == isMuted &&
        other.activeErrorCode == activeErrorCode;
  }

  @override
  int get hashCode => Object.hash(
        link,
        mic,
        asr,
        ai,
        play,
        session,
        operation,
        activeGeneration,
        activeTurnId,
        hasPendingContinuation,
        isMuted,
        activeErrorCode,
      );
}
