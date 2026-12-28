import 'package:flutter/foundation.dart';

import 'stt_adapter.dart';

/// Immutable assembled transcript segment.
@immutable
class TranscriptSegment {
  const TranscriptSegment({
    required this.segmentId,
    required this.frameIndex,
    required this.timestampMs,
    required this.revision,
    required this.verbatimText,
    this.normalizedText,
    required this.isFinal,
    this.confidence,
    this.languageCode,
  });

  final String segmentId;
  final int frameIndex;
  final int timestampMs;
  final int revision;
  final String verbatimText;
  final String? normalizedText;
  final bool isFinal;
  final double? confidence;
  final String? languageCode;
}

/// Immutable view of the current turn's ordered transcript.
@immutable
class TranscriptSnapshot {
  const TranscriptSnapshot({
    required this.turnId,
    required this.generationId,
    required this.verbatimText,
    required this.normalizedText,
    required this.interimText,
    required this.displayText,
    required this.segments,
    required this.acceptedCount,
    required this.rejectedCount,
  });

  final String turnId;
  final int generationId;
  final String verbatimText;
  final String normalizedText;
  final String interimText;
  final String displayText;
  final List<TranscriptSegment> segments;
  final int acceptedCount;
  final int rejectedCount;
}

/// Frame-index/timestamp-ordered, revision-monotonic transcript assembler.
///
/// Interim hypotheses replace prior interim text for the same segment ID
/// instead of appending duplicates. Final segments are immutable, and raw
/// verbatim text is kept strictly separate from normalized display text.
class TranscriptAssembler {
  TranscriptAssembler({
    String turnId = '',
    int generationId = 0,
  })  : _turnId = turnId,
        _generationId = generationId;

  String _turnId;
  int _generationId;
  final Map<String, TranscriptSegment> _segments = <String, TranscriptSegment>{};
  int _acceptedCount = 0;
  int _rejectedCount = 0;

  String get turnId => _turnId;
  int get generationId => _generationId;

  bool apply(TranscriptHypothesis hypothesis) {
    if (hypothesis.turnId != _turnId ||
        hypothesis.generationId != _generationId) {
      _rejectedCount += 1;
      return false;
    }
    if (hypothesis.segmentId.isEmpty) {
      _rejectedCount += 1;
      return false;
    }
    final existing = _segments[hypothesis.segmentId];
    if (existing != null) {
      // Finalized segments are strictly immutable.
      if (existing.isFinal) {
        _rejectedCount += 1;
        return false;
      }
      // Revisions must advance monotonically for the same segment.
      if (hypothesis.revision <= existing.revision) {
        _rejectedCount += 1;
        return false;
      }
      // Reject regressed interim frame positions.
      if (!hypothesis.isFinal && hypothesis.frameIndex < existing.frameIndex) {
        _rejectedCount += 1;
        return false;
      }
    }
    if (hypothesis.text.trim().isEmpty && existing == null) {
      _rejectedCount += 1;
      return false;
    }

    _segments[hypothesis.segmentId] = TranscriptSegment(
      segmentId: hypothesis.segmentId,
      frameIndex: hypothesis.frameIndex,
      timestampMs: hypothesis.timestampMs,
      revision: hypothesis.revision,
      verbatimText: hypothesis.text,
      normalizedText: hypothesis.normalizedText,
      isFinal: hypothesis.isFinal,
      confidence: hypothesis.confidence,
      languageCode: hypothesis.languageCode,
    );
    _acceptedCount += 1;
    return true;
  }

  TranscriptSnapshot snapshot() {
    final ordered = _segments.values.toList()
      ..sort((a, b) {
        final byFrame = a.frameIndex.compareTo(b.frameIndex);
        if (byFrame != 0) return byFrame;
        final byTime = a.timestampMs.compareTo(b.timestampMs);
        if (byTime != 0) return byTime;
        return a.segmentId.compareTo(b.segmentId);
      });

    final verbatimFinal = <String>[];
    final normalizedFinal = <String>[];
    final interimParts = <String>[];

    for (final seg in ordered) {
      final rawTrimmed = seg.verbatimText.trim();
      if (seg.isFinal) {
        if (rawTrimmed.isNotEmpty) {
          verbatimFinal.add(rawTrimmed);
          final normTrimmed = seg.normalizedText?.trim();
          normalizedFinal.add(
            (normTrimmed != null && normTrimmed.isNotEmpty)
                ? normTrimmed
                : rawTrimmed,
          );
        }
      } else if (rawTrimmed.isNotEmpty) {
        interimParts.add(rawTrimmed);
      }
    }

    final verbatimText = verbatimFinal.join(' ');
    final normalizedText = normalizedFinal.join(' ');
    final interimText = interimParts.join(' ');
    final displayText = [
      if (verbatimText.isNotEmpty) verbatimText,
      if (interimText.isNotEmpty) interimText,
    ].join(' ');

    return TranscriptSnapshot(
      turnId: _turnId,
      generationId: _generationId,
      verbatimText: verbatimText,
      normalizedText: normalizedText,
      interimText: interimText,
      displayText: displayText,
      segments: List<TranscriptSegment>.unmodifiable(ordered),
      acceptedCount: _acceptedCount,
      rejectedCount: _rejectedCount,
    );
  }

  void reset({required String turnId, required int generationId}) {
    _turnId = turnId;
    _generationId = generationId;
    _segments.clear();
    _acceptedCount = 0;
    _rejectedCount = 0;
  }
}
