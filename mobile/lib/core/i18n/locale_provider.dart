import 'dart:collection';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../config/api_config.dart';
import '../network/api_client.dart';
import 'app_strings.dart';

/// Persisted UI language provider (`mr`, `en`, `hi`).
class LocaleNotifier extends Notifier<AppLanguage> {
  static const String prefKey = 'voice2fix_locale';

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

  Future<void> _restoreAsync() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (!ref.mounted) return;
      final saved = prefs.getString(prefKey);
      if (saved != null && saved.isNotEmpty) {
        state = AppLanguage.fromCode(saved);
      }
    } catch (_) {
      // Safe fallback to default language.
    }
  }

  Future<void> setLanguage(AppLanguage language) async {
    if (state == language) return;
    state = language;
    try {
      final prefs =
          ref.read(sharedPreferencesProvider) ?? await SharedPreferences.getInstance();
      await prefs.setString(prefKey, language.code);
    } catch (_) {
      // Non-fatal persistence error.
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

/// Reactive curated [AppStrings] bundle for the active [AppLanguage].
final stringsProvider = Provider<AppStrings>((ref) {
  final language = ref.watch(localeProvider);
  return AppStrings.of(language);
});

/// Dynamic text translation service backed by `POST /api/translate`
/// (Python GoogleTranslator) with an in-memory LRU cache and request dedupe.
class TranslationService {
  TranslationService({
    required ApiClient apiClient,
    this.maxCacheEntries = 500,
  }) : _apiClient = apiClient;

  final ApiClient _apiClient;
  final int maxCacheEntries;

  // Insertion-ordered LinkedHashMap functioning as an LRU cache.
  final LinkedHashMap<String, String> _cache = LinkedHashMap<String, String>();
  final Map<String, Future<String>> _inFlight = <String, Future<String>>{};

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

  /// Translates [text] into [targetLang] (`mr`, `en`, `hi`) via `/api/translate`.
  /// Falls back gracefully to original [text] when offline or on error.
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
        '/api/translate',
        data: <String, dynamic>{
          'text': trimmedText,
          'target': targetLang,
          'source': sourceLang,
        },
        options: Options(
          sendTimeout: const Duration(seconds: 6),
          receiveTimeout: const Duration(seconds: 8),
        ),
      );
      final data = response.data;
      String? translated;
      if (data is Map<String, dynamic>) {
        translated = (data['translated_text'] ??
                data['translation'] ??
                data['translated'] ??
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

  /// Translates a list of strings in a single batch call to `POST /api/translate`.
  Future<List<String>> translateBatch(
    List<String> texts, {
    required String targetLang,
    String sourceLang = 'auto',
  }) async {
    if (texts.isEmpty) return const <String>[];
    final normalizedTarget = targetLang.trim().toLowerCase();
    final results = List<String>.from(texts);
    final missingIndices = <int>[];
    final missingTexts = <String>[];

    for (var i = 0; i < texts.length; i++) {
      final trimmed = texts[i].trim();
      if (trimmed.isEmpty) continue;
      final cached = _readFromLru(_cacheKey(trimmed, normalizedTarget));
      if (cached != null) {
        results[i] = cached;
      } else {
        missingIndices.add(i);
        missingTexts.add(trimmed);
      }
    }

    if (missingTexts.isEmpty) return results;

    try {
      final response = await _apiClient.post<dynamic>(
        '/api/translate',
        data: <String, dynamic>{
          'texts': missingTexts,
          'target': normalizedTarget,
          'source': sourceLang,
        },
        options: Options(
          sendTimeout: const Duration(seconds: 6),
          receiveTimeout: const Duration(seconds: 8),
        ),
      );
      final data = response.data;
      if (data is Map<String, dynamic> && data['translations'] is List) {
        final list = data['translations'] as List<dynamic>;
        for (var j = 0; j < missingIndices.length && j < list.length; j++) {
          final translated = list[j]?.toString().trim() ?? '';
          if (translated.isNotEmpty) {
            final idx = missingIndices[j];
            results[idx] = translated;
            _writeToLru(_cacheKey(missingTexts[j], normalizedTarget), translated);
          }
        }
      }
    } catch (_) {
      // Fall back quietly to source texts when offline.
    }
    return results;
  }

  void clearCache() {
    _cache.clear();
  }
}

final translationServiceProvider = Provider<TranslationService>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return TranslationService(apiClient: apiClient);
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
