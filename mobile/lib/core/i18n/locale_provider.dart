import 'dart:collection';
import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../config/api_config.dart';
import '../network/api_client.dart';
import 'app_strings.dart';

const int _maxTranslateChars = 4800;
const int _maxClientBatchChars = 3600;
const int _maxClientBatchItems = 120;

/// Persisted UI language provider (`mr`, `en`, `hi`), synced with `/get-language` and `/set-language`.
class LocaleNotifier extends Notifier<AppLanguage> {
  static const String prefKey = 'voice2fix_locale';
  static Future<String?>? _inFlightLangFetch;
  static int _langWriteEpoch = 0;

  @override
  AppLanguage build() {
    final prefs = ref.watch(sharedPreferencesProvider);
    final saved = prefs?.getString(prefKey);
    if (saved != null && saved.isNotEmpty) {
      return AppLanguage.fromCode(saved);
    }
    _restoreAsync();
    return AppLanguage.en;
  }

  static Future<String?> _fetchServerLanguage(ApiClient api) {
    final existing = _inFlightLangFetch;
    if (existing != null) return existing;
    late final Future<String?> current;
    current = api
        .get<dynamic>(
          '/get-language',
          options: Options(
            sendTimeout: const Duration(seconds: 4),
            receiveTimeout: const Duration(seconds: 4),
          ),
        )
        .then((resp) {
          final data = resp.data;
          if (data is Map<String, dynamic> && data['lang'] != null) {
            return data['lang']?.toString();
          }
          return null;
        })
        .catchError((_) => null)
        .whenComplete(() {
          if (identical(_inFlightLangFetch, current)) {
            _inFlightLangFetch = null;
          }
        });
    _inFlightLangFetch = current;
    return current;
  }

  Future<void> _restoreAsync() async {
    final startEpoch = _langWriteEpoch;
    try {
      final prefs = await SharedPreferences.getInstance();
      if (!ref.mounted) return;
      final saved = prefs.getString(prefKey);
      if (saved != null && saved.isNotEmpty) {
        state = AppLanguage.fromCode(saved);
        return;
      }
      final api = ref.read(apiClientProvider);
      final rawLang = await _fetchServerLanguage(api);
      if (!ref.mounted || _langWriteEpoch != startEpoch) return;
      final latestSaved = prefs.getString(prefKey);
      if (latestSaved != null && latestSaved.isNotEmpty) return;
      if (rawLang != null && rawLang.isNotEmpty) {
        final serverLang = AppLanguage.fromCode(rawLang);
        if (serverLang != state) {
          state = serverLang;
          await prefs.setString(prefKey, serverLang.code);
        }
      }
    } catch (_) {
      // Safe fallback to default language when offline or in isolated tests.
    }
  }

  Future<void> setLanguage(AppLanguage language) async {
    _langWriteEpoch += 1;
    if (state != language) {
      state = language;
    }
    try {
      final prefs =
          ref.read(sharedPreferencesProvider) ?? await SharedPreferences.getInstance();
      await prefs.setString(prefKey, language.code);
    } catch (_) {
      // Non-fatal persistence error.
    }
    try {
      final api = ref.read(apiClientProvider);
      await api.post<dynamic>(
        '/set-language',
        data: <String, dynamic>{'lang': language.code},
        options: Options(
          sendTimeout: const Duration(seconds: 4),
          receiveTimeout: const Duration(seconds: 4),
        ),
      );
    } catch (_) {
      // Non-fatal if offline or mock omits /set-language.
    }
  }

  Locale get flutterLocale {
    switch (state) {
      case AppLanguage.mr:
        return const Locale('mr', 'IN');
      case AppLanguage.hi:
        return const Locale('hi', 'IN');
      case AppLanguage.en:
        return const Locale('en', 'US');
    }
  }
}

final localeProvider =
    NotifierProvider<LocaleNotifier, AppLanguage>(LocaleNotifier.new);

