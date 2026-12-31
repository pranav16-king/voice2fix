import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/api_config.dart';
import '../i18n/app_strings.dart';
import '../storage/session_storage.dart';

/// Structured API exception parsed from FastAPI / HTTP error payloads.
class ApiException implements Exception {
  const ApiException({
    required this.message,
    this.statusCode,
    this.code,
    this.fieldErrors = const <String, String>{},
    this.isNetworkError = false,
    this.isTimeout = false,
    this.isCancelled = false,
  });

  final String message;
  final int? statusCode;
  final String? code;
  final Map<String, String> fieldErrors;
  final bool isNetworkError;
  final bool isTimeout;
  final bool isCancelled;

  bool get isUnauthorized => statusCode == 401;

  @override
  String toString() => message;
}

/// Platform-safe multipart file payload (supports bytes on Web & path on IO).
class MultipartFileEntry {
  const MultipartFileEntry({
    required this.fieldName,
    required this.filename,
    this.filePath,
    this.bytes,
    this.contentType,
  }) : assert(filePath != null || bytes != null);

  final String fieldName;
  final String filename;
  final String? filePath;
  final Uint8List? bytes;
  final DioMediaType? contentType;

  Future<MultipartFile> toDioFile() async {
    if (bytes != null) {
      return MultipartFile.fromBytes(
        bytes!,
        filename: filename,
        contentType: contentType,
      );
    }
    if (!kIsWeb && filePath != null) {
      return MultipartFile.fromFile(
        filePath!,
        filename: filename,
        contentType: contentType,
      );
    }
    throw const ApiException(
      message: 'This photo could not be read. Please select it again and retry.',
    );
  }
}

