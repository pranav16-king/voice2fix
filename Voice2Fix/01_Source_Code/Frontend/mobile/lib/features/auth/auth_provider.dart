import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/i18n/locale_provider.dart';
import '../../core/network/api_client.dart';
import '../../core/storage/session_storage.dart';

enum AuthStatus { unknown, authenticated, unauthenticated }

@immutable
class AuthState {
  const AuthState({
    this.status = AuthStatus.unknown,
    this.user,
    this.token,
    this.isLoading = false,
    this.errorMessage,
    this.fieldErrors = const <String, String>{},
  });

  final AuthStatus status;
  final UserProfile? user;
  final String? token;
  final bool isLoading;
  final String? errorMessage;
  final Map<String, String> fieldErrors;

  bool get isAuthenticated => status == AuthStatus.authenticated && user != null;

  AuthState copyWith({
    AuthStatus? status,
    UserProfile? user,
    bool clearUser = false,
    String? token,
    bool clearToken = false,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
    Map<String, String>? fieldErrors,
  }) {
    return AuthState(
      status: status ?? this.status,
      user: clearUser ? null : (user ?? this.user),
      token: clearToken ? null : (token ?? this.token),
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      fieldErrors: fieldErrors ?? this.fieldErrors,
    );
  }
}

@immutable
class ForgotPasswordResult {
  const ForgotPasswordResult({
    required this.success,
    required this.message,
  });

  final bool success;
  final String message;
}

class AuthNotifier extends Notifier<AuthState> {
  static const String staffPortalMessage =
      'Staff and officer accounts must sign in using the Voice2Fix web portal. This mobile app is for citizens only.';

  static const String _genericResetSentMessage =
      'If an account exists for that email address, a verification code has been sent.';
  @override
  AuthState build() {
    final signal = ref.watch(unauthorizedSessionSignalProvider);
    void onUnauthorized() {
      if (state.status == AuthStatus.authenticated) {
        _handleForcedSignOut();
      }
    }

    signal.addListener(onUnauthorized);
    ref.onDispose(() => signal.removeListener(onUnauthorized));
    return const AuthState();
  }

  SessionStorage get _storage => ref.read(sessionStorageProvider);
  ApiClient get _api => ref.read(apiClientProvider);

  Future<void> _handleForcedSignOut() async {
    await _storage.clearSession();
    if (!ref.mounted) return;
    state = const AuthState(status: AuthStatus.unauthenticated);
  }

  void clearError() {
    if (state.errorMessage != null || state.fieldErrors.isNotEmpty) {
      state = state.copyWith(
        clearError: true,
        fieldErrors: const <String, String>{},
      );
    }
  }

  /// Validates persisted JWT via `GET /api/auth/me` with local JWT expiry check
  /// and fast timeout fallback. Enforces citizen-only role access.
  Future<bool> verifySession() async {
    final token = await _storage.readToken();
    if (!ref.mounted) return false;

    if (token == null || token.isEmpty) {
      state = const AuthState(status: AuthStatus.unauthenticated);
      return false;
    }

    if (isJwtExpired(token)) {
      await _storage.clearSession();
      if (!ref.mounted) return false;
      state = const AuthState(status: AuthStatus.unauthenticated);
      return false;
    }

    final cachedUser = await _storage.readUser();
    if (!ref.mounted) return false;

    try {
      final response = await _api.get<dynamic>(
        '/api/auth/me',
        options: Options(
          sendTimeout: const Duration(seconds: 4),
          receiveTimeout: const Duration(seconds: 4),
        ),
      );
      if (!ref.mounted) return false;
      final user = _extractUser(response.data);
      if (user != null) {
        if (!_isSupportedRole(user.role)) {
          await _storage.clearSession();
          if (!ref.mounted) return false;
          state = const AuthState(
            status: AuthStatus.unauthenticated,
            errorMessage: staffPortalMessage,
          );
          return false;
        }
        await _storage.saveSession(
          token: token,
          user: user,
          persist: _storage.isSessionPersisted,
        );
        if (!ref.mounted) return false;
        state = AuthState(
          status: AuthStatus.authenticated,
          user: user,
          token: token,
        );
        return true;
      }
      if (cachedUser != null) {
        if (!_isSupportedRole(cachedUser.role)) {
          await _storage.clearSession();
          if (!ref.mounted) return false;
          state = const AuthState(
            status: AuthStatus.unauthenticated,
            errorMessage: staffPortalMessage,
          );
          return false;
        }
        state = AuthState(
          status: AuthStatus.authenticated,
          user: cachedUser,
          token: token,
        );
        return true;
      }
      await _storage.clearSession();
      if (!ref.mounted) return false;
      state = const AuthState(status: AuthStatus.unauthenticated);
      return false;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      if (e.statusCode == 401 || e.statusCode == 403) {
        await _storage.clearSession();
        if (!ref.mounted) return false;
        state = const AuthState(status: AuthStatus.unauthenticated);
        return false;
      }
      // Fast timeout / offline fallback if cached non-expired citizen session exists locally.
      if ((e.isTimeout || e.isNetworkError) &&
          cachedUser != null &&
          !isJwtExpired(token)) {
        if (!_isSupportedRole(cachedUser.role)) {
          await _storage.clearSession();
          if (!ref.mounted) return false;
          state = const AuthState(
            status: AuthStatus.unauthenticated,
            errorMessage: staffPortalMessage,
          );
          return false;
        }
        state = AuthState(
          status: AuthStatus.authenticated,
          user: cachedUser,
          token: token,
        );
        return true;
      }
      state = const AuthState(status: AuthStatus.unauthenticated);
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      if (cachedUser != null && !isJwtExpired(token)) {
        if (!_isSupportedRole(cachedUser.role)) {
          await _storage.clearSession();
          if (!ref.mounted) return false;
          state = const AuthState(
            status: AuthStatus.unauthenticated,
            errorMessage: staffPortalMessage,
          );
          return false;
        }
        state = AuthState(
          status: AuthStatus.authenticated,
          user: cachedUser,
          token: token,
        );
        return true;
      }
      state = const AuthState(status: AuthStatus.unauthenticated);
      return false;
    }
  }

