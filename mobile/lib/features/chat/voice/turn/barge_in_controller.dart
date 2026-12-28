import 'package:flutter/foundation.dart';

enum BargeInStage {
  idle,
  ducked,
  confirmed,
}

enum BargeInAction {
  none,
  duck,
  confirmInterrupt,
  resumePlayback,
}

@immutable
class BargeInInput {
  const BargeInInput({
    required this.timestampMs,
    required this.generationId,
    required this.energy,
    required this.nearEndSpeechProbability,
    required this.aecAvailable,
    required this.assistantSpeaking,
    required this.allowInterruptions,
    this.echoesAssistantWords = false,
  });

  final int timestampMs;
  final int generationId;
  final double energy;
  final double nearEndSpeechProbability;
  final bool aecAvailable;
  final bool assistantSpeaking;
  final bool allowInterruptions;

  /// Informational flag only: genuine near-end AEC-confirmed speech is NEVER
  /// rejected solely because the user repeated words spoken by the assistant.
  final bool echoesAssistantWords;
}

@immutable
class BargeInResult {
  const BargeInResult({
    required this.action,
    required this.stage,
    required this.generationId,
    required this.reason,
  });

  final BargeInAction action;
  final BargeInStage stage;
  final int generationId;
  final String reason;
}

/// Two-stage echo-aware barge-in controller.
///
/// Stage 1 ducks playback on uncertain onset. Stage 2 confirms interruption
/// on near-end AEC-backed speech or sustained energy, and resumes playback
/// cleanly if transient noise drops while the generation is unchanged.
class BargeInController {
  BargeInController({
    this.duckThreshold = 0.35,
    this.confirmNearEndThreshold = 0.62,
    this.confirmEnergyThreshold = 0.55,
    this.confirmSustainMs = 180,
    this.resumeSilenceMs = 260,
    this.duckGain = 0.25,
  });

  final double duckThreshold;
  final double confirmNearEndThreshold;
  final double confirmEnergyThreshold;
  final int confirmSustainMs;
  final int resumeSilenceMs;
  final double duckGain;

  BargeInStage _stage = BargeInStage.idle;
  int? _activeGenerationId;
  int _candidateStartMs = 0;
  int _lastAboveThresholdMs = 0;
  int _rejectedCount = 0;

  BargeInStage get stage => _stage;
  int? get activeGenerationId => _activeGenerationId;
  int get rejectedCount => _rejectedCount;

  BargeInResult evaluate(BargeInInput input) {
    if (!input.assistantSpeaking) {
      reset();
      return BargeInResult(
        action: BargeInAction.none,
        stage: _stage,
        generationId: input.generationId,
        reason: 'not_speaking',
      );
    }
    if (!input.allowInterruptions) {
      if (_stage != BargeInStage.idle) {
        final prevGen = _activeGenerationId;
        reset();
        if (prevGen == input.generationId) {
          return BargeInResult(
            action: BargeInAction.resumePlayback,
            stage: _stage,
            generationId: input.generationId,
            reason: 'disabled',
          );
        }
      }
      return BargeInResult(
        action: BargeInAction.none,
        stage: _stage,
        generationId: input.generationId,
        reason: 'disabled',
      );
    }

    final generationChanged = _activeGenerationId != null &&
        _activeGenerationId != input.generationId;
    if (generationChanged) {
      _stage = BargeInStage.idle;
      _activeGenerationId = input.generationId;
      _candidateStartMs = 0;
      _lastAboveThresholdMs = 0;
    } else {
      _activeGenerationId ??= input.generationId;
    }

    final energy = input.energy.clamp(0.0, 1.0);
    final nearEnd = input.nearEndSpeechProbability.clamp(0.0, 1.0);
    final hasOnsetSignal =
        energy >= duckThreshold || (input.aecAvailable && nearEnd >= duckThreshold);

    if (_stage == BargeInStage.confirmed) {
      return BargeInResult(
        action: BargeInAction.none,
        stage: _stage,
        generationId: input.generationId,
        reason: 'already_confirmed',
      );
    }

    if (_stage == BargeInStage.idle) {
      if (!hasOnsetSignal) {
        return BargeInResult(
          action: BargeInAction.none,
          stage: _stage,
          generationId: input.generationId,
          reason: generationChanged ? 'generation_changed' : 'below_threshold',
        );
      }
      _stage = BargeInStage.ducked;
      _candidateStartMs = input.timestampMs;
      _lastAboveThresholdMs = input.timestampMs;
      return BargeInResult(
        action: BargeInAction.duck,
        stage: _stage,
        generationId: input.generationId,
        reason: 'onset_duck',
      );
    }

    // Stage == ducked.
    if (hasOnsetSignal) {
      _lastAboveThresholdMs = input.timestampMs;
      final sustainedMs = input.timestampMs - _candidateStartMs;

      // Never suppress genuine near-end AEC-confirmed speech due to word overlap.
      if (input.aecAvailable &&
          nearEnd >= confirmNearEndThreshold &&
          sustainedMs >= (confirmSustainMs ~/ 2)) {
        _stage = BargeInStage.confirmed;
        return BargeInResult(
          action: BargeInAction.confirmInterrupt,
          stage: _stage,
          generationId: input.generationId,
          reason: 'aec_near_end_confirmed',
        );
      }

      if (energy >= confirmEnergyThreshold && sustainedMs >= confirmSustainMs) {
        _stage = BargeInStage.confirmed;
        return BargeInResult(
          action: BargeInAction.confirmInterrupt,
          stage: _stage,
          generationId: input.generationId,
          reason: 'sustained_energy_confirmed',
        );
      }

      return BargeInResult(
        action: BargeInAction.none,
        stage: _stage,
        generationId: input.generationId,
        reason: 'onset_duck',
      );
    }

    final quietMs = input.timestampMs - _lastAboveThresholdMs;
    if (quietMs >= resumeSilenceMs) {
      _stage = BargeInStage.idle;
      _rejectedCount += 1;
      return BargeInResult(
        action: BargeInAction.resumePlayback,
        stage: _stage,
        generationId: input.generationId,
        reason: 'transient_noise_resumed',
      );
    }

    return BargeInResult(
      action: BargeInAction.none,
      stage: _stage,
      generationId: input.generationId,
      reason: 'awaiting_confirm',
    );
  }

  void reset() {
    _stage = BargeInStage.idle;
    _activeGenerationId = null;
    _candidateStartMs = 0;
    _lastAboveThresholdMs = 0;
  }
}
