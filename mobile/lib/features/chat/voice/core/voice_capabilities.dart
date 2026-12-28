import 'package:flutter/foundation.dart';

/// Conservative model representing `GET /api/voice/capabilities`.
///
/// Defaults every server capability to `false` until explicitly verified as
/// boolean `true` by the backend response.
@immutable
class VoiceCapabilities {
  const VoiceCapabilities({
    this.realtimeDuplexReady = false,
    this.serverSttAvailable = false,
    this.serverTtsAvailable = false,
    this.streamingPartials = false,
    this.wsSttAvailable = false,
    this.aecSupported = false,
    this.audioPreprocessing = false,
    this.sttEngine,
    this.ttsEngine,
    this.wsSttEndpoint,
    this.vadEngine,
    this.transport,
    this.supportedLanguages = const <String>[],
    this.fetchedAt,
  });

  const VoiceCapabilities.conservative() : this();

  final bool realtimeDuplexReady;
  final bool serverSttAvailable;
  final bool serverTtsAvailable;
  final bool streamingPartials;
  final bool wsSttAvailable;
  final bool aecSupported;
  final bool audioPreprocessing;
  final String? sttEngine;
  final String? ttsEngine;
  final String? wsSttEndpoint;
  final String? vadEngine;
  final String? transport;
  final List<String> supportedLanguages;
  final DateTime? fetchedAt;

  static bool _strictBool(Object? value) => value == true;

  static String? _optionalString(Object? value) {
    if (value is! String) return null;
    final trimmed = value.trim();
    return trimmed.isEmpty ? null : trimmed;
  }

  factory VoiceCapabilities.fromJson(
    Map<String, dynamic> json, {
    DateTime? fetchedAt,
  }) {
    final stt = json['stt'] is Map ? json['stt'] as Map : const {};
    final tts = json['tts'] is Map ? json['tts'] as Map : const {};
    final rawLanguages = json['supportedLanguages'] ??
        json['supported_languages'] ??
        json['languages'];
    final languages = rawLanguages is List
        ? List<String>.unmodifiable(
            rawLanguages
                .whereType<String>()
                .map((s) => s.trim())
                .where((s) => s.isNotEmpty),
          )
        : const <String>[];

    return VoiceCapabilities(
      realtimeDuplexReady: _strictBool(
        json['realtimeDuplexReady'] ?? json['realtime_duplex_ready'],
      ),
      serverSttAvailable: _strictBool(
        json['serverSttAvailable'] ??
            json['server_stt_available'] ??
            stt['configured'],
      ),
      serverTtsAvailable: _strictBool(
        json['serverTtsAvailable'] ??
            json['server_tts_available'] ??
            tts['server_tts_ready'],
      ),
      streamingPartials: _strictBool(
        json['streamingPartials'] ??
            json['streaming_partials'] ??
            stt['streaming_native'],
      ),
      wsSttAvailable: _strictBool(
        json['wsSttAvailable'] ??
            json['ws_stt_available'] ??
            stt['ws_available'],
      ),
      aecSupported: _strictBool(
        json['aecSupported'] ?? json['aec_supported'],
      ),
      audioPreprocessing: _strictBool(
        json['audioPreprocessing'] ??
            json['audio_preprocessing'] ??
            stt['audio_preprocessing'],
      ),
      sttEngine: _optionalString(
          json['sttEngine'] ?? json['stt_engine'] ?? stt['engine']),
      ttsEngine: _optionalString(
          json['ttsEngine'] ?? json['tts_engine'] ?? tts['engine']),
      wsSttEndpoint: _optionalString(
          json['wsSttEndpoint'] ??
              json['ws_stt_endpoint'] ??
              stt['ws_endpoint']),
      vadEngine: _optionalString(
          json['vadEngine'] ?? json['vad_engine'] ?? stt['vad_engine']),
      transport: _optionalString(json['transport']),
      supportedLanguages: languages,
      fetchedAt: fetchedAt,
    );
  }

  Map<String, Object?> toJson() => <String, Object?>{
        'realtimeDuplexReady': realtimeDuplexReady,
        'serverSttAvailable': serverSttAvailable,
        'serverTtsAvailable': serverTtsAvailable,
        'streamingPartials': streamingPartials,
        'wsSttAvailable': wsSttAvailable,
        'aecSupported': aecSupported,
        'audioPreprocessing': audioPreprocessing,
        if (sttEngine != null) 'sttEngine': sttEngine,
        if (ttsEngine != null) 'ttsEngine': ttsEngine,
        if (wsSttEndpoint != null) 'wsSttEndpoint': wsSttEndpoint,
        if (vadEngine != null) 'vadEngine': vadEngine,
        if (transport != null) 'transport': transport,
        'supportedLanguages': supportedLanguages,
      };

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is VoiceCapabilities &&
        other.realtimeDuplexReady == realtimeDuplexReady &&
        other.serverSttAvailable == serverSttAvailable &&
        other.serverTtsAvailable == serverTtsAvailable &&
        other.streamingPartials == streamingPartials &&
        other.wsSttAvailable == wsSttAvailable &&
        other.aecSupported == aecSupported &&
        other.audioPreprocessing == audioPreprocessing &&
        other.sttEngine == sttEngine &&
        other.ttsEngine == ttsEngine &&
        other.wsSttEndpoint == wsSttEndpoint &&
        other.vadEngine == vadEngine &&
        other.transport == transport &&
        listEquals(other.supportedLanguages, supportedLanguages) &&
        other.fetchedAt == fetchedAt;
  }

  @override
  int get hashCode => Object.hash(
        realtimeDuplexReady,
        serverSttAvailable,
        serverTtsAvailable,
        streamingPartials,
        wsSttAvailable,
        aecSupported,
        audioPreprocessing,
        sttEngine,
        ttsEngine,
        wsSttEndpoint,
        vadEngine,
        transport,
        Object.hashAll(supportedLanguages),
        fetchedAt,
      );
}
