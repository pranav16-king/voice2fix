import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Provides a pre-initialized [SharedPreferences] instance when overridden in `main.dart`.
/// Falls back cleanly to null in isolated tests where `main.dart` is not mounted.
final sharedPreferencesProvider = Provider<SharedPreferences?>((ref) => null);

/// Runtime & build-time API endpoint resolver for Voice2Fix backend.
class ApiConfig {
  const ApiConfig._();

  static const String baseUrlOverridePrefKey = 'voice2fix_api_base_url_override';

  /// Optional compile-time override: `--dart-define=API_BASE_URL=https://...`
  static const String envBaseUrl = String.fromEnvironment('API_BASE_URL');

  /// Default base URL depending on runtime platform:
  /// - Web / Desktop / iOS simulator: http://127.0.0.1:8000
  /// - Android emulator: http://10.0.2.2:8000
  static String defaultBaseUrl() {
    if (!kDebugMode && !kIsWeb) {
      const hosted = 'https://voice2fix-backend-production-f6647ba9.up.railway.app';
      final url = Uri.tryParse(envBaseUrl.trim());
      if (url != null && url.scheme == 'https' && url.host.isNotEmpty &&
          url.userInfo.isEmpty && !url.hasQuery && !url.hasFragment) {
        return _normalizeUrl(url.toString());
      }
      return hosted;
    }
    if (envBaseUrl.trim().isNotEmpty) {
      return _normalizeUrl(envBaseUrl);
    }
    if (kIsWeb) {
      final host = Uri.base.host.trim();
      if (host.isNotEmpty) {
        final scheme = Uri.base.scheme == 'https' ? 'https' : 'http';
        return '$scheme://$host:8000';
      }
      return 'http://127.0.0.1:8000';
    }
    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  static String _normalizeUrl(String raw) {
    final trimmed = raw.trim();
    if (trimmed.endsWith('/')) {
      return trimmed.substring(0, trimmed.length - 1);
    }
    return trimmed;
  }

  /// Resolves relative media paths (e.g. `/uploads/photo.jpg`) against [baseUrl].
  static String resolveMediaUrl(String baseUrl, String pathOrUrl) {
    final value = pathOrUrl.trim();
    if (value.isEmpty) return value;
    if (value.startsWith('http://') || value.startsWith('https://')) {
      return value;
    }
    final normalizedBase = _normalizeUrl(baseUrl);
    final normalizedPath = value.startsWith('/') ? value : '/$value';
    return '$normalizedBase$normalizedPath';
  }

  /// Derives WebSocket base URL from HTTP [baseUrl].
  static String wsBaseUrl(String baseUrl) {
    final normalized = _normalizeUrl(baseUrl);
    if (normalized.startsWith('https://')) {
      return normalized.replaceFirst('https://', 'wss://');
    }
    if (normalized.startsWith('http://')) {
      return normalized.replaceFirst('http://', 'ws://');
    }
    return normalized;
  }
}

/// Manages the active backend base URL with persisted user override support.
class ApiBaseUrlNotifier extends Notifier<String> {
  @override
  String build() {
    if (!kDebugMode) return ApiConfig.defaultBaseUrl();
    final prefs = ref.watch(sharedPreferencesProvider);
    final saved = prefs?.getString(ApiConfig.baseUrlOverridePrefKey);
    if (saved != null && saved.trim().isNotEmpty) {
      return ApiConfig._normalizeUrl(saved);
    }
    _restoreAsync();
    return ApiConfig.defaultBaseUrl();
  }

  Future<void> _restoreAsync() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (!ref.mounted) return;
      final saved = prefs.getString(ApiConfig.baseUrlOverridePrefKey);
      if (saved != null && saved.trim().isNotEmpty) {
        state = ApiConfig._normalizeUrl(saved);
      }
    } catch (_) {
      // Safe fallback to platform default in restricted environments.
    }
  }

  Future<void> setOverride(String? url) async {
    if (!kDebugMode) return;
    final trimmed = url?.trim() ?? '';
    try {
      final prefs =
          ref.read(sharedPreferencesProvider) ?? await SharedPreferences.getInstance();
      if (trimmed.isEmpty) {
        await prefs.remove(ApiConfig.baseUrlOverridePrefKey);
        state = ApiConfig.defaultBaseUrl();
      } else {
        final normalized = ApiConfig._normalizeUrl(trimmed);
        await prefs.setString(ApiConfig.baseUrlOverridePrefKey, normalized);
        state = normalized;
      }
    } catch (_) {
      state = trimmed.isEmpty
          ? ApiConfig.defaultBaseUrl()
          : ApiConfig._normalizeUrl(trimmed);
    }
  }
}

final apiBaseUrlProvider =
    NotifierProvider<ApiBaseUrlNotifier, String>(ApiBaseUrlNotifier.new);
