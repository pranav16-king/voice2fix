import 'dart:async';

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

import '../../core/utils/local_file_bytes.dart';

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

class EvidencePermissionException implements Exception {
  const EvidencePermissionException();
}

enum LocationCaptureIssue { serviceDisabled, denied, deniedForever, unavailable }

class LocationCaptureException implements Exception {
  const LocationCaptureException(this.issue);
  final LocationCaptureIssue issue;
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
  StreamSubscription<PlayerState>? _playerStateSub;
  int _playGeneration = 0;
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
      await _playerStateSub?.cancel();
      _playerStateSub = null;
      final generation = ++_playGeneration;

      if (pathOrUrl.startsWith('http://') ||
          pathOrUrl.startsWith('https://') ||
          pathOrUrl.startsWith('blob:')) {
        await _player!.setUrl(pathOrUrl);
      } else if (!kIsWeb && localAudioPathExists(pathOrUrl)) {
        await _player!.setFilePath(pathOrUrl);
      } else {
        return false;
      }

      _playerStateSub = _player!.playerStateStream.listen((state) {
        if (generation != _playGeneration) return;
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
    _playGeneration++;
    try {
      await _playerStateSub?.cancel();
      _playerStateSub = null;
    } catch (_) {}
    try {
      await _player?.stop();
    } catch (_) {}
  }

  Completer<void>? _ttsDoneCompleter;

  Future<bool> speakText(String text, {required String languageCode}) async {
    try {
      if (_tts == null) {
        _tts = FlutterTts();
        _tts!.setCompletionHandler(() {
          if (_ttsDoneCompleter != null && !_ttsDoneCompleter!.isCompleted) {
            _ttsDoneCompleter!.complete();
          }
        });
        _tts!.setCancelHandler(() {
          if (_ttsDoneCompleter != null && !_ttsDoneCompleter!.isCompleted) {
            _ttsDoneCompleter!.complete();
          }
        });
        _tts!.setErrorHandler((_) {
          if (_ttsDoneCompleter != null && !_ttsDoneCompleter!.isCompleted) {
            _ttsDoneCompleter!.complete();
          }
        });
        try {
          await _tts!.awaitSpeakCompletion(true);
        } catch (_) {}
      }
      if (_ttsDoneCompleter != null && !_ttsDoneCompleter!.isCompleted) {
        _ttsDoneCompleter!.complete();
      }
      final completer = Completer<void>();
      _ttsDoneCompleter = completer;

      final localeTag = switch (languageCode.toLowerCase()) {
        'mr' => 'mr-IN',
        'hi' => 'hi-IN',
        _ => 'en-IN',
      };
      try {
        await _tts!.setLanguage(localeTag);
      } catch (_) {}
      try {
        await _tts!.setVolume(1.0);
        await _tts!.setSpeechRate(kIsWeb ? 0.96 : 0.48);
      } catch (_) {}

      await _tts!.speak(text);
      final waitMs = (text.length * 95).clamp(3200, 32000);
      await completer.future.timeout(
        Duration(milliseconds: waitMs),
        onTimeout: () {},
      );
      if (identical(_ttsDoneCompleter, completer)) {
        _ttsDoneCompleter = null;
      }
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<void> stopSpeaking() async {
    if (_ttsDoneCompleter != null && !_ttsDoneCompleter!.isCompleted) {
      _ttsDoneCompleter!.complete();
    }
    _ttsDoneCompleter = null;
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
    } on PlatformException catch (error) {
      final code = error.code.toLowerCase();
      if (code.contains('denied') || code.contains('permission')) {
        throw const EvidencePermissionException();
      }
      rethrow;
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
      if (!serviceEnabled) {
        throw const LocationCaptureException(LocationCaptureIssue.serviceDisabled);
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.deniedForever) {
        throw const LocationCaptureException(LocationCaptureIssue.deniedForever);
      }
      if (permission == LocationPermission.denied) {
        throw const LocationCaptureException(LocationCaptureIssue.denied);
      }
      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.medium,
          timeLimit: Duration(seconds: 6),
        ),
      );
      return '${pos.latitude.toStringAsFixed(4)}, ${pos.longitude.toStringAsFixed(4)}';
    } on LocationCaptureException {
      rethrow;
    } catch (_) {
      throw const LocationCaptureException(LocationCaptureIssue.unavailable);
    }
  }

  Future<bool> openAppSettings() => Geolocator.openAppSettings();

  Future<bool> openLocationSettings() => Geolocator.openLocationSettings();

  Future<void> dispose() async {
    _playGeneration++;
    try {
      await _playerStateSub?.cancel();
      _playerStateSub = null;
    } catch (_) {}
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