  Future<bool> login({
    required String email,
    required String password,
    bool rememberMe = true,
  }) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      fieldErrors: const <String, String>{},
    );

    try {
      final response = await _api.post<dynamic>(
        '/api/auth/login',
        data: <String, dynamic>{
          'email': email.trim(),
          'password': password,
        },
        options: Options(extra: const <String, dynamic>{'skipAuth': true}),
      );
      if (!ref.mounted) return false;

      final token = _extractToken(response.data);
      if (token == null || token.isEmpty) {
        throw const ApiException(
          message: 'We could not complete sign-in right now. Please try again.',
        );
      }

      // Fetch citizen profile using the candidate token BEFORE persisting anything
      // so a failed profile fetch never leaves an orphaned token in storage.
      var user = _extractUser(response.data);
      user ??= await _fetchMeWithToken(tokenOverride: token);
      if (!ref.mounted) return false;

      if (user == null) {
        throw const ApiException(
          message: 'Unable to load citizen profile after sign in.',
        );
      }

      if (!_isSupportedRole(user.role)) {
        await _storage.clearSession();
        if (!ref.mounted) return false;
        state = const AuthState(
          status: AuthStatus.unauthenticated,
          isLoading: false,
          errorMessage: staffPortalMessage,
        );
        return false;
      }

      await _storage.saveRememberedLogin(
        rememberMe: rememberMe,
        email: email.trim(),
      );
      await _storage.saveSession(
        token: token,
        user: user,
        persist: rememberMe,
      );
      if (!ref.mounted) return false;

      state = AuthState(
        status: AuthStatus.authenticated,
        user: user,
        token: token,
        isLoading: false,
      );
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        status: AuthStatus.unauthenticated,
        isLoading: false,
        errorMessage: e.message,
        fieldErrors: e.fieldErrors,
      );
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        status: AuthStatus.unauthenticated,
        isLoading: false,
        errorMessage: 'Unable to sign in right now. Please try again.',
      );
      return false;
    }
  }

  Future<bool> register({
    required String fullName,
    required String email,
    required String mobileNumber,
    required String password,
    String? preferredLanguage,
  }) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      fieldErrors: const <String, String>{},
    );

    final normalizedMobile = _normalizeMobile(mobileNumber);
    final lang = preferredLanguage ?? ref.read(localeProvider).code;

    try {
      final response = await _api.post<dynamic>(
        '/api/auth/register',
        data: <String, dynamic>{
          'full_name': fullName.trim(),
          'email': email.trim(),
          'mobile_number': normalizedMobile,
          'password': password,
          'preferred_language': lang,
        },
        options: Options(extra: const <String, dynamic>{'skipAuth': true}),
      );
      if (!ref.mounted) return false;

      var token = _extractToken(response.data);
      var user = _extractUser(response.data);

      // If register returned user without JWT, sign in seamlessly.
      if (token == null || token.isEmpty) {
        final loginResponse = await _api.post<dynamic>(
          '/api/auth/login',
          data: <String, dynamic>{
            'email': email.trim(),
            'password': password,
          },
          options: Options(extra: const <String, dynamic>{'skipAuth': true}),
        );
        if (!ref.mounted) return false;
        token = _extractToken(loginResponse.data);
        user ??= _extractUser(loginResponse.data);
      }

      if (token == null || token.isEmpty) {
        throw const ApiException(
          message: 'Registration succeeded, but session token was missing.',
        );
      }

      user ??= await _fetchMeWithToken(tokenOverride: token);
      user ??= UserProfile(
        id: '',
        fullName: fullName.trim(),
        email: email.trim(),
        mobileNumber: normalizedMobile,
        preferredLanguage: lang,
      );

      await _storage.saveRememberedLogin(
        rememberMe: true,
        email: email.trim(),
      );
      await _storage.saveSession(token: token, user: user, persist: true);
      if (!ref.mounted) return false;

      state = AuthState(
        status: AuthStatus.authenticated,
        user: user,
        token: token,
        isLoading: false,
      );
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        status: AuthStatus.unauthenticated,
        isLoading: false,
        errorMessage: e.message,
        fieldErrors: e.fieldErrors,
      );
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        status: AuthStatus.unauthenticated,
        isLoading: false,
        errorMessage: 'Unable to create account right now. Please try again.',
      );
      return false;
    }
  }

  Future<ForgotPasswordResult> forgotPassword({required String email}) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      fieldErrors: const <String, String>{},
    );
    try {
      await _api.post<dynamic>(
        '/api/auth/forgot-password',
        data: <String, dynamic>{'email': email.trim()},
        options: Options(extra: const <String, dynamic>{'skipAuth': true}),
      );
      if (!ref.mounted) {
        return const ForgotPasswordResult(success: false, message: '');
      }
      state = state.copyWith(isLoading: false);

      return const ForgotPasswordResult(
        success: true,
        message: _genericResetSentMessage,
      );
    } on ApiException catch (e) {
      if (!ref.mounted) {
        return ForgotPasswordResult(success: false, message: e.message);
      }
      state = state.copyWith(
        isLoading: false,
        errorMessage: e.message,
        fieldErrors: e.fieldErrors,
      );
      return ForgotPasswordResult(success: false, message: e.message);
    } catch (_) {
      const msg = 'Unable to send reset code. Please try again.';
      if (ref.mounted) {
        state = state.copyWith(isLoading: false, errorMessage: msg);
      }
      return const ForgotPasswordResult(success: false, message: msg);
    }
  }

  Future<bool> resetPassword({
    required String email,
    required String code,
    required String newPassword,
  }) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      fieldErrors: const <String, String>{},
    );
    try {
      await _api.post<dynamic>(
        '/api/auth/reset-password',
        data: <String, dynamic>{
          'email': email.trim(),
          'code_or_token': code.trim(),
          'new_password': newPassword,
        },
        options: Options(extra: const <String, dynamic>{'skipAuth': true}),
      );
      if (!ref.mounted) return false;
      state = state.copyWith(isLoading: false, clearError: true);
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isLoading: false,
        errorMessage: e.message,
        fieldErrors: e.fieldErrors,
      );
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Unable to reset password. Please try again.',
      );
      return false;
    }
  }

  Future<bool> changeEmail({
    required String newEmail,
    required String currentPassword,
  }) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      fieldErrors: const <String, String>{},
    );
    try {
      final response = await _api.post<dynamic>(
        '/api/auth/change-email',
        data: <String, dynamic>{
          'new_email': newEmail.trim(),
          'current_password': currentPassword,
        },
      );
      if (!ref.mounted) return false;
      final newToken = _extractToken(response.data);
      final updatedUser = _extractUser(response.data);
      final persist = _storage.isSessionPersisted;
      if (newToken != null && newToken.isNotEmpty) {
        await _storage.writeToken(newToken, persist: persist);
      }
      if (updatedUser != null) {
        await _storage.writeUser(updatedUser, persist: persist);
      } else {
        await refreshProfile();
      }
      if (!ref.mounted) return false;
      state = state.copyWith(
        status: AuthStatus.authenticated,
        user: updatedUser ?? state.user,
        token: newToken ?? state.token,
        isLoading: false,
        clearError: true,
      );
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isLoading: false,
        errorMessage: e.message,
        fieldErrors: e.fieldErrors,
      );
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Unable to update email address.',
      );
      return false;
    }
  }

  Future<UserProfile?> refreshProfile() async {
    final user = await _fetchMeWithToken();
    if (!ref.mounted) return null;
    if (user != null) {
      await _storage.writeUser(user, persist: _storage.isSessionPersisted);
      if (!ref.mounted) return null;
      state = state.copyWith(
        status: AuthStatus.authenticated,
        user: user,
      );
    }
    return user;
  }

  /// Updates citizen profile fields (`PUT /api/auth/profile`) and persists locally.
  Future<bool> updateProfile({
    String? fullName,
    String? mobileNumber,
    String? preferredLanguage,
    Map<String, dynamic>? channels,
  }) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      fieldErrors: const <String, String>{},
    );
    try {
      final payload = <String, dynamic>{
        if (fullName != null && fullName.trim().isNotEmpty)
          'full_name': fullName.trim(),
        if (mobileNumber != null && mobileNumber.trim().isNotEmpty)
          'mobile_number': _normalizeMobile(mobileNumber),
        if (preferredLanguage != null && preferredLanguage.trim().isNotEmpty)
          'preferred_language': preferredLanguage.trim().toLowerCase(),
        if (channels != null) 'channels': channels,
      };
      final response = await _api.put<dynamic>(
        '/api/auth/profile',
        data: payload,
      );
      if (!ref.mounted) return false;

      UserProfile? updated;
      final data = response.data;
      if (data is Map<String, dynamic>) {
        if (data['profile'] is Map<String, dynamic>) {
          updated = UserProfile.fromJson(
            data['profile'] as Map<String, dynamic>,
          );
        } else {
          updated = _extractUser(data);
        }
      }
      updated ??= state.user?.copyWith(
        fullName: fullName?.trim(),
        mobileNumber:
            mobileNumber != null ? _normalizeMobile(mobileNumber) : null,
        preferredLanguage: preferredLanguage?.trim().toLowerCase(),
        channels: channels,
      );

      if (updated != null) {
        await _storage.writeUser(updated, persist: _storage.isSessionPersisted);
      }
      if (!ref.mounted) return false;
      state = state.copyWith(
        status: AuthStatus.authenticated,
        user: updated ?? state.user,
        isLoading: false,
        clearError: true,
      );
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isLoading: false,
        errorMessage: e.message,
        fieldErrors: e.fieldErrors,
      );
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Unable to update profile right now. Please try again.',
      );
      return false;
    }
  }

  Future<void> logout() async {
    await _storage.clearSession();
    if (!ref.mounted) return;
    state = const AuthState(status: AuthStatus.unauthenticated);
  }

  Future<UserProfile?> _fetchMeWithToken({String? tokenOverride}) async {
    try {
      final options = tokenOverride != null && tokenOverride.isNotEmpty
          ? Options(
              headers: <String, dynamic>{
                'Authorization': 'Bearer $tokenOverride',
              },
              extra: const <String, dynamic>{'skipAuth': true},
            )
          : null;
      final response = await _api.get<dynamic>('/api/auth/me', options: options);
      return _extractUser(response.data);
    } catch (_) {
      return null;
    }
  }

  /// Citizens get the citizen app; officers get their field task list.
  static bool _isSupportedRole(String? role) {
    final value = (role ?? '').trim().toLowerCase();
    return value == 'citizen' || staffRoles.contains(value);
  }

  static const Set<String> staffRoles = <String>{
    'department', 'officer', 'supervisor', 'sensitive_cell', 'admin',
  };

  /// Returns true when [token] is a 3-part JWT whose `exp` claim is at or
  /// before [now]. Opaque non-JWT tokens return false so server verification
  /// remains authoritative.
  static bool isJwtExpired(String token, {DateTime? now}) {
    final parts = token.split('.');
    if (parts.length != 3) return false;
    try {
      final normalized = base64Url.normalize(parts[1]);
      final decoded = jsonDecode(utf8.decode(base64Url.decode(normalized)));
      if (decoded is! Map<String, dynamic>) return false;
      final exp = decoded['exp'];
      if (exp is num) {
        final expiry = DateTime.fromMillisecondsSinceEpoch(
          (exp * 1000).round(),
          isUtc: true,
        );
        final current = (now ?? DateTime.now()).toUtc();
        return !expiry.isAfter(current);
      }
    } catch (_) {
      return false;
    }
    return false;
  }

  static String _normalizeMobile(String raw) {
    return raw.trim().replaceAll(RegExp(r'[\s\-()]'), '');
  }

  static String? _extractToken(dynamic data) {
    if (data is! Map<String, dynamic>) return null;
    final token =
        data['access_token'] ?? data['token'] ?? data['jwt'] ?? data['id_token'];
    return token?.toString();
  }

  static UserProfile? _extractUser(dynamic data) {
    if (data is! Map<String, dynamic>) return null;
    final nested = data['user'];
    if (nested is Map<String, dynamic>) {
      return UserProfile.fromJson(nested);
    }
    if (data.containsKey('email') ||
        data.containsKey('user_id') ||
        data.containsKey('full_name')) {
      return UserProfile.fromJson(data);
    }
    return null;
  }
}

final authProvider =
    NotifierProvider<AuthNotifier, AuthState>(AuthNotifier.new);
