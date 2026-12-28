import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:geolocator/geolocator.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path/path.dart' as p;

import 'web_tts_helper.dart';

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

/// Safe, lazy-initialized hardware wrapper for on-device female text-to-speech
/// (`flutter_tts`), camera/gallery evidence photos (`image_picker` +
/// `flutter_image_compress`), and GPS (`geolocator`).
///
/// Uses zero bundled ML weights so the compressed APK stays well under 50 MB.
class VoiceHardwareService {
  FlutterTts? _tts;
  ImagePicker? _picker;
  Completer<void>? _ttsDoneCompleter;
  DateTime? _lastStopAt;
  final Map<String, Map<String, String>> _selectedVoiceByLang = {};
  List<Map<String, String>>? _cachedVoices;
  String? lastVoiceFallbackNotice;

  static String _languageDisplayName(String langKey) => switch (langKey) {
        'mr' => 'Marathi',
        'hi' => 'Hindi',
        _ => 'English',
      };

  // Known female voice identifiers/names across Android Google TTS, Samsung,
  // Microsoft Edge/Windows, and Apple voices for Marathi, Hindi, and Indian English.
  static const Map<String, List<String>> _preferredFemaleTokensByLang = {
    'mr': <String>[
      'mr-in-x-mrf',
      'mr-in-x-mra',
      'mr-in-x-mrc',
      'mr-in-x-mre',
      'aarohi',
      'kavita',
      'radhika',
      'swara',
      'supriya',
      'sneha',
      'meera',
      'ananya',
      'priya',
      'shruti',
      'female',
    ],
    'hi': <String>[
      'hi-in-x-hia',
      'hi-in-x-hic',
      'hi-in-x-hie',
      'hi-in-x-hif',
      'swara',
      'neerja',
      'ananya',
      'lekha',
      'kalpana',
      'aditi',
      'kajal',
      'priya',
      'shruti',
      'pooja',
      'kavya',
      'female',
    ],
    'en': <String>[
      'en-in-x-ena',
      'en-in-x-enc',
      'en-in-x-ene',
      'neerja',
      'heera',
      'veena',
      'kavya',
      'aditi',
      'ananya',
      'priya',
      'aria',
      'samantha',
      'zira',
      'karen',
      'tessa',
      'moira',
      'fiona',
      'sonia',
      'libby',
      'female',
    ],
  };

  static const List<String> _maleVoiceTokens = <String>[
    'mr-in-x-mrd',
    'mr-in-x-mrb',
    'hi-in-x-hib',
    'hi-in-x-hid',
    'en-in-x-enb',
    'en-in-x-end',
    'prabhat',
    'madhur',
    'hemant',
    'rishi',
    'manohar',
    'arjun',
    'rohan',
    'david',
    'mark',
    'daniel',
    'george',
    'james',
    'ravi',
    'suresh',
    'amit',
    'vikram',
    'andrew',
    'brian',
    'guy',
  ];

  static String _normLocale(String raw) =>
      raw.trim().replaceAll('_', '-').toLowerCase();

  static List<String> _localePriority(String languageCode) {
    final short = languageCode.trim().toLowerCase().split(RegExp(r'[-_]')).first;
    return switch (short) {
      'mr' => const <String>['mr-in', 'mr', 'hi-in', 'hi', 'en-in', 'en'],
      'hi' => const <String>['hi-in', 'hi', 'en-in', 'en'],
      _ => const <String>['en-in', 'en', 'en-gb', 'en-us'],
    };
  }

