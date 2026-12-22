import 'dart:async';
import 'dart:collection';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:permission_handler/permission_handler.dart';

enum VoicePhase {
  idle,
  connecting,
  listening,
  transcribing,
  processing,
  speaking,
  reconnecting,
  error,
  ended
}

/// Noise-aware local voice gate with asymmetric floor tracking, ZCR &
/// high-pass band filtering, 2-frame onset confirmation (or immediate strong
/// onset), and pre-roll/hangover buffers sized by frame duration.
class AudioGate {
  AudioGate({this.frameMs = 40});
  final int frameMs;
  late final int _leadMax = frameMs <= 20 ? 18 : 10; // ~360-400 ms pre-roll
  late final int _tailMax = frameMs <= 20 ? 60 : 35; // ~1200-1400 ms hangover
  final _lead = Queue<Uint8List>();
  double _floor = 24;
  int _tail = 0;
  int _onsetStreak = 0;

  double get noiseFloor => _floor;

  Iterable<Uint8List> push(
    Uint8List frame,
    double rms, {
    double? hpRms,
    double? zcr,
    bool? voiceHint,
  }) sync* {
    final energy = hpRms ?? rms;
    final threshold = (_floor * 1.85).clamp(32.0, 340.0);
    final bandOk = zcr == null ||
        (zcr >= 0.012 && zcr <= 0.58) ||
        energy > threshold * 3.0;
    final voiced = (voiceHint == true && energy > threshold * 0.85) ||
        (energy > threshold && bandOk);

    if (voiced) {
      _onsetStreak++;
      if (_tail > 0 || energy >= threshold * 1.35 || _onsetStreak >= 2) {
        _tail = _tailMax;
      }
    } else {
      _onsetStreak = 0;
      if (energy < _floor) {
        _floor = (_floor * 0.85 + energy * 0.15).clamp(10.0, 260.0);
      } else {
        _floor = (_floor * 0.988 + energy * 0.012).clamp(10.0, 260.0);
      }
    }
    if (_tail > 0) {
      _tail--;
      while (_lead.isNotEmpty) {
        yield _lead.removeFirst();
      }
      yield frame;
    } else {
      while (_lead.length >= _leadMax) {
        _lead.removeFirst();
      }
      _lead.add(frame);
    }
  }
}

class VoiceOrder {
  String? session;
  int sequence = 0;
  int turn = 0;
  int? playing;

  bool accept(Map<String, dynamic> event) {
    if (event['type'] == 'session.ready' && session == null) {
      session = event['session'] as String;
      turn = event['turn'] as int;
    }
    if (session == null ||
        event['session'] != session ||
        (event['seq'] as int) <= sequence) {
      return false;
    }
    sequence = event['seq'] as int;
    final id = event['turn'] as int;
    if (event['type'] == 'transcript.final') {
      if (id <= turn) return false;
      turn = id;
    }
    if (const {'audio.chunk', 'audio.end', 'audio.error'}
        .contains(event['type'])) {
      return playing != null && playing == event['generation'] && id == turn;
    }
    return id == turn;
  }
}

class LiveDuplex {
  LiveDuplex(
      {required this.onPhase,
      this.connect = _connectSecurely,
      this.playbackOnly = false,
      required this.onPartial,
      required this.onLevel,
      required this.onFinal,
      required this.onFailure,
      this.onAudioError});
  final bool playbackOnly;
  bool receivedAudio = false;
  String? lastVerbatimTranscript;
  bool lastNeedsClarification = false;
  final Future<WebSocket> Function(Uri, Map<String, String>) connect;

  static Future<WebSocket> _connectSecurely(
          Uri uri, Map<String, String> headers) =>
      WebSocket.connect(uri.toString(),
          headers: headers, compression: CompressionOptions.compressionOff);
  final void Function(VoicePhase) onPhase;
  final void Function(String) onPartial;
  final void Function(double) onLevel;
  final Future<void> Function(String, String, int) onFinal;
  final void Function(String) onFailure;
  final void Function(String)? onAudioError;

