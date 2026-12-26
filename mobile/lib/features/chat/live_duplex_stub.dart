import 'dart:async';
import 'dart:collection';

import 'package:flutter/services.dart';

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

/// Every frame, including silence, reaches provider endpointing.
Uint8List encodePcmFrame(Uint8List frame, int sequence) {
  if (frame.length != 640 && frame.length != 1280) {
    throw ArgumentError('Expected a 20 or 40 ms 16 kHz PCM16 frame');
  }
  final packet = Uint8List(frame.length + 4);
  ByteData.view(packet.buffer).setUint32(0, sequence);
  packet.setRange(4, packet.length, frame);
  return packet;
}

/// Noise-aware local voice gate with asymmetric floor tracking, ZCR &
/// high-pass band filtering, 2-frame onset confirmation (or immediate strong
/// onset), and pre-roll/hangover buffers sized by frame duration.
class AudioGate {
  AudioGate({this.frameMs = 40});
  final int frameMs;
  late final int _leadMax = frameMs <= 20 ? 18 : 10;
  late final int _tailMax = frameMs <= 20 ? 60 : 35;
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
  LiveDuplex({
    required this.onPhase,
    this.connect,
    this.playbackOnly = false,
    required this.onPartial,
    required this.onLevel,
    required this.onFinal,
    required this.onFailure,
    this.onAudioError,
  });

  final bool playbackOnly;
  bool receivedAudio = false;
  String? openFailure;
  String provider = 'web';
  String? lastVerbatimTranscript;
  bool lastNeedsClarification = false;
  final Future<dynamic> Function(Uri, Map<String, String>)? connect;
  final void Function(VoicePhase) onPhase;
  final void Function(String) onPartial;
  final void Function(double) onLevel;
  final Future<void> Function(String, String, int) onFinal;
  final void Function(String) onFailure;
  final void Function(String)? onAudioError;

  static const channel = MethodChannel('com.voice2fix.civic/duplex');
  static const permissions = MethodChannel('com.voice2fix.civic/speech');

  VoicePhase phase = VoicePhase.idle;
  bool get active => false;
  bool get speaking => false;
  String? get session => null;

  static Future<bool> permitted() async => false;

  Future<bool> open(
    String base,
    String token,
    String chat, {
    String speechLanguage = 'auto',
    int pauseMs = 1600,
    bool allowInterruptions = true,
  }) async =>
      false;

  bool current(String? session, int turn) => false;

  void setLanguage(String language) {}

  void updateSettings({bool? allowInterruptions, int? pauseMs}) {}

  Future<void> speak(String text, String language, int turn) async {}

  void speakChunk(
    String text,
    String language,
    int turn,
    int chunkIdx, {
    bool isFinal = false,
  }) {}

  void interrupt({bool notify = true}) {}

  Future<void> close() async {
    phase = VoicePhase.ended;
  }
}
