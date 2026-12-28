import 'dart:typed_data';

const int kPcmSampleRateHz = 16000;
const int kPcmBytesPerSample = 2;
const int kPcmFrameDurationMs = 20;
const int kPcmFrameBytes =
    (kPcmSampleRateHz * kPcmBytesPerSample * kPcmFrameDurationMs) ~/ 1000;
const int kMinPreRollMs = 300;
const int kMaxPreRollMs = 500;
const int kDefaultPreRollMs = 400;

/// Converts little-endian signed 16-bit mono PCM bytes to normalized floats
/// in `[-1.0, 1.0]`. Throws [FormatException] for odd byte lengths.
Float32List pcm16ToFloat(Uint8List pcmBytes) {
  if (pcmBytes.lengthInBytes.isOdd) {
    throw FormatException(
      'PCM16 byte length must be even, got ${pcmBytes.lengthInBytes}.',
    );
  }
  final sampleCount = pcmBytes.lengthInBytes ~/ kPcmBytesPerSample;
  final out = Float32List(sampleCount);
  final view = ByteData.sublistView(pcmBytes);
  for (var i = 0; i < sampleCount; i++) {
    out[i] = view.getInt16(i * kPcmBytesPerSample, Endian.little) / 32768.0;
  }
  return out;
}

/// Byte-boundary-safe 16 kHz mono PCM16 frame assembler emitting exact
/// 640-byte (20 ms) frames alongside a bounded 300-500 ms pre-roll ring buffer.
class PcmFrameAssembler {
  PcmFrameAssembler({
    this.frameBytes = kPcmFrameBytes,
    int preRollMs = kDefaultPreRollMs,
  })  : assert(frameBytes > 0 && frameBytes.isEven, 'frameBytes must be positive and even'),
        _maxPreRollFrames = _computePreRollFrames(preRollMs, frameBytes),
        _carry = Uint8List(frameBytes),
        _ring = List<Uint8List?>.filled(
          _computePreRollFrames(preRollMs, frameBytes),
          null,
        );

  final int frameBytes;
  final int _maxPreRollFrames;
  final Uint8List _carry;
  final List<Uint8List?> _ring;

  int _carryLen = 0;
  int _ringHead = 0;
  int _ringCount = 0;
  int _evictedPreRollFrames = 0;

  static int _computePreRollFrames(int preRollMs, int frameBytes) {
    final boundedMs = preRollMs.clamp(kMinPreRollMs, kMaxPreRollMs);
    final frameMs = (frameBytes / (kPcmSampleRateHz * kPcmBytesPerSample)) * 1000;
    final count = (boundedMs / frameMs).floor();
    return count < 1 ? 1 : count;
  }

  int get bufferedRemainderBytes => _carryLen;
  int get preRollFrameCount => _ringCount;
  int get preRollCapacityFrames => _maxPreRollFrames;
  int get preRollEvictedCount => _evictedPreRollFrames;

  /// Consumes an arbitrarily sized PCM byte chunk (including odd lengths) and
  /// returns zero or more complete [frameBytes]-sized frames.
  List<Uint8List> push(Uint8List chunk) {
    if (chunk.isEmpty) return const <Uint8List>[];
    final emitted = <Uint8List>[];
    var offset = 0;

    while (offset < chunk.length) {
      final remainingInCarry = frameBytes - _carryLen;
      final remainingInChunk = chunk.length - offset;
      final copyCount = remainingInChunk < remainingInCarry
          ? remainingInChunk
          : remainingInCarry;

      _carry.setRange(_carryLen, _carryLen + copyCount, chunk, offset);
      _carryLen += copyCount;
      offset += copyCount;

      if (_carryLen == frameBytes) {
        final frame = Uint8List.fromList(_carry);
        _carryLen = 0;
        emitted.add(frame);
        _pushPreRoll(frame);
      }
    }

    return emitted;
  }

  void _pushPreRoll(Uint8List frame) {
    if (_ringCount < _maxPreRollFrames) {
      final writeIndex = (_ringHead + _ringCount) % _maxPreRollFrames;
      _ring[writeIndex] = frame;
      _ringCount += 1;
    } else {
      _ring[_ringHead] = frame;
      _ringHead = (_ringHead + 1) % _maxPreRollFrames;
      _evictedPreRollFrames += 1;
    }
  }

  /// Returns buffered pre-roll frames oldest-to-newest without clearing.
  List<Uint8List> peekPreRoll() {
    if (_ringCount == 0) return const <Uint8List>[];
    final out = <Uint8List>[];
    for (var i = 0; i < _ringCount; i++) {
      final frame = _ring[(_ringHead + i) % _maxPreRollFrames];
      if (frame != null) {
        out.add(Uint8List.fromList(frame));
      }
    }
    return out;
  }

  /// Returns and clears buffered pre-roll frames oldest-to-newest.
  List<Uint8List> drainPreRoll() {
    final frames = peekPreRoll();
    for (var i = 0; i < _ring.length; i++) {
      _ring[i] = null;
    }
    _ringHead = 0;
    _ringCount = 0;
    return frames;
  }

  /// Returns any incomplete carry bytes on stream end (optionally zero-padded
  /// to a full frame). Returns `null` when no residue exists.
  Uint8List? flushRemainder({bool padWithSilence = false}) {
    if (_carryLen == 0) return null;
    if (padWithSilence) {
      final padded = Uint8List(frameBytes);
      padded.setRange(0, _carryLen, _carry);
      _carryLen = 0;
      return padded;
    }
    final remainder = Uint8List.fromList(_carry.sublist(0, _carryLen));
    _carryLen = 0;
    return remainder;
  }

  void reset() {
    _carryLen = 0;
    _ringHead = 0;
    _ringCount = 0;
    _evictedPreRollFrames = 0;
    for (var i = 0; i < _ring.length; i++) {
      _ring[i] = null;
    }
  }
}