  static const channel = MethodChannel('com.voice2fix.civic/duplex');
  static const permissions = MethodChannel('com.voice2fix.civic/speech');
  WebSocket? _socket;
  VoiceOrder _order = VoiceOrder();
  AudioGate _gate = AudioGate(frameMs: 20);
  int _sequence = 0, _ack = 0, _epoch = 0, _retries = 0;
  int _pending = 0;
  bool _stopped = false, _connected = false, _interrupted = false;
  DateTime _lastLevelAt = DateTime.fromMillisecondsSinceEpoch(0);
  Future<void> _dispatch = Future.value();
  Completer<void>? _playback;
  Timer? _deadline;
  late Uri _endpoint;
  late String _token, _chat;
  String _speechLanguage = 'auto';
  int _pauseMs = 1600;
  bool _allowInterruptions = true;
  VoicePhase phase = VoicePhase.idle;
  bool get active => !_stopped && _connected;
  bool get speaking => _playback != null;

  void _phase(VoicePhase next) {
    phase = next;
    if (!_stopped) onPhase(next);
  }

  static Future<bool> permitted() async {
    try {
      final granted = await permissions.invokeMethod<bool>('hasPermission');
      if (granted != false) return granted == true;
      return (await Permission.microphone.request()).isGranted;
    } on PlatformException {
      return false;
    } on MissingPluginException {
      return false;
    }
  }

  Future<bool> open(
    String base,
    String token,
    String chat, {
    String speechLanguage = 'auto',
    int pauseMs = 1600,
    bool allowInterruptions = true,
  }) async {
    final uri = Uri.tryParse(base);
    final isLoopback = uri != null &&
        uri.scheme == 'http' &&
        (uri.host == 'localhost' ||
            uri.host == '127.0.0.1' ||
            uri.host == '::1');
    if (uri == null ||
        (uri.scheme != 'https' && !isLoopback) ||
        uri.userInfo.isNotEmpty ||
        token.isEmpty ||
        _stopped) {
      return false;
    }
    _endpoint = uri
        .resolve('/api/voice/live')
        .replace(scheme: uri.scheme == 'https' ? 'wss' : 'ws');
    _token = token;
    _chat = chat;
    _speechLanguage = switch (speechLanguage.trim().toLowerCase()) {
      'mr' || 'mr-in' => 'mr-IN',
      'hi' || 'hi-in' => 'hi-IN',
      'en' || 'en-in' => 'en-IN',
      _ => 'auto',
    };
    _pauseMs = pauseMs.clamp(600, 3000);
    _allowInterruptions = allowInterruptions;
    _phase(VoicePhase.connecting);
    try {
      if (_stopped) return false;
      channel.setMethodCallHandler(_native);
      return await _connect();
    } catch (_) {
      return false;
    }
  }

  Future<bool> _connect() async {
    final epoch = ++_epoch;
    final ready = Completer<bool>();
    void fail(String reason) {
      if (_stopped || epoch != _epoch) return;
      if (!ready.isCompleted) {
        ready.complete(false);
      } else if (_connected) {
        unawaited(_lost(reason));
      }
    }

    final open = connect(_endpoint, {
      'Authorization': 'Bearer $_token',
      'X-Chat-Session': _chat,
      'X-Speech-Language': _speechLanguage,
      'X-Pause-Ms': '$_pauseMs',
      'X-Allow-Interruptions': _allowInterruptions ? '1' : '0',
      if (playbackOnly) 'X-Voice-Mode': 'playback',
    });
    unawaited(open.then<void>((ws) {
      if (_stopped || epoch != _epoch) unawaited(ws.close());
    }, onError: (_) {}));
    final socket = await open.timeout(const Duration(seconds: 7));
    if (_stopped || epoch != _epoch) return false;
    _socket = socket;
    socket.pingInterval = const Duration(seconds: 10);
    _order = VoiceOrder();
    _gate = AudioGate(frameMs: 20);
    _sequence = _ack = 0;
    socket.listen((raw) {
      if (_stopped || epoch != _epoch) return;
      try {
        if (raw is! String || raw.length > 32768) return fail('protocol');
        final event = jsonDecode(raw) as Map<String, dynamic>;
        if (event['type'] == 'error') return fail(event['code'] as String);
        if (!_order.accept(event)) return;
        if (event['type'] == 'session.ready') {
          if (event['codec'] != 'linear16' || event['rate'] != 16000) {
            return fail('codec');
          }
          ready.complete(true);
        } else {
          _event(event, epoch);
        }
      } catch (_) {
        fail('protocol');
      }
    }, onDone: () => fail('unavailable'), onError: (_) => fail('unavailable'));
    if (!await ready.future.timeout(const Duration(seconds: 9)) ||
        _stopped ||
        epoch != _epoch ||
        socket.readyState != WebSocket.open) {
      return false;
    }
    _connected = true;
    _retries = 0;
    await channel.invokeMethod(playbackOnly ? 'startPlayback' : 'start');
    if (!active || epoch != _epoch) return false;
    _phase(VoicePhase.listening);
    return true;
  }