  /// Deterministically rank available device voices to pick the best natural
  /// female voice for Marathi (`mr`), Hindi (`hi`), or Indian English (`en`).
  @visibleForTesting
  static Map<String, String>? selectBestFemaleVoice(
    List<Map<String, String>> voices, {
    required String languageCode,
  }) {
    if (voices.isEmpty) return null;
    final short = languageCode.trim().toLowerCase().split(RegExp(r'[-_]')).first;
    final langKey = (short == 'mr' || short == 'hi') ? short : 'en';
    final priority = _localePriority(langKey);
    final femaleTokens =
        _preferredFemaleTokensByLang[langKey] ?? _preferredFemaleTokensByLang['en']!;

    Map<String, String>? bestVoice;
    var bestScore = -10000;

    for (final voice in voices) {
      final name = (voice['name'] ?? '').trim();
      final locale = (voice['locale'] ?? '').trim();
      if (name.isEmpty || locale.isEmpty) continue;

      final normLoc = _normLocale(locale);
      final baseLoc = normLoc.split('-').first;
      final gender = (voice['gender'] ?? '').trim().toLowerCase();
      final haystack = '$name $locale ${voice['features'] ?? ''} ${voice['quality'] ?? ''}'.toLowerCase();

      var localeScore = -1;
      for (var i = 0; i < priority.length; i++) {
        final target = priority[i];
        if (normLoc == target) {
          localeScore = 120 - (i * 18);
          break;
        }
        if (baseLoc == target || normLoc.startsWith('$target-')) {
          localeScore = 105 - (i * 18);
          break;
        }
      }
      if (localeScore < 0) continue;

      var score = localeScore;

      // Strong explicit gender scoring.
      final explicitFemale = gender == 'female' ||
          RegExp(r'\bfemale\b|\bwoman\b|\bgirl\b').hasMatch(haystack);
      final explicitMale = (gender == 'male') ||
          (!explicitFemale &&
              RegExp(r'\bmale\b|\bman\b|\bboy\b').hasMatch(haystack));

      if (explicitFemale) score += 60;
      if (explicitMale) score -= 120;

      // Language-specific female voice IDs & names.
      for (var i = 0; i < femaleTokens.length; i++) {
        final tok = femaleTokens[i];
        if (tok == 'female') continue;
        if (haystack.contains(tok)) {
          // Earlier tokens are exact known Indian female voice IDs/names.
          score += (i < 4) ? 55 : 42;
          break;
        }
      }

      // Strongly penalize known male voice IDs/names.
      for (final tok in _maleVoiceTokens) {
        if (tok.contains('-x-')) {
          if (haystack.contains(tok)) {
            score -= 120;
            break;
          }
        } else if (RegExp('\\b${RegExp.escape(tok)}\\b').hasMatch(haystack)) {
          score -= 110;
          break;
        }
      }

      // Naturalness / neural quality bonus; prefer installed local voices for
      // zero-latency offline reliability over network-only voices when tied.
      if (RegExp(r'neural|natural|wavenet|enhanced|premium|studio|hq')
          .hasMatch(haystack)) {
        score += 14;
      }
      if (haystack.contains('-local') ||
          (voice['network_required'] ?? '').toLowerCase() == 'false' ||
          (voice['network_required'] ?? '') == '0') {
        score += 8;
      } else if (haystack.contains('-network')) {
        score += 4;
      }

      if (score > bestScore) {
        bestScore = score;
        bestVoice = <String, String>{'name': name, 'locale': locale};
      }
    }

    return bestVoice;
  }

  /// Cached voice chosen for a language code (`mr`, `hi`, `en`) after TTS init.
  Map<String, String>? activeVoiceFor(String languageCode) {
    final short = languageCode.trim().toLowerCase().split(RegExp(r'[-_]')).first;
    final key = (short == 'mr' || short == 'hi') ? short : 'en';
    return _selectedVoiceByLang[key];
  }

  Future<List<Map<String, String>>> _loadAvailableVoices() async {
    if (_cachedVoices != null && _cachedVoices!.isNotEmpty) {
      return _cachedVoices!;
    }
    if (kIsWeb && WebTtsBridge.isSupported) {
      final webVoices = await WebTtsBridge.getVoices();
      if (webVoices.isNotEmpty) {
        _cachedVoices = webVoices;
        return webVoices;
      }
      return const <Map<String, String>>[];
    }
    try {
      final raw = await _tts!.getVoices;
      if (raw is List) {
        final parsed = <Map<String, String>>[];
        for (final entry in raw) {
          if (entry is Map) {
            final map = <String, String>{};
            entry.forEach((k, v) {
              if (k != null && v != null) {
                map[k.toString()] = v.toString();
              }
            });
            if ((map['name'] ?? '').isNotEmpty &&
                (map['locale'] ?? '').isNotEmpty) {
              parsed.add(map);
            }
          }
        }
        if (parsed.isNotEmpty) {
          _cachedVoices = parsed;
          return parsed;
        }
      }
    } catch (_) {}
    return const <Map<String, String>>[];
  }

  Future<bool> _configureFemaleVoice(String languageCode) async {
    final short = languageCode.trim().toLowerCase().split(RegExp(r'[-_]')).first;
    final langKey = (short == 'mr' || short == 'hi') ? short : 'en';
    final isIndic = langKey == 'mr' || langKey == 'hi';

    var chosen = _selectedVoiceByLang[langKey];
    if (chosen == null) {
      final voices = await _loadAvailableVoices();
      chosen = selectBestFemaleVoice(voices, languageCode: langKey);
      if (chosen != null) {
        _selectedVoiceByLang[langKey] = chosen;
      }
    }

    if (chosen != null) {
      final chosenBase = _normLocale(chosen['locale'] ?? '').split('-').first;
      // Do not silently speak Marathi/Hindi text with an English voice pack.
      if (langKey == 'mr' && chosenBase != 'mr' && chosenBase != 'hi') {
        lastVoiceFallbackNotice =
            'Marathi local voice is unavailable on this device. Install the Marathi voice pack for spoken Marathi replies.';
        return false;
      }
      if (langKey == 'hi' && chosenBase != 'hi') {
        lastVoiceFallbackNotice =
            'Hindi local voice is unavailable on this device. Install the Hindi voice pack for spoken Hindi replies.';
        return false;
      }
      if (langKey == 'mr' && chosenBase == 'hi') {
        lastVoiceFallbackNotice =
            'Marathi local voice is unavailable on this device; using Hindi fallback voice.';
      }
      try {
        await _tts!.setLanguage(chosen['locale']!);
      } catch (_) {}
      try {
        await _tts!.setVoice(chosen);
        return true;
      } catch (_) {
        _selectedVoiceByLang.remove(langKey);
      }
    }

    final candidates = switch (langKey) {
      'mr' => const <String>['mr-IN', 'hi-IN'],
      'hi' => const <String>['hi-IN'],
      _ => const <String>['en-IN', 'en-US'],
    };
    for (final tag in candidates) {
      try {
        final avail = await _tts!.isLanguageAvailable(tag);
        if (avail == true || avail == 1) {
          if (langKey == 'mr' && !tag.toLowerCase().startsWith('mr')) {
            lastVoiceFallbackNotice =
                'Marathi local voice is unavailable on this device; using Hindi fallback voice.';
          }
          await _tts!.setLanguage(tag);
          return true;
        }
      } catch (_) {}
    }
    if (isIndic) {
      final name = _languageDisplayName(langKey);
      lastVoiceFallbackNotice =
          '$name local voice is unavailable on this device. Install the $name voice pack for spoken $name replies.';
      return false;
    }
    try {
      await _tts!.setLanguage(candidates.first);
    } catch (_) {}
    return false;
  }

