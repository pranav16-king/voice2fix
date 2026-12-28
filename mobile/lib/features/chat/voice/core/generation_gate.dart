import 'package:flutter/foundation.dart';

/// Immutable token identifying a unique session epoch and turn generation.
@immutable
class GenerationKey {
  const GenerationKey({
    required this.epoch,
    required this.generationId,
  });

  final int epoch;
  final int generationId;

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is GenerationKey &&
        other.epoch == epoch &&
        other.generationId == generationId;
  }

  @override
  int get hashCode => Object.hash(epoch, generationId);

  @override
  String toString() => 'GenerationKey(epoch: $epoch, gen: $generationId)';
}

/// Synchronous single-source gate that invalidates stale async callbacks
/// immediately upon interruption, supersession, or terminal session end.
class GenerationGate {
  GenerationGate({int initialEpoch = 1}) : _epoch = initialEpoch;

  int _epoch;
  int _generationId = 0;
  GenerationKey? _activeKey;
  bool _ended = false;

  int get epoch => _epoch;
  GenerationKey? get key => _activeKey;
  bool get isEnded => _ended;

  /// Synchronously starts a new generation, superseding any prior key.
  /// Throws [StateError] after [end] has been called.
  GenerationKey start() {
    if (_ended) {
      throw StateError('Cannot start a generation on an ended GenerationGate.');
    }
    _generationId += 1;
    final next = GenerationKey(epoch: _epoch, generationId: _generationId);
    _activeKey = next;
    return next;
  }

  /// Synchronously invalidates the currently active generation so any
  /// in-flight callbacks referencing it are rejected immediately.
  GenerationKey? supersede() {
    if (_ended) {
      _activeKey = null;
      return null;
    }
    final previous = _activeKey;
    _generationId += 1;
    _activeKey = null;
    return previous;
  }

  /// Returns true only when the gate has not ended and [candidate] matches
  /// the exact currently active [GenerationKey].
  bool accepts(GenerationKey? candidate) {
    if (_ended || candidate == null || _activeKey == null) {
      return false;
    }
    return candidate == _activeKey;
  }

  /// Permanently ends this gate and locks out future starts and callbacks.
  void end() {
    if (_ended) return;
    _ended = true;
    _epoch += 1;
    _activeKey = null;
  }
}

/// Abstract owner of a hardware microphone capture resource.
abstract interface class AudioOwner {
  String get ownerId;

  Future<bool> start();

  Future<void> stop();
}

/// Serialized single-owner lease preventing competing microphone captures.
///
/// If an active owner fails to tear down cleanly, the lease marks itself
/// poisoned and refuses to start any successor owner until teardown succeeds.
class AudioLease {
  Future<void> _serial = Future<void>.value();
  AudioOwner? _currentOwner;
  bool _teardownFailed = false;
  String? _failedOwnerId;

  AudioOwner? get currentOwner => _currentOwner;
  bool get isHeld => _currentOwner != null;
  bool get isPoisoned => _teardownFailed;
  String? get failedOwnerId => _failedOwnerId;

  Future<T> _runSerialized<T>(Future<T> Function() action) {
    final completer = _serial.then((_) => action());
    _serial = completer.then<void>((_) {}, onError: (_) {});
    return completer;
  }

  /// Stops any existing owner before starting [nextOwner].
  /// Returns `false` if teardown fails, start returns `false`, or start throws.
  Future<bool> acquire(AudioOwner nextOwner) {
    return _runSerialized(() async {
      if (identical(_currentOwner, nextOwner)) {
        return true;
      }

      if (_teardownFailed) {
        return false;
      }

      final previous = _currentOwner;
      if (previous != null) {
        final stopped = await _stopOwner(previous);
        if (!stopped) {
          return false;
        }
      }

      bool started = false;
      try {
        started = await nextOwner.start();
      } catch (_) {
        started = false;
      }

      if (!started) {
        await _cleanupFailedStart(nextOwner);
        return false;
      }

      _currentOwner = nextOwner;
      return true;
    });
  }

  /// Releases [owner] (or the current owner if omitted).
  /// Passing a non-active [owner] is a safe no-op returning `true`.
  Future<bool> release([AudioOwner? owner]) {
    return _runSerialized(() async {
      final current = _currentOwner;
      if (current == null) {
        return true;
      }
      if (owner != null && !identical(current, owner)) {
        return true;
      }
      return _stopOwner(current);
    });
  }

  /// Retries teardown on a poisoned owner to unblock future acquisitions.
  Future<bool> retryRelease() => release();

  Future<bool> _stopOwner(AudioOwner owner) async {
    try {
      await owner.stop();
      _currentOwner = null;
      _teardownFailed = false;
      _failedOwnerId = null;
      return true;
    } catch (_) {
      _currentOwner = owner;
      _teardownFailed = true;
      _failedOwnerId = owner.ownerId;
      return false;
    }
  }

  Future<void> _cleanupFailedStart(AudioOwner owner) async {
    try {
      await owner.stop();
      _currentOwner = null;
      _teardownFailed = false;
      _failedOwnerId = null;
    } catch (_) {
      _currentOwner = owner;
      _teardownFailed = true;
      _failedOwnerId = owner.ownerId;
    }
  }
}
