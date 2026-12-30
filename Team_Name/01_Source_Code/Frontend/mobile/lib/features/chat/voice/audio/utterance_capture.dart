import 'dart:collection';
import 'dart:math' as math;
import 'dart:typed_data';

/// Endpoints the existing Android channel's 20 ms, mono 16 kHz PCM16 frames.
/// No disk, timestamps, timers, or concurrent recognizer.
class UtteranceCapture {
  UtteranceCapture({
    required this.pauseMs,
    required this.onLevel,
    required this.onSpeechStart,
    required this.onUtterance,
    required this.onError,
    this.maxFrames = 1200,
  });

  int pauseMs;
  final int maxFrames;
  final void Function(double) onLevel;
  final void Function() onSpeechStart;
  final void Function(Uint8List) onUtterance;
  final void Function(String) onError;
  final _lead = Queue<Uint8List>();
  final _clip = BytesBuilder(copy: false);
  var _floor = 80.0;
  int _run = 0, _voiced = 0, _quiet = 0, _ticks = 0;
  bool _suppressed = false;

  void reset() {
    _lead.clear();
    _clip.clear();
    _run = _voiced = _quiet = 0;
  }

  set suppressed(bool value) {
    if (_suppressed != value) reset();
    _suppressed = value;
  }

  void accept(Object? frame) {
    if (_suppressed) return;
    final pcm = frame is Map ? frame['pcm'] : null;
    final rms = frame is Map ? frame['rms'] : null;
    if (pcm is! Uint8List ||
        pcm.length != 640 ||
        rms is! num ||
        !rms.isFinite ||
        rms < 0 ||
        rms > 32768) {
      reset();
      onError('audio_format');
      return;
    }
    if (++_ticks % 5 == 0) onLevel((rms / 4000).clamp(.05, 1.0));
    final speaking = rms >= math.max(180, _floor * 2.8);
    if (_clip.isEmpty) {
      if (!speaking) _floor = 0.94 * _floor + 0.06 * rms;
      _lead.add(pcm);
      if (_lead.length > 18) _lead.removeFirst();
      _run = speaking ? _run + 1 : 0;
      if (_run < 3) return;
      for (final bytes in _lead) {
        _clip.add(bytes);
      }
      _lead.clear();
      _voiced = _run;
      onSpeechStart();
      return;
    }
    _clip.add(pcm);
    if (speaking) _voiced++;
    _quiet = speaking ? 0 : _quiet + 1;
    if (_quiet * 20 >= pauseMs.clamp(300, 2500)) {
      final samples = _voiced >= 8 ? _clip.takeBytes() : null;
      reset();
      if (samples != null) onUtterance(_asWav(samples));
    } else if (_clip.length >= maxFrames * 640) {
      reset();
      onError('turn_too_long');
    }
  }

  static Uint8List _asWav(Uint8List pcm) {
    final wav = Uint8List(44 + pcm.length);
    final data = ByteData.sublistView(wav);
    void word(int i, int value) => data.setUint16(i, value, Endian.little);
    void dword(int i, int value) => data.setUint32(i, value, Endian.little);
    wav.setAll(0, 'RIFF'.codeUnits);
    dword(4, 36 + pcm.length);
    wav.setAll(8, 'WAVEfmt '.codeUnits);
    dword(16, 16);
    word(20, 1);
    word(22, 1);
    dword(24, 16000);
    dword(28, 32000);
    word(32, 2);
    word(34, 16);
    wav.setAll(36, 'data'.codeUnits);
    dword(40, pcm.length);
    wav.setAll(44, pcm);
    return wav;
  }
}
