import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

/// Parsed event emitted by `WS /api/voice/stt/ws`.
@immutable
class WsSttEvent {
  const WsSttEvent({
    required this.type,
    this.seq = 0,
    this.turnId,
    this.state,
    this.text = '',
    this.verbatimTranscript = '',
    this.language = 'unknown',
    this.confidence,
    this.noSpeech = false,
    this.needsClarification = false,
    this.denoised = false,
    this.snrDb,
    this.vadEngine,
    this.model,
    this.latencyMs,
    this.errorCode,
    this.errorDetail,
  });

  final String type;
  final int seq;
  final int? turnId;
  final String? state;
  final String text;
  final String verbatimTranscript;
  final String language;
  final double? confidence;
  final bool noSpeech;
  final bool needsClarification;
  final bool denoised;
  final double? snrDb;
  final String? vadEngine;
  final String? model;
  final int? latencyMs;
  final String? errorCode;
  final String? errorDetail;

  factory WsSttEvent.fromJson(Map<String, dynamic> json) {
    final text = (json['text'] ?? '').toString();
    final verbatim = (json['verbatim_transcript'] ?? text).toString();
    return WsSttEvent(
      type: (json['type'] ?? '').toString(),
      seq: (json['seq'] is num) ? (json['seq'] as num).toInt() : 0,
      turnId: (json['turn_id'] is num) ? (json['turn_id'] as num).toInt() : null,
      state: json['state']?.toString(),
      text: text,
      verbatimTranscript: verbatim,
      language: (json['language'] ?? 'unknown').toString().trim().toLowerCase(),
      confidence:
          (json['confidence'] is num) ? (json['confidence'] as num).toDouble() : null,
      noSpeech: json['no_speech'] == true,
      needsClarification: json['needs_clarification'] == true,
      denoised: json['denoised'] == true,
      snrDb: (json['snr_db'] is num) ? (json['snr_db'] as num).toDouble() : null,
      vadEngine: json['vad_engine']?.toString(),
      model: json['model']?.toString(),
      latencyMs:
          (json['latency_ms'] is num) ? (json['latency_ms'] as num).toInt() : null,
      errorCode: json['code']?.toString(),
      errorDetail: json['detail']?.toString(),
    );
  }
}

/// Returns true if [rawUrl] is a trusted origin for streaming microphone audio.
/// Allows HTTPS everywhere, plus loopback and (in debug builds only) private LAN HTTP.
bool isTrustedVoiceOrigin(String rawUrl, {bool allowDebugLanHttp = kDebugMode}) {
  final uri = Uri.tryParse(rawUrl.trim());
  if (uri == null || uri.userInfo.isNotEmpty || uri.host.isEmpty) return false;
  if (uri.scheme == 'https') return true;
  if (uri.scheme != 'http') return false;
  final host = uri.host.toLowerCase();
  if (host == 'localhost' || host == '127.0.0.1' || host == '::1') return true;
  if (!allowDebugLanHttp) return false;
  final parts = host.split('.');
  if (parts.length != 4) return false;
  final octets = parts.map(int.tryParse).toList();
  if (octets.any((o) => o == null || o < 0 || o > 255)) return false;
  final a = octets[0]!;
  final b = octets[1]!;
  return a == 10 ||
      (a == 192 && b == 168) ||
      (a == 172 && b >= 16 && b <= 31);
}

/// Converts an HTTP(S) base URL + path into a WS(S) [Uri].
Uri? buildVoiceWsUri(
  String baseUrl,
  String path, {
  bool allowDebugLanHttp = kDebugMode,
}) {
  if (!isTrustedVoiceOrigin(baseUrl, allowDebugLanHttp: allowDebugLanHttp)) {
    return null;
  }
  final parsed = Uri.parse(baseUrl.trim());
  final normalizedPath = path.startsWith('/') ? path : '/$path';
  return parsed.resolve(normalizedPath).replace(
        scheme: parsed.scheme == 'https' ? 'wss' : 'ws',
      );
}