/// Dynamic text translation service backed by `POST /translate` (`MAX_CHARS = 4800`
/// chunking + Python GoogleTranslator) with an in-memory LRU cache and request dedupe.
class TranslationService {
  TranslationService({
    required ApiClient apiClient,
    this.maxCacheEntries = 2000,
  }) : _apiClient = apiClient;

  final ApiClient _apiClient;
  final int maxCacheEntries;

  final LinkedHashMap<String, String> _cache = LinkedHashMap<String, String>();
  final Map<String, Future<String>> _inFlight = <String, Future<String>>{};
  final Map<String, Future<Map<String, String>>> _inFlightBatch =
      <String, Future<Map<String, String>>>{};

  String _cacheKey(String text, String targetLang) => '$targetLang::$text';

  String? _readFromLru(String key) {
    final value = _cache.remove(key);
    if (value != null) {
      _cache[key] = value;
    }
    return value;
  }

  void _writeToLru(String key, String value) {
    _cache.remove(key);
    if (_cache.length >= maxCacheEntries && _cache.isNotEmpty) {
      _cache.remove(_cache.keys.first);
    }
    _cache[key] = value;
  }

  List<List<String>> _splitChunks(List<String> texts) {
    final chunks = <List<String>>[];
    var current = <String>[];
    var length = 0;
    for (final raw in texts) {
      final t = raw.trim();
      if (t.isEmpty) continue;
      final bounded = t.length > _maxTranslateChars
          ? t.substring(0, _maxTranslateChars)
          : t;
      if (current.isNotEmpty &&
          (length + bounded.length > _maxClientBatchChars ||
              current.length >= _maxClientBatchItems)) {
        chunks.add(current);
        current = <String>[bounded];
        length = bounded.length;
      } else {
        current.add(bounded);
        length += bounded.length;
      }
    }
    if (current.isNotEmpty) chunks.add(current);
    return chunks;
  }

  /// Translates [text] into [targetLang] (`mr`, `en`, `hi`) via `/translate`.
  Future<String> translate(
    String text, {
    required String targetLang,
    String sourceLang = 'auto',
  }) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return text;

    final normalizedTarget = targetLang.trim().toLowerCase();
    final key = _cacheKey(trimmed, normalizedTarget);

    final cached = _readFromLru(key);
    if (cached != null) return cached;

    final pending = _inFlight[key];
    if (pending != null) return pending;