  Future<void> _lost(String code) async {
    if (_stopped || !_connected) return;
    _connected = false;
    ++_epoch;
    _finish();
    _closeSocket();
    await _stopMic();
    if (_stopped) return;
    onPartial('');
    if (!playbackOnly &&
        const {'unavailable', 'timeout', 'backpressure', 'busy'}
            .contains(code)) {
      // Try one fast reconnect; if cloud voice is still unreachable, hand off to
      // local device voice immediately instead of stalling for 30+ seconds.
      _phase(VoicePhase.reconnecting);
      if (!_stopped && _retries < 1) {
        _retries++;
        await Future<void>.delayed(const Duration(milliseconds: 400));
        if (_stopped) return;
        try {
          if (await _connect()) return;
        } catch (_) {
          ++_epoch;
          _connected = false;
          _closeSocket();
          await _stopMic();
        }
      }
    }
    if (!_stopped) {
      _phase(VoicePhase.error);
      onFailure(code);
    }
  }

  void _control(String type, [Map<String, dynamic> fields = const {}]) {
    if (!active) return;
    _socket?.add(jsonEncode({
      'type': type,
      'seq': ++_sequence,
      'session': _order.session,
      'turn': _order.turn,
      ...fields
    }));
  }

  void setLanguage(String language) {
    _control('language.set', {'language': language});
  }

  void updateSettings({bool? allowInterruptions, int? pauseMs}) {
    final fields = <String, dynamic>{};
    if (allowInterruptions != null) {
      _allowInterruptions = allowInterruptions;
      fields['allow_interruptions'] = allowInterruptions;
    }
    if (pauseMs != null) {
      _pauseMs = pauseMs.clamp(600, 3000);
      fields['pause_ms'] = _pauseMs;
    }
    if (fields.isNotEmpty) {
      _control('settings.update', fields);
    }
  }

  Future<void> _native(MethodCall call) async {
    if (!active) return;
    switch (call.method) {
      case 'lost':
        await _lost('focus');
      case 'route':
        await _lost('unavailable');
      case 'drained':
        if (_order.playing == call.arguments) _finish();
      case 'frame':
        final data = call.arguments as Map<Object?, Object?>;
        final rms = (data['rms'] as num).toDouble();
        final hpRms = (data['hpRms'] as num?)?.toDouble();
        final zcr = (data['zcr'] as num?)?.toDouble();
        final voiceHint = data['voice'] as bool?;
        final now = DateTime.now();
        if (now.difference(_lastLevelAt).inMilliseconds >= 100) {
          _lastLevelAt = now;
          onLevel((rms / 4000).clamp(.05, 1.0));
        }
        final pcm = data['pcm'] as Uint8List;
        for (final frame in _gate.push(
          pcm,
          rms,
          hpRms: hpRms,
          zcr: zcr,
          voiceHint: voiceHint,
        )) {
          final maxInFlight = frame.length <= 640 ? 120 : 60;
          if (_sequence - _ack > maxInFlight) return _lost('backpressure');
          final packet = Uint8List(4 + frame.length);
          ByteData.view(packet.buffer).setUint32(0, ++_sequence);
          packet.setRange(4, packet.length, frame);
          _socket?.add(packet);
        }
    }
  }

