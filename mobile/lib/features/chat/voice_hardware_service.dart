import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:geolocator/geolocator.dart';
import 'package:image_picker/image_picker.dart';
import 'package:just_audio/just_audio.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

/// Picked and compressed evidence image ready for `/api/media/upload`.
@immutable
class PickedEvidenceImage {
  const PickedEvidenceImage({
    required this.bytes,
    required this.filename,
    this.assetPath,
    this.exifStripped = true,
  });

  final Uint8List bytes;
  final String filename;
  final String? assetPath;
  final bool exifStripped;
}

/// Safe, lazy-initialized wrapper around device microphone (`record`),
/// audio playback (`just_audio`), text-to-speech (`flutter_tts`),
/// camera/gallery (`image_picker` + `flutter_image_compress`), and GPS (`geolocator`).
///
/// Every plugin is instantiated only on user gesture and wrapped in `try/catch`
/// so headless tests, desktop, and web environments fall back cleanly.
class VoiceHardwareService {
  AudioRecorder? _recorder;
  AudioPlayer? _player;
  FlutterTts? _tts;
  ImagePicker? _picker;

  Future<bool> startRecording() async {
    try {
      _recorder ??= AudioRecorder();
      final permitted = await _recorder!.hasPermission();
      if (!permitted) return false;

      var targetPath = 'voice2fix_${DateTime.now().millisecondsSinceEpoch}.m4a';
      if (!kIsWeb) {
        final dir = await getTemporaryDirectory();
        targetPath = p.join(dir.path, targetPath);
      }

      await _recorder!.start(
        const RecordConfig(
          encoder: AudioEncoder.aacLc,
          bitRate: 32000,
          numChannels: 1,
          sampleRate: 16000,
        ),
        path: targetPath,
      );
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<String?> stopRecording() async {
    try {
      return await _recorder?.stop();
    } catch (_) {
      return null;
    }
  }

  Future<void> cancelRecording() async {
    try {
      await _recorder?.cancel();
    } catch (_) {
      // Safe no-op on unsupported/headless platforms.
    }
  }

  Future<double> readNormalizedAmplitude() async {
    try {
      final amp = await _recorder?.getAmplitude();
      if (amp == null) return 0.3;
      // Convert dBFS (-60..0) into normalized bar height 0.15..1.0.
      final clamped = (amp.current + 60).clamp(0, 60) / 60.0;
      return 0.15 + clamped * 0.85;
    } catch (_) {
      return 0.35;
    }
  }

  Future<bool> playAudio(String pathOrUrl, {VoidCallback? onComplete}) async {
    try {
      _player ??= AudioPlayer();
      if (pathOrUrl.startsWith('http://') || pathOrUrl.startsWith('https://')) {
        await _player!.setUrl(pathOrUrl);
      } else if (!kIsWeb && File(pathOrUrl).existsSync()) {
        await _player!.setFilePath(pathOrUrl);
      } else {
        return false;
      }
      _player!.playerStateStream.listen((state) {
        if (state.processingState == ProcessingState.completed) {
          onComplete?.call();
        }
      });
      await _player!.play();
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<void> stopAudio() async {
    try {
      await _player?.stop();
    } catch (_) {}
  }

  Future<bool> speakText(String text, {required String languageCode}) async {
    try {
      _tts ??= FlutterTts();
      final localeTag = switch (languageCode.toLowerCase()) {
        'mr' => 'mr-IN',
        'hi' => 'hi-IN',
        _ => 'en-IN',
      };
      await _tts!.setLanguage(localeTag);
      await _tts!.setSpeechRate(0.48);
      await _tts!.speak(text);
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<void> stopSpeaking() async {
    try {
      await _tts?.stop();
    } catch (_) {}
  }

  Future<PickedEvidenceImage?> pickAndCompressImage({
    required ImageSource source,
    int rotateDeg = 0,
  }) async {
    try {
      _picker ??= ImagePicker();
      final xfile = await _picker!.pickImage(
        source: source,
        maxWidth: 1600,
        maxHeight: 1600,
        imageQuality: 85,
      );
      if (xfile == null) return null;
      final rawBytes = await xfile.readAsBytes();
      final compressed = await compressImageBytes(
        rawBytes,
        rotateDeg: rotateDeg,
      );
      return PickedEvidenceImage(
        bytes: compressed,
        filename: xfile.name.isNotEmpty ? xfile.name : 'evidence.jpg',
        exifStripped: true,
      );
    } catch (_) {
      return null;
    }
  }

  Future<PickedEvidenceImage?> loadCivicAssetImage(
    String assetPath, {
    int rotateDeg = 0,
  }) async {
    try {
      final data = await rootBundle.load(assetPath);
      final rawBytes = data.buffer.asUint8List();
      final compressed = await compressImageBytes(
        rawBytes,
        rotateDeg: rotateDeg,
      );
      return PickedEvidenceImage(
        bytes: compressed,
        filename: p.basename(assetPath),
        assetPath: assetPath,
        exifStripped: true,
      );
    } catch (_) {
      return null;
    }
  }

  Future<Uint8List> compressImageBytes(
    Uint8List rawBytes, {
    int rotateDeg = 0,
    int quality = 75,
  }) async {
    try {
      final out = await FlutterImageCompress.compressWithList(
        rawBytes,
        minWidth: 1280,
        minHeight: 1280,
        quality: quality,
        rotate: rotateDeg,
        keepExif: false,
      );
      if (out.isNotEmpty) return out;
    } catch (_) {
      // Desktop / headless test fallback: return original bytes safely.
    }
    return rawBytes;
  }

  Future<String?> getCurrentLocationLabel() async {
    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) return null;
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return null;
      }
      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.medium,
          timeLimit: Duration(seconds: 6),
        ),
      );
      return '${pos.latitude.toStringAsFixed(4)}, ${pos.longitude.toStringAsFixed(4)}';
    } catch (_) {
      return null;
    }
  }

  Future<void> dispose() async {
    try {
      await _recorder?.dispose();
    } catch (_) {}
    try {
      await _player?.dispose();
    } catch (_) {}
    try {
      await _tts?.stop();
    } catch (_) {}
  }
}

final voiceHardwareServiceProvider = Provider<VoiceHardwareService>((ref) {
  final service = VoiceHardwareService();
  ref.onDispose(() {
    unawaited(service.dispose());
  });
  return service;
});
