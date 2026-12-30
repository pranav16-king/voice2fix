import 'package:flutter/foundation.dart';

const int kVoiceEventSchemaVersion = 1;

/// Event categories carried by [VoiceEventEnvelope] v1.
enum VoiceEventType {
  vadOnset,
  vadEnd,
  sttInterim,
  sttFinal,
  aiToken,
  aiDone,
  ttsChunk,
  ttsDone,
  bargeIn,
  error,
  status,
}

/// Versioned v1 envelope for real-time voice signaling and transcripts.
@immutable
class VoiceEventEnvelope {
  const VoiceEventEnvelope({
    this.schemaVersion = kVoiceEventSchemaVersion,
    required this.sessionId,
    required this.epoch,
    required this.seq,
    required this.turnId,
    required this.generationId,
    required this.revision,
    required this.type,
    required this.timestampMs,
    this.payload = const <String, Object?>{},
  });

  final int schemaVersion;
  final String sessionId;
  final int epoch;
  final int seq;
  final String turnId;
  final int generationId;
  final int revision;
  final VoiceEventType type;
  final int timestampMs;
  final Map<String, Object?> payload;

  factory VoiceEventEnvelope.fromJson(Map<String, dynamic> json) {
    final version = json['schemaVersion'] ?? json['v'];
    if (version is! int || version != kVoiceEventSchemaVersion) {
      throw FormatException(
        'Unsupported VoiceEventEnvelope schemaVersion: $version',
      );
    }
    final sessionId = json['sessionId'];
    final epoch = json['epoch'];
    final seq = json['seq'];
    final turnId = json['turnId'];
    final generationId = json['generationId'];
    final revision = json['revision'];
    final typeRaw = json['type'];
    final timestampMs = json['timestampMs'];
    if (sessionId is! String ||
        sessionId.isEmpty ||
        epoch is! int ||
        epoch < 0 ||
        seq is! int ||
        seq < 0 ||
        turnId is! String ||
        generationId is! int ||
        generationId < 0 ||
        revision is! int ||
        revision < 0 ||
        typeRaw is! String ||
        timestampMs is! int ||
        timestampMs < 0) {
      throw const FormatException('Invalid VoiceEventEnvelope fields.');
    }

    final VoiceEventType parsedType;
    try {
      parsedType = VoiceEventType.values.byName(typeRaw);
    } on ArgumentError {
      throw FormatException('Unknown VoiceEventType: $typeRaw');
    }

    final rawPayload = json['payload'];
    final payload = rawPayload is Map
        ? Map<String, Object?>.unmodifiable(
            rawPayload.map((k, v) => MapEntry(k.toString(), v)),
          )
        : const <String, Object?>{};

    return VoiceEventEnvelope(
      schemaVersion: version,
      sessionId: sessionId,
      epoch: epoch,
      seq: seq,
      turnId: turnId,
      generationId: generationId,
      revision: revision,
      type: parsedType,
      timestampMs: timestampMs,
      payload: payload,
    );
  }

  Map<String, Object?> toJson() => <String, Object?>{
        'schemaVersion': schemaVersion,
        'sessionId': sessionId,
        'epoch': epoch,
        'seq': seq,
        'turnId': turnId,
        'generationId': generationId,
        'revision': revision,
        'type': type.name,
        'timestampMs': timestampMs,
        'payload': payload,
      };
}

enum EventAcceptStatus {
  accepted,
  wrongSchema,
  wrongSession,
  staleEpoch,
  duplicateSeq,
  staleGeneration,
  outOfOrderRevision,
}

@immutable
class EventOrderDecision {
  const EventOrderDecision(this.status, this.reason);

  final EventAcceptStatus status;
  final String reason;

  bool get accepted => status == EventAcceptStatus.accepted;
}

/// Validates session identity, epoch, monotonic sequence numbers, generation
/// freshness, and per-turn revision ordering without mutating state on reject.
class EventOrderGuard {
  EventOrderGuard({
    required this.sessionId,
    required int epoch,
    int minGenerationId = 0,
  })  : _epoch = epoch,
        _minGenerationId = minGenerationId;

  final String sessionId;
  int _epoch;
  int _minGenerationId;
  int _lastSeq = -1;
  int _droppedCount = 0;
  final Map<String, int> _maxGenerationByTurn = <String, int>{};
  final Map<String, int> _lastRevisionByKey = <String, int>{};

  int get epoch => _epoch;
  int get minGenerationId => _minGenerationId;
  int get lastSeq => _lastSeq;
  int get droppedCount => _droppedCount;

  /// Advances the expected epoch monotonically.
  void advanceEpoch(int nextEpoch) {
    if (nextEpoch <= _epoch) return;
    _epoch = nextEpoch;
    _lastSeq = -1;
    _maxGenerationByTurn.clear();
    _lastRevisionByKey.clear();
  }

  /// Raises the minimum accepted generation floor monotonically.
  void advanceMinGeneration(int generationId) {
    if (generationId > _minGenerationId) {
      _minGenerationId = generationId;
    }
  }

  EventOrderDecision validate(VoiceEventEnvelope envelope) {
    if (envelope.schemaVersion != kVoiceEventSchemaVersion) {
      _droppedCount += 1;
      return const EventOrderDecision(
        EventAcceptStatus.wrongSchema,
        'unsupported_schema',
      );
    }
    if (envelope.sessionId != sessionId) {
      _droppedCount += 1;
      return const EventOrderDecision(
        EventAcceptStatus.wrongSession,
        'session_mismatch',
      );
    }
    if (envelope.epoch != _epoch) {
      _droppedCount += 1;
      return const EventOrderDecision(
        EventAcceptStatus.staleEpoch,
        'epoch_mismatch',
      );
    }
    if (envelope.seq <= _lastSeq) {
      _droppedCount += 1;
      return const EventOrderDecision(
        EventAcceptStatus.duplicateSeq,
        'non_monotonic_seq',
      );
    }
    if (envelope.generationId < _minGenerationId) {
      _droppedCount += 1;
      return const EventOrderDecision(
        EventAcceptStatus.staleGeneration,
        'generation_superseded',
      );
    }
    final turnMaxGen = _maxGenerationByTurn[envelope.turnId];
    if (turnMaxGen != null && envelope.generationId < turnMaxGen) {
      _droppedCount += 1;
      return const EventOrderDecision(
        EventAcceptStatus.staleGeneration,
        'turn_generation_regressed',
      );
    }

    final revisionKey = _revisionKey(envelope);
    if (revisionKey != null) {
      final prevRevision = _lastRevisionByKey[revisionKey];
      if (prevRevision != null && envelope.revision <= prevRevision) {
        _droppedCount += 1;
        return const EventOrderDecision(
          EventAcceptStatus.outOfOrderRevision,
          'non_monotonic_revision',
        );
      }
      _lastRevisionByKey[revisionKey] = envelope.revision;
    }

    _lastSeq = envelope.seq;
    if (turnMaxGen == null || envelope.generationId > turnMaxGen) {
      _maxGenerationByTurn[envelope.turnId] = envelope.generationId;
    }

    return const EventOrderDecision(EventAcceptStatus.accepted, 'ok');
  }

  String? _revisionKey(VoiceEventEnvelope envelope) {
    return switch (envelope.type) {
      VoiceEventType.sttInterim ||
      VoiceEventType.sttFinal ||
      VoiceEventType.aiToken =>
        '${envelope.turnId}:${envelope.type.name}:${envelope.generationId}',
      _ => null,
    };
  }
}