  void _event(Map<String, dynamic> event, int epoch) {
    switch (event['type']) {
      case 'audio.ack':
        _ack = event['accepted'] as int;
      case 'state.changed':
        if (event['state'] == 'transcribing') {
          // Only interrupt active playback when the user allows interruptions.
          if (speaking && _allowInterruptions) {
            _interrupted = true;
            interrupt(notify: false);
          }
          _phase(VoicePhase.transcribing);
        } else {
          _phase(VoicePhase.listening);
        }
      case 'transcript.partial':
        onPartial(event['text'] as String);
      case 'transcript.final':
        interrupt(notify: false);
        _interrupted = false;
        onPartial('');
        _phase(VoicePhase.processing);
        lastVerbatimTranscript = event['verbatim_transcript'] as String?;
        lastNeedsClarification = event['needs_clarification'] == true;
        final turn = _order.turn;
        if (_pending >= 3) {
          unawaited(_lost('backpressure'));
          return;
        }
        _pending++;
        _dispatch = _dispatch.then((_) async {
          if (epoch == _epoch && active) {
            await onFinal(
                event['text'] as String, event['language'] as String, turn);
          }
        }).catchError((_) {
          if (epoch == _epoch) unawaited(_lost('chat'));
        }).whenComplete(() {
          _pending--;
          if (active &&
              epoch == _epoch &&
              turn == _order.turn &&
              !speaking &&
              !_interrupted) {
            _phase(VoicePhase.listening);
          }
        });
      case 'audio.chunk':
        receivedAudio = true;
        _phase(VoicePhase.speaking);
        _output(
            'play',
            {'id': _order.turn, 'pcm': base64Decode(event['pcm'] as String)},
            epoch);
      case 'audio.end':
        _output('end', {'id': _order.turn}, epoch);
      case 'audio.error':
        final errCode = (event['code'] ?? 'unavailable').toString();
        _finish();
        onAudioError?.call(errCode);
    }
  }

  void _output(String method, Map<String, dynamic> data, int epoch) {
    unawaited(channel.invokeMethod<void>(method, data).catchError((_) {
      if (epoch == _epoch && _order.playing == data['id']) interrupt();
    }));
  }

  String? get session => _order.session;
  bool current(String? session, int turn) =>
      active &&
      _order.session == session &&
      _order.turn == turn &&
      !_interrupted;

  Future<void> speak(String text, String language, int turn) async {
    if (!active || _interrupted || turn != _order.turn || speaking) return;
    receivedAudio = false;
    _order.playing = turn;
    final done = _playback = Completer<void>();
    _deadline = Timer(const Duration(seconds: 50), interrupt);
    _control('assistant.final', {
      'text': String.fromCharCodes(text.runes.take(900)),
      'language': language
    });
    await done.future;
  }

  /// Sends one completed conversational sentence/phrase over the warm TTS WS.
  /// Only the final chunk emits `audio.end`, giving continuous gapless playback.
  void speakChunk(
    String text,
    String language,
    int turn,
    int chunkIdx, {
    bool isFinal = false,
  }) {
    if (!active || _interrupted || turn != _order.turn) return;
    if (!speaking) {
      receivedAudio = false;
      _order.playing = turn;
      _playback = Completer<void>();
      _deadline = Timer(const Duration(seconds: 50), interrupt);
    }
    _control('assistant.chunk', {
      'text': String.fromCharCodes(text.runes.take(900)),
      'language': language,
      'chunk_idx': chunkIdx,
      'final': isFinal,
    });
  }

  void _finish() {
    _order.playing = null;
    _deadline?.cancel();
    _playback?.complete();
    _playback = null;
    if (active && !_interrupted) _phase(VoicePhase.listening);
  }

  void interrupt({bool notify = true}) {
    if (!speaking) return;
    if (notify) _control('playback.interrupt');
    unawaited(channel.invokeMethod<void>('flush').catchError((_) {}));
    _finish();
  }

  void _closeSocket() {
    final socket = _socket;
    _socket = null;
    if (socket != null) unawaited(socket.close());
  }

  Future<void> _stopMic() async {
    try {
      await channel.invokeMethod('stop');
    } catch (_) {}
  }

  Future<void> close() async {
    if (_stopped) return;
    _control('session.stop');
    _stopped = true;
    _token = '';
    ++_epoch;
    phase = VoicePhase.ended;
    _finish();
    _closeSocket();
    channel.setMethodCallHandler(null);
    await _stopMic();
  }
}
