import 'package:flutter/foundation.dart';

/// Sensitivity tier governing adaptive endpoint silence windows.
enum EndpointSensitivity {
  fast,
  adaptive,
  relaxed,
}

enum EndpointDecision {
  keepListening,
  waitContinuation,
  commit,
}

/// Structured acoustic and semantic signals for adaptive endpointing.
/// Contains zero lexical word/phrase lists.
@immutable
class EndpointSignals {
  const EndpointSignals({
    required this.silenceMs,
    this.speechDurationMs = 0,
    this.isIncomplete = false,
    this.isShortCompleteCommand = false,
    this.userTrailingPauseDetected = false,
    this.sensitivity = EndpointSensitivity.adaptive,
  });

  final int silenceMs;
  final int speechDurationMs;
  final bool isIncomplete;
  final bool isShortCompleteCommand;
  final bool userTrailingPauseDetected;
  final EndpointSensitivity sensitivity;
}

@immutable
class EndpointEvaluation {
  const EndpointEvaluation({
    required this.decision,
    required this.targetHangoverMs,
    required this.reason,
  });

  final EndpointDecision decision;
  final int targetHangoverMs;
  final String reason;
}

/// Pure adaptive endpoint evaluator driven strictly by structured VAD and
/// semantic completeness flags (no hardcoded phrase or word lists).
///
/// Window bounds:
/// - Short complete command: 250-400 ms
/// - Normal utterance: 450-700 ms
/// - Incomplete utterance (bounded hangover): 900-1500 ms
class EndpointPolicy {
  const EndpointPolicy({
    this.minCommandMs = 250,
    this.maxCommandMs = 400,
    this.minNormalMs = 450,
    this.maxNormalMs = 700,
    this.minIncompleteMs = 900,
    this.maxIncompleteMs = 1500,
  })  : assert(minCommandMs >= 250 && maxCommandMs <= 400 && minCommandMs <= maxCommandMs),
        assert(minNormalMs >= 450 && maxNormalMs <= 700 && minNormalMs <= maxNormalMs),
        assert(minIncompleteMs >= 900 &&
            maxIncompleteMs <= 1500 &&
            minIncompleteMs <= maxIncompleteMs);

  final int minCommandMs;
  final int maxCommandMs;
  final int minNormalMs;
  final int maxNormalMs;
  final int minIncompleteMs;
  final int maxIncompleteMs;

  EndpointEvaluation evaluate(EndpointSignals signals) {
    final silenceMs = signals.silenceMs < 0 ? 0 : signals.silenceMs;

    if (signals.isIncomplete || signals.userTrailingPauseDetected) {
      final target = _selectWindow(
        minIncompleteMs,
        maxIncompleteMs,
        signals.sensitivity,
      );
      if (silenceMs >= maxIncompleteMs) {
        return EndpointEvaluation(
          decision: EndpointDecision.commit,
          targetHangoverMs: maxIncompleteMs,
          reason: 'max_hangover_reached',
        );
      }
      if (silenceMs >= target) {
        return EndpointEvaluation(
          decision: EndpointDecision.commit,
          targetHangoverMs: target,
          reason: 'incomplete_hangover',
        );
      }
      return EndpointEvaluation(
        decision: EndpointDecision.waitContinuation,
        targetHangoverMs: target,
        reason: 'incomplete_hangover',
      );
    }

    if (signals.isShortCompleteCommand) {
      final target = _selectWindow(
        minCommandMs,
        maxCommandMs,
        signals.sensitivity,
      );
      if (silenceMs >= target) {
        return EndpointEvaluation(
          decision: EndpointDecision.commit,
          targetHangoverMs: target,
          reason: 'command_window',
        );
      }
      return EndpointEvaluation(
        decision: EndpointDecision.keepListening,
        targetHangoverMs: target,
        reason: 'awaiting_silence',
      );
    }

    final target = _selectWindow(
      minNormalMs,
      maxNormalMs,
      signals.sensitivity,
    );
    if (silenceMs >= target) {
      return EndpointEvaluation(
        decision: EndpointDecision.commit,
        targetHangoverMs: target,
        reason: 'normal_window',
      );
    }
    return EndpointEvaluation(
      decision: EndpointDecision.keepListening,
      targetHangoverMs: target,
      reason: 'awaiting_silence',
    );
  }

  int _selectWindow(int minMs, int maxMs, EndpointSensitivity sensitivity) {
    return switch (sensitivity) {
      EndpointSensitivity.fast => minMs,
      EndpointSensitivity.adaptive => (minMs + maxMs) ~/ 2,
      EndpointSensitivity.relaxed => maxMs,
    };
  }
}
