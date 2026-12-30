import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../config/api_config.dart';

/// Authenticated citizen profile persisted locally & synced with `/api/auth/me`.
@immutable
class UserProfile {
  const UserProfile({
    required this.id,
    required this.fullName,
    required this.email,
    required this.mobileNumber,
    this.role = 'citizen',
    this.preferredLanguage = 'en',
    this.pseudonym,
    this.emailVerified = false,
    this.ward,
    this.address,
    this.avatarUrl,
    this.channels = const <String, dynamic>{
      'in_app': true,
      'push': true,
      'email': true,
      'whatsapp': false,
    },
    this.createdAt,
  });

  final String id;
  final String fullName;
  final String email;
  final String mobileNumber;
  final String role;
  final String preferredLanguage;
  final String? pseudonym;
  final bool emailVerified;
  final String? ward;
  final String? address;
  final String? avatarUrl;
  final Map<String, dynamic> channels;
  final DateTime? createdAt;

  String get initials {
    final parts = fullName
        .trim()
        .split(RegExp(r'\s+'))
        .where((p) => p.isNotEmpty)
        .toList();
    if (parts.isEmpty) return 'C';
    if (parts.length == 1) return parts.first[0].toUpperCase();
    return (parts.first[0] + parts.last[0]).toUpperCase();
  }

  UserProfile copyWith({
    String? id,
    String? fullName,
    String? email,
    String? mobileNumber,
    String? role,
    String? preferredLanguage,
    String? pseudonym,
    bool? emailVerified,
    String? ward,
    String? address,
    String? avatarUrl,
    Map<String, dynamic>? channels,
    DateTime? createdAt,
  }) {
    return UserProfile(
      id: id ?? this.id,
      fullName: fullName ?? this.fullName,
      email: email ?? this.email,
      mobileNumber: mobileNumber ?? this.mobileNumber,
      role: role ?? this.role,
      preferredLanguage: preferredLanguage ?? this.preferredLanguage,
      pseudonym: pseudonym ?? this.pseudonym,
      emailVerified: emailVerified ?? this.emailVerified,
      ward: ward ?? this.ward,
      address: address ?? this.address,
      avatarUrl: avatarUrl ?? this.avatarUrl,
      channels: channels ?? this.channels,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'id': id,
      'full_name': fullName,
      'email': email,
      'mobile_number': mobileNumber,
      'role': role,
      'preferred_language': preferredLanguage,
      if (pseudonym != null) 'pseudonym': pseudonym,
      'email_verified': emailVerified,
      if (ward != null) 'ward': ward,
      if (address != null) 'address': address,
      if (avatarUrl != null) 'avatar_url': avatarUrl,
      'channels': channels,
      if (createdAt != null) 'created_at': createdAt!.toIso8601String(),
    };
  }

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    final rawId = json['user_id'] ?? json['id'] ?? json['sub'] ?? '';
    final rawName =
        json['full_name'] ?? json['fullName'] ?? json['name'] ?? '';
    final rawEmail = json['email'] ?? '';
    final rawMobile = json['mobile_number'] ??
        json['mobileNumber'] ??
        json['mobile'] ??
        json['phone'] ??
        '';
    final rawLang = json['preferred_language'] ??
        json['preferredLanguage'] ??
        json['language'] ??
        'en';
    final rawCreatedAt = json['created_at'] ?? json['createdAt'];
    final rawChannels = json['channels'] ?? json['channels_json'];

