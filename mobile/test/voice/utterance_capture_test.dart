import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/voice/audio/utterance_capture.dart';

void main() {
  late UtteranceCapture capture;
  late List<String> errors;
  late List<Uint8List> clips;
  var starts = 0;

  void feed(int frames, int sample) {
    for (var i = 0; i < frames; i++) {
      final pcm = Int16List(320)..fillRange(0, 320, sample);
      capture.accept({'pcm': pcm.buffer.asUint8List(), 'rms': sample.abs()});
    }
  }

  setUp(() {
    starts = 0;
    clips = [];
    errors = [];
    capture = UtteranceCapture(
      pauseMs: 400,
      maxFrames: 100,
      onLevel: (_) {},
      onSpeechStart: () => starts++,
      onUtterance: clips.add,
      onError: errors.add,
    );
  });

  test('only a bounded final WAV includes pre-roll and short pauses', () {
    feed(100, 0);
    feed(10, 900);
    feed(10, 0);
    feed(9, 500);
    feed(19, 0);
    expect(clips, isEmpty);
    feed(1, 0);
    expect(starts, 1);
    expect(errors, isEmpty);
    final wav = clips.single;
    expect(String.fromCharCodes(wav.take(4)), 'RIFF');
    expect(wav.length, 44 + (15 + 10 + 10 + 9 + 20) * 640);
    final data = ByteData.sublistView(wav);
    expect(data.getUint32(24, Endian.little), 16000);
    expect(data.getUint32(40, Endian.little), wav.length - 44);
    expect(data.getInt16(44 + 15 * 640, Endian.little), 900);
  });

  test('silence, click and suppressed playback cannot become uploads', () {
    feed(3, 800);
    feed(22, 0);
    feed(21, 900);
    capture.suppressed = true;
    feed(40, 1500);
    capture.suppressed = false;
    feed(30, 0);
    expect(clips, isEmpty);
    expect(errors, isEmpty);
  });

  test('corrupt and oversized clips never publish partial words', () {
    capture.accept({'pcm': Uint8List(100), 'rms': double.nan});
    feed(100, 900);
    expect(errors, ['audio_format', 'turn_too_long']);
    expect(clips, isEmpty);
  });
}
