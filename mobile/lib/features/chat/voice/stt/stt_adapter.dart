import 'dart:async';

import 'package:flutter/foundation.dart';

/// Honest capability description for a speech-to-text adapter.
///
/// Distinguishes true streaming interim hypotheses from final-only engines.
@immutable
class SttCapabilities {
  const SttCapabilities({
    required this.engineId,
    required this.supportsStreamingPartials,
    this.supportsMultiLanguage = false,
    this.supportsConfidence = false,
    this.supportsWordTimestamps = false,
    this.isLocal = false,
  });

  final String engineId;
  final bool supportsStreamingPartials;
  final bool supportsMultiLanguage;
  final bool supportsConfidence;
  final bool supportsWordTimestamps;
  final bool isLocal;
}

/// Immutable speech recognition hypothesis emitted by an [SttAdapter].
///
/// Keeps raw [text] (verbatim) strictly separate from [normalizedText].
@immutable
class TranscriptHypothesis {
  TranscriptHypothesis({
    required this.segmentId,
    required this.turnId,
    required this.generationId,
    required this.frameIndex,
    required this.timestampMs,
    required this.revision,
    required this.text,
    this.normalizedText,
    required this.isFinal,
    this.confidence,
    this.languageCode,
    List<String> alternatives = const <String>[],
  }) : alternatives = List<String>.unmodifiable(alternatives);

  final String segmentId;
  final String turnId;
  final int generationId;
  final int frameIndex;
  final int timestampMs;
  final int revision;
  final String text;
  final String? normalizedText;
  final bool isFinal;
  final double? confidence;
  final String? languageCode;
  final List<String> alternatives;
}

/// Pure Dart interface implemented by concrete STT adapters (local or remote).
abstract interface class SttAdapter {
  SttCapabilities get capabilities;

  Stream<TranscriptHypothesis> get hypotheses;

  Future<void> start({
    required String turnId,
    required int generationId,
    required String languageCode,
  });

  Future<void> pushAudioFrame(Uint8List pcm16Frame640);

  Future<void> finalizeTurn();

  Future<void> cancel();

  Future<void> dispose();
}