    return UserProfile(
      id: rawId.toString(),
      fullName: rawName.toString(),
      email: rawEmail.toString(),
      mobileNumber: rawMobile.toString(),
      role: (json['role'] ?? 'citizen').toString(),
      preferredLanguage: rawLang.toString(),
      pseudonym: json['pseudonym']?.toString(),
      emailVerified: json['email_verified'] == true,
      ward: json['ward']?.toString(),
      address: json['address']?.toString(),
      avatarUrl: (json['avatar_url'] ?? json['avatarUrl'])?.toString(),
      channels: rawChannels is Map<String, dynamic>
          ? Map<String, dynamic>.from(rawChannels)
          : const <String, dynamic>{
              'in_app': true,
              'push': true,
              'email': true,
              'whatsapp': false,
            },
      createdAt: rawCreatedAt is String ? DateTime.tryParse(rawCreatedAt) : null,
    );
  }

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is UserProfile &&
        other.id == id &&
        other.fullName == fullName &&
        other.email == email &&
        other.mobileNumber == mobileNumber &&
        other.role == role &&
        other.preferredLanguage == preferredLanguage &&
        other.ward == ward &&
        other.address == address &&
        other.avatarUrl == avatarUrl;
  }

  @override
  int get hashCode => Object.hash(
        id,
        fullName,
        email,
        mobileNumber,
        role,
        preferredLanguage,
        ward,
        address,
        avatarUrl,
      );
}

/// Mobile tokens are stored only in FlutterSecureStorage.
/// SharedPreferences fallback for Web, Desktop, and test environments.
class SessionStorage {
  SessionStorage({
    FlutterSecureStorage? secureStorage,
    SharedPreferences? prefs,
  })  : _secureStorage = secureStorage ?? const FlutterSecureStorage(),
        _prefs = prefs;

  static const String _tokenKey = 'voice2fix_jwt_token';
  static const String _userKey = 'voice2fix_user_profile';
  static const String _rememberEmailKey = 'voice2fix_remembered_email';
  static const String _rememberMeKey = 'voice2fix_remember_me';

  final FlutterSecureStorage _secureStorage;
  SharedPreferences? _prefs;
  String? _cachedToken;
  UserProfile? _cachedUser;
  bool _isSessionPersisted = true;

  bool get _preferSharedPrefs {
    if (kIsWeb) return true;
    return defaultTargetPlatform == TargetPlatform.windows ||
        defaultTargetPlatform == TargetPlatform.linux ||
        defaultTargetPlatform == TargetPlatform.macOS;
  }

  Future<SharedPreferences?> _getPrefs() async {
    if (_prefs != null) return _prefs;
    try {
      _prefs = await SharedPreferences.getInstance();
    } catch (_) {
      return null;
    }
    return _prefs;
  }

  String? get cachedToken => _cachedToken;

  UserProfile? get cachedUser => _cachedUser;

  /// False when the current session was started with `persist: false`
  /// (Remember me unchecked), keeping credentials in memory only.
  bool get isSessionPersisted => _isSessionPersisted;

  Future<String?> readToken() async {
    if (_cachedToken?.isNotEmpty == true) return _cachedToken;
    final prefs = await _getPrefs();
    if (_preferSharedPrefs) return _cachedToken = prefs?.getString(_tokenKey);
    // Remove the old plaintext mirror even if the keystore is unavailable.
    final old = prefs?.getString(_tokenKey);
    await prefs?.remove(_tokenKey);
    try {
      final secure = await _secureStorage.read(key: _tokenKey);
      if (secure?.isNotEmpty == true) return _cachedToken = secure;
      if (old?.isNotEmpty == true) {
        await _secureStorage.write(key: _tokenKey, value: old);
        return _cachedToken = old;
      }
    } catch (_) {
      // An inaccessible keystore requires a fresh sign-in.
    }
    return null;
  }

  Future<void> writeToken(String token, {bool persist = true}) async {
    _cachedToken = token;
    _isSessionPersisted = persist;
    final prefs = await _getPrefs();
    if (!persist) {
      await prefs?.remove(_tokenKey);
      if (!_preferSharedPrefs) {
        try {
          await _secureStorage.delete(key: _tokenKey);
        } catch (_) {
          // Ignore if unavailable.
        }
      }
      return;
    }
    if (_preferSharedPrefs) {
      await prefs?.setString(_tokenKey, token);
      return;
    }
    await prefs?.remove(_tokenKey);
    try {
      await _secureStorage.write(key: _tokenKey, value: token);
    } catch (_) {
      // Memory-only for this run. Never retain an older account's token.
      try {
        await _secureStorage.delete(key: _tokenKey);
      } catch (_) {}
    }
  }