    final future = _performTranslate(
      originalText: text,
      trimmedText: trimmed,
      targetLang: normalizedTarget,
      sourceLang: sourceLang,
      cacheKey: key,
    );
    _inFlight[key] = future;
    try {
      return await future;
    } finally {
      _inFlight.remove(key);
    }
  }

  Future<String> _performTranslate({
    required String originalText,
    required String trimmedText,
    required String targetLang,
    required String sourceLang,
    required String cacheKey,
  }) async {
    try {
      final response = await _apiClient.post<dynamic>(
        '/translate',
        data: <String, dynamic>{
          'texts': <String>[trimmedText],
          'lang': targetLang,
          'source': sourceLang,
        },
        options: Options(
          sendTimeout: const Duration(seconds: 8),
          receiveTimeout: const Duration(seconds: 25),
        ),
      );
      final data = response.data;
      String? translated;
      if (data is Map<String, dynamic>) {
        final list = data['translated'] ?? data['translations'];
        if (list is List && list.isNotEmpty) {
          translated = list.first?.toString();
        }
        translated ??= (data['translated_text'] ??
                data['translation'] ??
                data['text'] ??
                data['result'])
            ?.toString();
      } else if (data is String && data.trim().isNotEmpty) {
        translated = data.trim();
      }
      if (translated != null && translated.trim().isNotEmpty) {
        _writeToLru(cacheKey, translated);
        return translated;
      }
    } catch (_) {
      // Fall back quietly to source text if offline or service unavailable.
    }
    return originalText;
  }

  /// Translates [texts] in MAX_CHARS-bounded batches via `POST /translate`.
  Future<List<String>> translateBatch(
    List<String> texts, {
    required String targetLang,
    String sourceLang = 'auto',
    void Function(Map<String, String> delta)? onChunkTranslated,
  }) async {
    if (texts.isEmpty) return const <String>[];
    final normalizedTarget = targetLang.trim().toLowerCase();
    final results = List<String>.from(texts);
    final uncachedByText = <String, List<int>>{};

    for (var i = 0; i < texts.length; i++) {
      final trimmed = texts[i].trim();
      if (trimmed.isEmpty) continue;
      final cached = _readFromLru(_cacheKey(trimmed, normalizedTarget));
      if (cached != null) {
        results[i] = cached;
      } else {
        uncachedByText.putIfAbsent(trimmed, () => <int>[]).add(i);
      }
    }

    if (uncachedByText.isEmpty) return results;

    for (final chunk in _splitChunks(uncachedByText.keys.toList())) {
      final chunkDelta = await _fetchOrJoinChunk(
        chunk,
        targetLang: normalizedTarget,
        sourceLang: sourceLang,
      );
      if (chunkDelta.isNotEmpty) {
        for (final entry in chunkDelta.entries) {
          for (final idx in uncachedByText[entry.key] ?? const <int>[]) {
            results[idx] = entry.value;
          }
        }
        if (onChunkTranslated != null) {
          onChunkTranslated(chunkDelta);
        }
      }
    }
    return results;
  }

  Future<Map<String, String>> _fetchOrJoinChunk(
    List<String> chunk, {
    required String targetLang,
    required String sourceLang,
  }) {
    final batchKey = '$targetLang|$sourceLang|${chunk.join('\u0000')}';
    final pending = _inFlightBatch[batchKey];
    if (pending != null) return pending;

    late final Future<Map<String, String>> current;
    current = _performBatchChunk(
      chunk,
      targetLang: targetLang,
      sourceLang: sourceLang,
    ).whenComplete(() {
      if (identical(_inFlightBatch[batchKey], current)) {
        _inFlightBatch.remove(batchKey);
      }
    });
    _inFlightBatch[batchKey] = current;
    return current;
  }

  Future<Map<String, String>> _performBatchChunk(
    List<String> chunk, {
    required String targetLang,
    required String sourceLang,
  }) async {
    try {
      final response = await _apiClient.post<dynamic>(
        '/translate',
        data: <String, dynamic>{
          'texts': chunk,
          'lang': targetLang,
          'source': sourceLang,
        },
        options: Options(
          sendTimeout: const Duration(seconds: 10),
          receiveTimeout: const Duration(seconds: 45),
        ),
      );
      final data = response.data;
      if (data is Map<String, dynamic>) {
        final rawList = data['translated'] ?? data['translations'];
        if (rawList is List) {
          final chunkDelta = <String, String>{};
          for (var j = 0; j < chunk.length && j < rawList.length; j++) {
            final translated = rawList[j]?.toString().trim() ?? '';
            if (translated.isNotEmpty) {
              final src = chunk[j];
              _writeToLru(_cacheKey(src, targetLang), translated);
              chunkDelta[src] = translated;
            }
          }
          return chunkDelta;
        }
      }
    } catch (_) {
      // Fall back quietly to source texts when offline.
    }
    return const <String, String>{};
  }

  void clearCache() {
    _cache.clear();
  }
}

final translationServiceProvider = Provider<TranslationService>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return TranslationService(apiClient: apiClient);
});

/// Dynamic translation bundle for the active [AppLanguage], populated by `/translate`.
class TranslationBundleNotifier extends Notifier<Map<String, String>> {
  static String _bundlePrefKey(String lang) => 'voice2fix_tr_bundle_$lang';
  final Map<String, Future<void>> _inFlightSyncByLang =
      <String, Future<void>>{};