/// Persistent authenticated WebSocket client for `/api/voice/stt/ws`.
///
/// Works across Android, iOS, and Web via `web_socket_channel`. Auth is sent in
/// the first JSON control frame (compatible with browser WebSocket APIs).
/// Never logs tokens or citizen speech transcripts.
class WsSttClient {
  WsSttClient({
    WebSocketChannel Function(Uri uri)? connector,
  }) : _connector = connector ?? WebSocketChannel.connect;

  final WebSocketChannel Function(Uri uri) _connector;
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _sub;
  Completer<bool>? _readyCompleter;
  bool _connected = false;
  bool _closed = false;

  bool get isConnected => _connected && !_closed;

  Future<bool> connect({
    required String baseUrl,
    required String token,
    required String language,
    required int pauseMs,
    String endpoint = '/api/voice/stt/ws',
    String? chatSessionId,
    required void Function(WsSttEvent event) onEvent,
    required void Function(String code) onClosed,
  }) async {
    await close();
    _closed = false;
    final uri = buildVoiceWsUri(baseUrl, endpoint);
    if (uri == null || token.trim().isEmpty) return false;

    final ready = Completer<bool>();
    _readyCompleter = ready;
    try {
      final channel = _connector(uri);
      _channel = channel;
      _sub = channel.stream.listen(
        (raw) {
          if (_closed) return;
          if (raw is! String) return;
          try {
            final decoded = jsonDecode(raw);
            if (decoded is! Map) return;
            final event = WsSttEvent.fromJson(Map<String, dynamic>.from(decoded));
            if (event.type == 'ready') {
              _connected = true;
              if (!ready.isCompleted) ready.complete(true);
              onEvent(event);
              return;
            }
            if (event.type == 'error' && !ready.isCompleted) {
              ready.complete(false);
              onEvent(event);
              return;
            }
            onEvent(event);
          } catch (_) {
            // Ignore malformed individual frame without crashing stream.
          }
        },
        onError: (_) {
          final wasReady = _connected;
          _connected = false;
          if (!ready.isCompleted) ready.complete(false);
          if (!_closed && wasReady) onClosed('unavailable');
        },
        onDone: () {
          final wasReady = _connected;
          _connected = false;
          if (!ready.isCompleted) ready.complete(false);
          if (!_closed && wasReady) onClosed('closed');
        },
        cancelOnError: true,
      );

      // Send auth as first control frame (never in URL query string).
      channel.sink.add(jsonEncode(<String, Object?>{
        'type': 'auth',
        'token': token,
        'language': language,
        'pause_ms': pauseMs.clamp(450, 2800),
        if (chatSessionId != null && chatSessionId.isNotEmpty)
          'chat_session_id': chatSessionId,
      }));

      final ok = await ready.future.timeout(
        const Duration(seconds: 4),
        onTimeout: () => false,
      );
      if (!ok || _closed) {
        await close();
        return false;
      }
      return true;
    } catch (_) {
      await close();
      return false;
    }
  }

  void sendPcm16(Uint8List pcmBytes) {
    if (!isConnected || pcmBytes.isEmpty) return;
    try {
      _channel?.sink.add(pcmBytes);
    } catch (_) {}
  }

  void updateConfig({String? language, int? pauseMs}) {
    if (!isConnected) return;
    final payload = <String, Object?>{'type': 'config'};
    if (language != null) payload['language'] = language;
    if (pauseMs != null) payload['pause_ms'] = pauseMs.clamp(450, 2800);
    try {
      _channel?.sink.add(jsonEncode(payload));
    } catch (_) {}
  }

  void flush() {
    if (!isConnected) return;
    try {
      _channel?.sink.add('{"type":"flush"}');
    } catch (_) {}
  }

  void cancel() {
    if (!isConnected) return;
    try {
      _channel?.sink.add('{"type":"cancel"}');
    } catch (_) {}
  }

  Future<void> close() async {
    _closed = true;
    _connected = false;
    final ready = _readyCompleter;
    _readyCompleter = null;
    if (ready != null && !ready.isCompleted) ready.complete(false);
    final sub = _sub;
    _sub = null;
    final ch = _channel;
    _channel = null;
    try {
      await sub?.cancel();
    } catch (_) {}
    try {
      await ch?.sink.close();
    } catch (_) {}
  }
}