  Future<void> deleteToken() async {
    _cachedToken = null;
    _isSessionPersisted = true;
    if (!_preferSharedPrefs) {
      try {
        await _secureStorage.delete(key: _tokenKey);
      } catch (_) {
        // Ignore if unavailable.
      }
    }
    final prefs = await _getPrefs();
    await prefs?.remove(_tokenKey);
  }

  Future<UserProfile?> readUser() async {
    if (_cachedUser != null) return _cachedUser;
    String? raw;
    if (!_preferSharedPrefs) {
      final prefs = await _getPrefs();
      final legacy = prefs?.getString(_userKey);
      // Migrate and remove any legacy plaintext PII JSON from SharedPreferences.
      await prefs?.remove(_userKey);
      try {
        raw = await _secureStorage.read(key: _userKey);
        if ((raw == null || raw.isEmpty) &&
            legacy != null &&
            legacy.isNotEmpty) {
          await _secureStorage.write(key: _userKey, value: legacy);
          raw = legacy;
        }
      } catch (_) {
        // Keystore unavailable on native mobile; do not persist plaintext PII.
        raw = legacy;
      }
    } else {
      final prefs = await _getPrefs();
      raw = prefs?.getString(_userKey);
    }
    if (raw == null || raw.isEmpty) return null;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map<String, dynamic>) {
        return _cachedUser = UserProfile.fromJson(decoded);
      }
    } catch (_) {
      return null;
    }
    return null;
  }

  Future<void> writeUser(UserProfile user, {bool persist = true}) async {
    _cachedUser = user;
    final prefs = await _getPrefs();
    if (!persist) {
      await prefs?.remove(_userKey);
      if (!_preferSharedPrefs) {
        try {
          await _secureStorage.delete(key: _userKey);
        } catch (_) {
          // Ignore if unavailable.
        }
      }
      return;
    }
    final encoded = jsonEncode(user.toJson());
    if (_preferSharedPrefs) {
      await prefs?.setString(_userKey, encoded);
      return;
    }
    // Never store full plaintext PII user JSON in SharedPreferences on native mobile.
    await prefs?.remove(_userKey);
    try {
      await _secureStorage.write(key: _userKey, value: encoded);
    } catch (_) {
      // Keep in memory only for this run; clear any older persisted profile.
      try {
        await _secureStorage.delete(key: _userKey);
      } catch (_) {}
    }
  }

  Future<void> saveSession({
    required String token,
    required UserProfile user,
    bool persist = true,
  }) async {
    await writeToken(token, persist: persist);
    await writeUser(user, persist: persist);
  }

  Future<void> clearSession() async {
    _cachedUser = null;
    await deleteToken();
    if (!_preferSharedPrefs) {
      try {
        await _secureStorage.delete(key: _userKey);
      } catch (_) {
        // Ignore if unavailable.
      }
    }
    final prefs = await _getPrefs();
    await prefs?.remove(_userKey);
  }

  Future<void> saveRememberedLogin({
    required bool rememberMe,
    required String email,
  }) async {
    final prefs = await _getPrefs();
    if (prefs == null) return;
    await prefs.setBool(_rememberMeKey, rememberMe);
    if (rememberMe && email.trim().isNotEmpty) {
      await prefs.setString(_rememberEmailKey, email.trim());
    } else {
      await prefs.remove(_rememberEmailKey);
    }
  }

  Future<({bool rememberMe, String? email})> readRememberedLogin() async {
    final prefs = await _getPrefs();
    if (prefs == null) return (rememberMe: true, email: null);
    final remember = prefs.getBool(_rememberMeKey) ?? true;
    final email = prefs.getString(_rememberEmailKey);
    return (rememberMe: remember, email: email);
  }
}

final sessionStorageProvider = Provider<SessionStorage>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return SessionStorage(prefs: prefs);
});