/// Dio HTTP client with JWT auth interceptor, multipart upload helper,
/// and structured FastAPI error parsing.
class ApiClient {
  ApiClient({
    required String baseUrl,
    required SessionStorage storage,
    String Function()? languageCodeProvider,
    VoidCallback? onUnauthorized,
  })  : _storage = storage,
        _languageCodeProvider = languageCodeProvider,
        _onUnauthorized = onUnauthorized,
        _dio = Dio(
          BaseOptions(
            baseUrl: baseUrl,
            connectTimeout: const Duration(seconds: 12),
            receiveTimeout: const Duration(seconds: 30),
            sendTimeout: const Duration(seconds: 30),
            headers: const <String, dynamic>{
              'Accept': 'application/json',
            },
          ),
        ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final skipAuth = options.extra['skipAuth'] == true;
          if (!skipAuth) {
            final token = _storage.cachedToken ?? await _storage.readToken();
            if (token != null && token.isNotEmpty) {
              options.headers['Authorization'] = 'Bearer $token';
            }
          }
          final langCode = _languageCodeProvider?.call();
          if (langCode != null && langCode.isNotEmpty) {
            options.headers['Accept-Language'] = langCode;
          }
          handler.next(options);
        },
        onError: (error, handler) {
          final status = error.response?.statusCode;
          final skipAuth = error.requestOptions.extra['skipAuth'] == true;
          if (status == 401 && !skipAuth) {
            _onUnauthorized?.call();
          }
          handler.next(error);
        },
      ),
    );
  }

  final Dio _dio;
  final SessionStorage _storage;
  final String Function()? _languageCodeProvider;
  final VoidCallback? _onUnauthorized;

  Dio get raw => _dio;

  String get baseUrl => _dio.options.baseUrl;

  void updateBaseUrl(String baseUrl) {
    if (_dio.options.baseUrl != baseUrl) {
      _dio.options.baseUrl = baseUrl;
    }
  }

  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    try {
      return await _dio.get<T>(
        path,
        queryParameters: queryParameters,
        options: options,
        cancelToken: cancelToken,
      );
    } on DioException catch (error) {
      throw parseDioException(error);
    }
  }

  Future<Response<T>> post<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    try {
      return await _dio.post<T>(
        path,
        data: data,
        queryParameters: queryParameters,
        options: options,
        cancelToken: cancelToken,
      );
    } on DioException catch (error) {
      throw parseDioException(error);
    }
  }

  Future<Response<T>> put<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    try {
      return await _dio.put<T>(
        path,
        data: data,
        queryParameters: queryParameters,
        options: options,
        cancelToken: cancelToken,
      );
    } on DioException catch (error) {
      throw parseDioException(error);
    }
  }

  Future<Response<T>> patch<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    try {
      return await _dio.patch<T>(
        path,
        data: data,
        queryParameters: queryParameters,
        options: options,
        cancelToken: cancelToken,
      );
    } on DioException catch (error) {
      throw parseDioException(error);
    }
  }

  Future<Response<T>> delete<T>(
    String path, {
    Object? data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    try {
      return await _dio.delete<T>(
        path,
        data: data,
        queryParameters: queryParameters,
        options: options,
        cancelToken: cancelToken,
      );
    } on DioException catch (error) {
      throw parseDioException(error);
    }
  }

  /// Multipart form upload helper supporting both file paths (mobile/desktop)
  /// and byte buffers (web & compressed image memory payloads).
  Future<Response<T>> uploadMultipart<T>(
    String path, {
    Map<String, dynamic> fields = const <String, dynamic>{},
    List<MultipartFileEntry> files = const <MultipartFileEntry>[],
    ProgressCallback? onSendProgress,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    try {
      final formMap = <String, dynamic>{...fields};
      for (final entry in files) {
        final multipartFile = await entry.toDioFile();
        final existing = formMap[entry.fieldName];
        if (existing is List) {
          existing.add(multipartFile);
        } else if (existing != null) {
          formMap[entry.fieldName] = <dynamic>[existing, multipartFile];
        } else {
          formMap[entry.fieldName] = multipartFile;
        }
      }

      final formData = FormData.fromMap(formMap);
      return await _dio.post<T>(
        path,
        data: formData,
        options: options,
        onSendProgress: onSendProgress,
        cancelToken: cancelToken,
      );
    } on DioException catch (error) {
      throw parseDioException(error);
    }
  }

  static final RegExp _technicalErrorPattern = RegExp(
    r'api\s+(?:is\s+)?(?:not\s+)?unreachable|api\s+error|backend|server\s+(?:is\s+)?unreachable|server\s+error|internal\s+server|dioexception|axioserror|network\s+error|failed\s+to\s+fetch|econnrefused|econnreset|etimedout|enotfound|err_network|socketexception|handshakeexception|formatexception|mongodb|pymongo|mongomock|redis|qdrant|groq|gemini|openrouter|\bllm\b|\bbrevo\b|sqlalchemy|psycopg|celery|uvicorn|fastapi|starlette|pydantic|stack\s*trace|traceback|\bexception\b|\bjson\b|http\s*5\d\d|status\s+code\s+\d+|\bendpoint\b|railway\.app|\brailway\b|localhost|127\.0\.0\.1|10\.0\.2\.2|https?://|wss?://|<!doctype|<html',
    caseSensitive: false,
  );

  static String? _sanitizeServerMessage(String? raw) {
    if (raw == null) return null;
    var cleaned = raw.trim();
    if (cleaned.isEmpty) return null;
    if (cleaned.startsWith('Value error, ')) {
      cleaned = cleaned.substring('Value error, '.length).trim();
    }
    if (cleaned.isEmpty) return null;
    if (cleaned.contains('Traceback (') || cleaned.contains('\n#0 ')) {
      return null;
    }
    if (_technicalErrorPattern.hasMatch(cleaned)) return null;
    return cleaned;
  }

  static ApiException parseDioException(DioException error) {
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.transformTimeout:
        return const ApiException(
          message:
              'This is taking longer than expected. Please try again in a moment.',
          isTimeout: true,
        );
      case DioExceptionType.connectionError:
      case DioExceptionType.unknown:
        if (error.response == null) {
          return const ApiException(
            message:
                'Unable to connect right now. Please check your internet connection and try again.',
            isNetworkError: true,
          );
        }
      case DioExceptionType.badCertificate:
        return const ApiException(
          message: 'Secure connection could not be verified.',
          isNetworkError: true,
        );
      case DioExceptionType.cancel:
        return const ApiException(
          message: 'Request cancelled.',
          isCancelled: true,
        );
      case DioExceptionType.badResponse:
        break;
    }

    final status = error.response?.statusCode;
    final data = error.response?.data;
    final fieldErrors = <String, String>{};
    String? code;
    String? message;

    if (data is Map<String, dynamic>) {
      code = data['code']?.toString();
      final detail = data['detail'];
      if (detail is String) {
        message = _sanitizeServerMessage(detail);
      } else if (detail is List && detail.isNotEmpty) {
        final messages = <String>[];
        for (final item in detail) {
          if (item is Map<String, dynamic>) {
            final msg = _sanitizeServerMessage(item['msg']?.toString());
            final loc = item['loc'];
            String? field;
            if (loc is List && loc.isNotEmpty) {
              field = loc.last.toString();
            }
            if (field != null && msg != null) {
              fieldErrors[field] = msg;
            }
            if (msg != null) {
              messages.add(msg);
            }
          }
        }
        if (messages.isNotEmpty) {
          message = messages.first;
        }
      }

      message ??= _sanitizeServerMessage(data['message']?.toString());
      message ??= _sanitizeServerMessage(data['error']?.toString());
    } else if (data is String && data.length < 240) {
      message = _sanitizeServerMessage(data);
    }

    message ??= _fallbackMessageForStatus(status);
    return ApiException(
      message: message,
      statusCode: status,
      code: code,
      fieldErrors: fieldErrors,
    );
  }

  static String _fallbackMessageForStatus(int? status) {
    if (status == null) {
      return 'Something went wrong. Please try again in a moment.';
    }
    if (status == 400) {
      return 'Please check the details you entered and try again.';
    }
    if (status == 401) {
      return 'Your session has expired or your sign-in details are incorrect.';
    }
    if (status == 403) return 'You do not have permission to do this.';
    if (status == 404) return 'We could not find what you were looking for.';
    if (status == 409) return 'An account with these details already exists.';
    if (status == 413) {
      return 'This file is too large. Please choose a smaller file and try again.';
    }
    if (status == 422) {
      return 'Please check the highlighted fields and try again.';
    }
    if (status == 429) {
      return 'Too many attempts right now. Please wait a moment and try again.';
    }
    if (status >= 500) {
      return 'Something went wrong on our side. Please try again in a moment.';
    }
    return 'Something went wrong. Please try again in a moment.';
  }
}

/// Callback hook triggered when an authenticated request receives HTTP 401.
final unauthorizedSessionSignalProvider = Provider<ValueNotifier<int>>((ref) {
  final notifier = ValueNotifier<int>(0);
  ref.onDispose(notifier.dispose);
  return notifier;
});

/// Singleton Riverpod provider for [ApiClient]. Keeps baseUrl synced automatically.
final apiClientProvider = Provider<ApiClient>((ref) {
  final baseUrl = ref.watch(apiBaseUrlProvider);
  final storage = ref.watch(sessionStorageProvider);
  final prefs = ref.watch(sharedPreferencesProvider);
  final signal = ref.watch(unauthorizedSessionSignalProvider);

  return ApiClient(
    baseUrl: baseUrl,
    storage: storage,
    languageCodeProvider: () =>
        prefs?.getString('voice2fix_locale') ?? AppLanguage.en.code,
    onUnauthorized: () {
      signal.value = signal.value + 1;
    },
  );
});
