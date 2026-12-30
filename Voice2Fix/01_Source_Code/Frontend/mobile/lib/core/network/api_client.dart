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
      message: 'File bytes are required for upload on this platform.',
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

  static ApiException parseDioException(DioException error) {
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.transformTimeout:
        return const ApiException(
          message: 'Request timed out. Please try again.',
          isTimeout: true,
        );
      case DioExceptionType.connectionError:
      case DioExceptionType.unknown:
        if (error.response == null) {
          return const ApiException(
            message:
                'Unable to reach the server. Check your connection and try again.',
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
      if (detail is String && detail.trim().isNotEmpty) {
        message = detail.trim();
      } else if (detail is List && detail.isNotEmpty) {
        final messages = <String>[];
        for (final item in detail) {
          if (item is Map<String, dynamic>) {
            final msg = item['msg']?.toString() ?? '';
            final loc = item['loc'];
            String? field;
            if (loc is List && loc.isNotEmpty) {
              field = loc.last.toString();
            }
            if (field != null && msg.isNotEmpty) {
              fieldErrors[field] = msg;
            }
            if (msg.isNotEmpty) {
              messages.add(msg);
            }
          }
        }
        if (messages.isNotEmpty) {
          message = messages.first;
        }
      }

      message ??= data['message']?.toString();
      message ??= data['error']?.toString();
    } else if (data is String && data.trim().isNotEmpty && data.length < 240) {
      message = data.trim();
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
      return 'Unable to complete request. Please try again.';
    }
    if (status == 400) return 'Please check the submitted information.';
    if (status == 401) return 'Session expired or invalid credentials.';
    if (status == 403) return 'You do not have permission for this action.';
    if (status == 404) return 'Requested resource was not found.';
    if (status == 409) return 'An account with these details already exists.';
    if (status == 422) return 'Please check the highlighted fields.';
    if (status == 429) return 'Too many requests. Please wait a moment.';
    if (status >= 500) return 'Server error. Please try again shortly.';
    return 'Request failed ($status).';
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
