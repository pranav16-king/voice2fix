import 'package:flutter/foundation.dart';

import '../core/generation_gate.dart';

@immutable
class PlaybackPhrase {
  const PlaybackPhrase({
    required this.id,
    required this.generationKey,
    required this.sequence,
    required this.text,
    required this.estimatedDurationMs,
  });

  final String id;
  final GenerationKey generationKey;
  final int sequence;
  final String text;
  final int estimatedDurationMs;
}

@immutable
class PlaybackCheckpoint {
  const PlaybackCheckpoint({
    required this.generationKey,
    required this.playedIds,
    required this.pendingIds,
    required this.remainingText,
    required this.evictedCount,
  });

  final GenerationKey? generationKey;
  final List<String> playedIds;
  final List<String> pendingIds;
  final String remainingText;
  final int evictedCount;
}

/// Bounded ordered phrase playback queue scoped to a [GenerationGate].
///
/// Guarantees synchronous `stopAndFlush(previousKey)` never cancels a
/// successor generation, and tracks played checkpoints so continuation only
/// resumes unplayed content.
class PlaybackController {
  PlaybackController({
    required GenerationGate gate,
    this.maxPendingPhrases = 16,
    this.maxQueuedMs = 15000,
    this.onHardwareStop,
    this.onOverflow,
  })  : assert(maxPendingPhrases > 0),
        assert(maxQueuedMs > 0),
        _gate = gate;

  GenerationGate _gate;
  final int maxPendingPhrases;
  final int maxQueuedMs;
  final void Function(GenerationKey key)? onHardwareStop;
  final void Function(int evictedCount)? onOverflow;

  final List<PlaybackPhrase> _pending = <PlaybackPhrase>[];
  final List<String> _playedIds = <String>[];
  PlaybackPhrase? _activePhrase;
  int _evictedCount = 0;

  PlaybackPhrase? get activePhrase => _activePhrase;
  int get pendingCount => _pending.length;
  int get evictedCount => _evictedCount;

  int get queuedMs {
    var total = 0;
    for (final phrase in _pending) {
      total += phrase.estimatedDurationMs < 0 ? 0 : phrase.estimatedDurationMs;
    }
    return total;
  }

  /// Replaces the backing [GenerationGate] when a brand-new session begins.
  void attachGate(GenerationGate gate) {
    _gate = gate;
  }

  /// Enqueues [phrase] in deterministic `(generationId, sequence)` order if
  /// accepted by the backing [GenerationGate]. Enforces bounded queue limits.
  bool enqueue(PlaybackPhrase phrase) {
    if (!_gate.accepts(phrase.generationKey)) {
      return false;
    }
    final duration =
        phrase.estimatedDurationMs < 0 ? 0 : phrase.estimatedDurationMs;
    if (_pending.isEmpty && duration > maxQueuedMs) {
      _evictedCount += 1;
      onOverflow?.call(_evictedCount);
      return false;
    }

    _pending.add(phrase);
    _pending.sort((a, b) {
      final byEpoch = a.generationKey.epoch.compareTo(b.generationKey.epoch);
      if (byEpoch != 0) return byEpoch;
      final byGen =
          a.generationKey.generationId.compareTo(b.generationKey.generationId);
      if (byGen != 0) return byGen;
      return a.sequence.compareTo(b.sequence);
    });

    var evictedThisCall = 0;
    while (_pending.isNotEmpty &&
        (_pending.length > maxPendingPhrases || queuedMs > maxQueuedMs)) {
      _pending.removeAt(0);
      evictedThisCall += 1;
    }
    if (evictedThisCall > 0) {
      _evictedCount += evictedThisCall;
      onOverflow?.call(_evictedCount);
    }
    return true;
  }

  /// Pops and activates the next valid phrase matching the active gate.
  PlaybackPhrase? startNext() {
    while (_pending.isNotEmpty) {
      final candidate = _pending.removeAt(0);
      if (_gate.accepts(candidate.generationKey)) {
        _activePhrase = candidate;
        return candidate;
      }
    }
    return null;
  }

  /// Marks the currently playing phrase as completed for checkpointing.
  bool markActiveCompleted(String phraseId) {
    final active = _activePhrase;
    if (active == null || active.id != phraseId) {
      return false;
    }
    if (!_playedIds.contains(active.id)) {
      _playedIds.add(active.id);
    }
    _activePhrase = null;
    return true;
  }

  /// Synchronously stops and removes ONLY phrases owned by [previousKey],
  /// leaving any successor generation untouched.
  int stopAndFlush(GenerationKey previousKey) {
    var removed = 0;
    final active = _activePhrase;
    if (active != null && active.generationKey == previousKey) {
      _activePhrase = null;
      removed += 1;
    }
    final before = _pending.length;
    _pending.removeWhere((p) => p.generationKey == previousKey);
    removed += before - _pending.length;

    if (removed > 0) {
      onHardwareStop?.call(previousKey);
    }
    return removed;
  }

  /// Flushes every active and pending phrase across all generations.
  int flushAll() {
    var removed = _pending.length;
    final active = _activePhrase;
    if (active != null) {
      removed += 1;
      onHardwareStop?.call(active.generationKey);
      _activePhrase = null;
    } else if (_pending.isNotEmpty) {
      onHardwareStop?.call(_pending.first.generationKey);
    }
    _pending.clear();
    return removed;
  }

  /// Captures played IDs and remaining unplayed text for safe continuation.
  PlaybackCheckpoint checkpoint({GenerationKey? forGeneration}) {
    final targetKey = forGeneration ?? _activePhrase?.generationKey ?? _gate.key;
    final unplayed = <PlaybackPhrase>[];
    final active = _activePhrase;
    if (active != null &&
        (targetKey == null || active.generationKey == targetKey)) {
      unplayed.add(active);
    }
    for (final phrase in _pending) {
      if (targetKey == null || phrase.generationKey == targetKey) {
        unplayed.add(phrase);
      }
    }

    return PlaybackCheckpoint(
      generationKey: targetKey,
      playedIds: List<String>.unmodifiable(_playedIds),
      pendingIds: List<String>.unmodifiable(unplayed.map((p) => p.id)),
      remainingText: unplayed
          .map((p) => p.text.trim())
          .where((t) => t.isNotEmpty)
          .join(' '),
      evictedCount: _evictedCount,
    );
  }

  void clearCheckpoint() {
    _playedIds.clear();
  }
}
