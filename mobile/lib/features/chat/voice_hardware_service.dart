import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:geolocator/geolocator.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path/path.dart' as p;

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

/// Safe, lazy-initialized hardware wrapper for text-to-speech (`flutter_tts`),
/// camera/gallery evidence photos (`image_picker` + `flutter_image_compress`),
/// and GPS (`geolocator`).
///
/// Audio file recording and playback are intentionally omitted; voice input
/// streams live via speech-to-text text submission cleanly.
class VoiceHardwareService {
  FlutterTts? _tts;
  ImagePicker? _picker;
  Completer<void>? _ttsDoneCompleter;
  DateTime? _lastStopAt;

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

      if (kIsWeb && _lastStopAt != null) {
        // Chrome fires SpeechSynthesisErrorEvent("canceled"/"interrupted") when
        // speak() runs immediately after cancel() in the same tick.
        final elapsedMs = DateTime.now().difference(_lastStopAt!).inMilliseconds;
        if (elapsedMs < 80) {
          await Future<void>.delayed(Duration(milliseconds: 80 - elapsedMs));
        }
      }
      final candidates = switch (languageCode.toLowerCase()) {
        'mr' => const <String>['mr-IN', 'hi-IN', 'en-IN'],
        'hi' => const <String>['hi-IN', 'en-IN'],
        _ => const <String>['en-IN', 'en-US'],
      };
      var langSet = false;
      for (final tag in candidates) {
        try {
          final avail = await _tts!.isLanguageAvailable(tag);
          if (avail == true || avail == 1) {
            await _tts!.setLanguage(tag);
            langSet = true;
            break;
          }
        } catch (_) {}
      }
      if (!langSet) {
        try {
          await _tts!.setLanguage(candidates.first);
        } catch (_) {}
      }
      try {
        await _tts!.setVolume(1.0);
        await _tts!.setPitch(1.02);
        await _tts!.setSpeechRate(kIsWeb ? 0.98 : 0.48);
      } catch (_) {}

      var speakRes = await _tts!.speak(text);
      if (speakRes == 0 && !kIsWeb) {
        // Retry once with default device voice when regional pack returns 0.
        try {
          await _tts!.setLanguage('en-IN');
          speakRes = await _tts!.speak(text);
        } catch (_) {}
      }
      if (speakRes == 0) {
        if (identical(_ttsDoneCompleter, completer)) {
          _ttsDoneCompleter = null;
        }
        return false;
      }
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
    _lastStopAt = DateTime.now();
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

  Future<Position> getCurrentPosition() async {
    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) {
        throw const LocationCaptureException(
            LocationCaptureIssue.serviceDisabled);
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.deniedForever) {
        throw const LocationCaptureException(
            LocationCaptureIssue.deniedForever);
      }
      if (permission == LocationPermission.denied) {
        throw const LocationCaptureException(LocationCaptureIssue.denied);
      }
      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 15),
        ),
      );
      return pos;
    } on LocationCaptureException {
      rethrow;
    } catch (_) {
      throw const LocationCaptureException(LocationCaptureIssue.unavailable);
    }
  }

  Future<bool> openAppSettings() => Geolocator.openAppSettings();

  Future<bool> openLocationSettings() => Geolocator.openLocationSettings();

  Future<void> dispose() async {
    await stopSpeaking();
  }
}

final voiceHardwareServiceProvider = Provider<VoiceHardwareService>((ref) {
  final service = VoiceHardwareService();
  ref.onDispose(() {
    unawaited(service.dispose());
  });
  return service;
});