  Future<bool> speakText(String text, {required String languageCode}) async {
    lastVoiceFallbackNotice = null;
    if (kIsWeb && WebTtsBridge.isSupported) {
      final shortLang =
          languageCode.trim().toLowerCase().split(RegExp(r'[-_]')).first;
      final langKey = (shortLang == 'mr' || shortLang == 'hi') ? shortLang : 'en';
      final isIndic = langKey == 'mr' || langKey == 'hi';
      var chosen = _selectedVoiceByLang[langKey];
      if (chosen == null) {
        final voices = await _loadAvailableVoices();
        chosen = selectBestFemaleVoice(voices, languageCode: langKey);
        if (chosen != null) _selectedVoiceByLang[langKey] = chosen;
      }
      if (chosen != null) {
        final chosenBase = _normLocale(chosen['locale'] ?? '').split('-').first;
        if (langKey == 'mr' && chosenBase != 'mr' && chosenBase != 'hi') {
          lastVoiceFallbackNotice =
              'Marathi local voice is unavailable on this browser. Install the Marathi voice pack for spoken Marathi replies.';
          return false;
        }
        if (langKey == 'hi' && chosenBase != 'hi') {
          lastVoiceFallbackNotice =
              'Hindi local voice is unavailable on this browser. Install the Hindi voice pack for spoken Hindi replies.';
          return false;
        }
        if (langKey == 'mr' && chosenBase == 'hi') {
          lastVoiceFallbackNotice =
              'Marathi local voice is unavailable on this browser; using Hindi fallback voice.';
        }
      } else if (isIndic) {
        final name = _languageDisplayName(langKey);
        lastVoiceFallbackNotice =
            '$name local voice is unavailable on this browser. Install the $name voice pack for spoken $name replies.';
        return false;
      }
      final fallbackLocale = switch (langKey) {
        'mr' => 'mr-IN',
        'hi' => 'hi-IN',
        _ => 'en-IN',
      };
      final res = await WebTtsBridge.speak(
        text: text,
        localeTag: chosen?['locale'] ?? fallbackLocale,
        voiceName: chosen?['name'],
        rate: 0.96,
        pitch: 1.05,
        volume: 1.0,
      );
      if (!res.ok && res.errorCode != null && !res.canceled) {
        if (res.errorCode == 'not-allowed') {
          lastVoiceFallbackNotice =
              'Browser blocked voice playback until you interact with the page.';
        } else {
          lastVoiceFallbackNotice =
              'Voice playback unavailable (${res.errorCode}). Showing text reply.';
        }
      }
      return res.ok;
    }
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

      final shortLang =
          languageCode.trim().toLowerCase().split(RegExp(r'[-_]')).first;
      final isIndic = shortLang == 'mr' || shortLang == 'hi';
      final voiceReady = await _configureFemaleVoice(languageCode);
      if (!voiceReady && isIndic) {
        if (identical(_ttsDoneCompleter, completer)) {
          _ttsDoneCompleter = null;
        }
        return false;
      }
      try {
        await _tts!.setVolume(1.0);
        // Slightly warm female pitch and natural conversational pacing.
        await _tts!.setPitch(1.05);
        await _tts!.setSpeechRate(kIsWeb ? 0.96 : 0.48);
      } catch (_) {}

      var speakRes = await _tts!.speak(text);
      if (speakRes == 0 && !kIsWeb && !isIndic) {
        try {
          _cachedVoices = null;
          _selectedVoiceByLang.remove('en');
          await _configureFemaleVoice('en');
          speakRes = await _tts!.speak(text);
        } catch (_) {}
      }
      if (speakRes == 0) {
        if (isIndic && lastVoiceFallbackNotice == null) {
          final name = _languageDisplayName(shortLang);
          lastVoiceFallbackNotice =
              '$name local voice could not play on this device. Check installed $name TTS voice packs.';
        }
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
    if (kIsWeb && WebTtsBridge.isSupported) {
      await WebTtsBridge.stop();
      return;
    }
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