  @override
  Map<String, String> build() {
    final language = ref.watch(localeProvider);
    if (language == AppLanguage.en) {
      return const <String, String>{};
    }

    final initial = <String, String>{};
    final prefs = ref.watch(sharedPreferencesProvider);
    final rawJson = prefs?.getString(_bundlePrefKey(language.code));
    if (rawJson != null && rawJson.isNotEmpty) {
      try {
        final decoded = jsonDecode(rawJson);
        if (decoded is Map) {
          for (final entry in decoded.entries) {
            final v = entry.value?.toString().trim() ?? '';
            if (v.isNotEmpty) {
              initial[entry.key.toString()] = v;
            }
          }
        }
      } catch (_) {
        // Ignore corrupt local translation cache
      }
    }

    Future<void>.microtask(() => _syncMissingStrings(language, initial));
    return Map<String, String>.unmodifiable(initial);
  }

  Future<void> _syncMissingStrings(
    AppLanguage target,
    Map<String, String> seedMap,
  ) {
    if (target == AppLanguage.en) return Future<void>.value();
    final existing = _inFlightSyncByLang[target.code];
    if (existing != null) return existing;

    final missing = AppStrings.translatableCatalog
        .where((s) => (seedMap[s.trim()] ?? '').isEmpty)
        .toList(growable: false);
    if (missing.isEmpty) return Future<void>.value();

    late final Future<void> current;
    current = _performSyncMissingStrings(target, missing).whenComplete(() {
      if (identical(_inFlightSyncByLang[target.code], current)) {
        _inFlightSyncByLang.remove(target.code);
      }
    });
    _inFlightSyncByLang[target.code] = current;
    return current;
  }

  Future<void> _performSyncMissingStrings(
    AppLanguage target,
    List<String> missing,
  ) async {
    final service = ref.read(translationServiceProvider);
    var changed = false;
    final merged = Map<String, String>.from(state);

    await service.translateBatch(
      missing,
      targetLang: target.code,
      sourceLang: 'en',
      onChunkTranslated: (delta) {
        if (!ref.mounted || ref.read(localeProvider) != target) return;
        var chunkChanged = false;
        for (final entry in delta.entries) {
          final src = entry.key.trim();
          final val = entry.value.trim();
          if (val.isNotEmpty && val != src && merged[src] != val) {
            merged[src] = val;
            chunkChanged = true;
            changed = true;
          }
        }
        if (chunkChanged) {
          state = Map<String, String>.unmodifiable(Map<String, String>.from(merged));
        }
      },
    );
    if (!ref.mounted || ref.read(localeProvider) != target || !changed) return;

    try {
      final prefs =
          ref.read(sharedPreferencesProvider) ?? await SharedPreferences.getInstance();
      await prefs.setString(_bundlePrefKey(target.code), jsonEncode(merged));
    } catch (_) {
      // Non-fatal persistence error
    }
  }
}

final translationBundleProvider =
    NotifierProvider<TranslationBundleNotifier, Map<String, String>>(
  TranslationBundleNotifier.new,
);

/// Reactive dynamically-translated [AppStrings] bundle for the active [AppLanguage].
final stringsProvider = Provider<AppStrings>((ref) {
  final language = ref.watch(localeProvider);
  final bundle = ref.watch(translationBundleProvider);
  return AppStrings.of(language, bundle);
});

/// Imperative helper signature: `ref.read(translateTextProvider)(text, targetLang)`
typedef TranslateTextFn = Future<String> Function(
  String text, [
  String? targetLang,
]);

final translateTextProvider = Provider<TranslateTextFn>((ref) {
  final service = ref.watch(translationServiceProvider);
  return (String text, [String? targetLang]) {
    final resolvedTarget = targetLang ?? ref.read(localeProvider).code;
    return service.translate(text, targetLang: resolvedTarget);
  };
});

/// Declarative FutureProvider.family for dynamic backend text translation.
typedef TranslationQuery = ({String text, String targetLang});

final translatedTextProvider =
    FutureProvider.family<String, TranslationQuery>((ref, query) {
  final service = ref.watch(translationServiceProvider);
  return service.translate(query.text, targetLang: query.targetLang);
});
