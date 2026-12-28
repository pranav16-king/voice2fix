import '../../../../core/voice_metrics.dart';

/// Monotonic pipeline stages tracked for voice latency diagnostics.
enum VoiceStage {
  vadOnset('vad_onset'),
  audibleStop('audible_stop'),
  endpoint('endpoint'),
  sttFinal('stt_final'),
  llmFirstToken('llm_first_token'),
  ttsFirstSample('tts_first_sample'),
  deviceFirstAudio('device_first_audio');

  const VoiceStage(this.metricName);

  final String metricName;
}

/// Monotonic [Stopwatch]-based latency tracker emitting strictly privacy-safe
/// [VoiceMetrics] tags (zero raw speech, transcripts, or PII).
class VoiceTrace {
  final Stopwatch _stopwatch = Stopwatch();
  final Map<VoiceStage, int> _marksMs = <VoiceStage, int>{};

  bool get isRunning => _stopwatch.isRunning;

  void start() {
    _marksMs.clear();
    _stopwatch
      ..reset()
      ..start();
  }

  /// Marks [stage] using the monotonic stopwatch and returns elapsed ms.
  int mark(
    VoiceStage stage, {
    String? engine,
    String? language,
    bool emitMetric = false,
  }) {
    if (!_stopwatch.isRunning) {
      _stopwatch.start();
    }
    final elapsedMs = _stopwatch.elapsedMilliseconds;
    _marksMs[stage] = elapsedMs;
    if (emitMetric) {
      emitStageMetric(
        stage,
        engine: engine,
        language: language,
      );
    }
    return elapsedMs;
  }

  int? stageMs(VoiceStage stage) => _marksMs[stage];

  /// Returns non-negative elapsed ms between two recorded stages.
  int? elapsedBetween(VoiceStage from, VoiceStage to) {
    final startMs = _marksMs[from];
    final endMs = _marksMs[to];
    if (startMs == null || endMs == null) return null;
    final delta = endMs - startMs;
    return delta < 0 ? 0 : delta;
  }

  /// Emits allowlisted stage telemetry without accepting any transcript or PII.
  void emitStageMetric(
    VoiceStage stage, {
    String? engine,
    String? language,
    String? failure,
    bool? interruptions,
    int? staleDropped,
    bool? bargeInRejected,
  }) {
    VoiceMetrics.record(
      'stage',
      engine: engine,
      language: language,
      failure: failure,
      latency: _marksMs[stage],
      interruptions: interruptions,
      stage: stage.metricName,
      staleDropped: staleDropped,
      bargeInRejected: bargeInRejected,
    );
  }

  Map<String, int> snapshotMs() {
    return Map<String, int>.unmodifiable(
      _marksMs.map((stage, ms) => MapEntry(stage.metricName, ms)),
    );
  }

  void reset() {
    _marksMs.clear();
    _stopwatch
      ..stop()
      ..reset();
  }
}
