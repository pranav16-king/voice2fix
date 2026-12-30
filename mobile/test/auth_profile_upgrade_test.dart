import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/storage/session_storage.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/core/theme/app_tokens.dart';
import 'package:swag_citizen_mobile/features/auth/auth_provider.dart';
import 'package:swag_citizen_mobile/features/auth/forgot_password_screen.dart';
import 'package:swag_citizen_mobile/features/auth/login_screen.dart';
import 'package:swag_citizen_mobile/features/auth/register_screen.dart';
import 'package:swag_citizen_mobile/features/profile/profile_screen.dart';

class MockApiClient extends Mock implements ApiClient {}

class _InMemorySecureStorage extends FlutterSecureStorage {
  _InMemorySecureStorage([Map<String, String>? seed])
      : data = <String, String>{...?seed};

  final Map<String, String> data;

  @override
  Future<String?> read({
    required String key,
    AppleOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
  }) async =>
      data[key];

  @override
  Future<void> write({
    required String key,
    required String? value,
    AppleOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {
    if (value == null) {
      data.remove(key);
    } else {
      data[key] = value;
    }
  }

  @override
  Future<void> delete({
    required String key,
    AppleOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {
    data.remove(key);
  }
}

String _makeJwt({required DateTime exp}) {
  String encode(Map<String, dynamic> map) =>
      base64Url.encode(utf8.encode(jsonEncode(map))).replaceAll('=', '');
  final header = encode(<String, dynamic>{'alg': 'HS256', 'typ': 'JWT'});
  final payload = encode(<String, dynamic>{
    'sub': 'USR-1',
    'exp': exp.toUtc().millisecondsSinceEpoch ~/ 1000,
  });
  return '$header.$payload.signature';
}

void _stubTranslation(MockApiClient mockApi) {
  when(
    () => mockApi.post<dynamic>(
      '/translate',
      data: any(named: 'data'),
      options: any(named: 'options'),
    ),
  ).thenAnswer((_) async => Response<dynamic>(
        requestOptions: RequestOptions(path: '/translate'),
        statusCode: 200,
        data: const <String, dynamic>{'translated': <String>[]},
      ));
}

void _stubEmptyDashboard(MockApiClient mockApi) {
  for (final path in const <String>['/api/citizen/dashboard', '/api/grievances']) {
    when(
      () => mockApi.get<dynamic>(
        path,
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((_) async => Response<dynamic>(
          requestOptions: RequestOptions(path: path),
          statusCode: 200,
          data: const <String, dynamic>{
            'counts': <String, dynamic>{
              'total': 0,
              'pending': 0,
              'in_progress': 0,
              'resolved': 0,
            },
            'tickets': <Map<String, dynamic>>[],
            'grievances': <Map<String, dynamic>>[],
          },
        ));
  }
}

void _setPhoneViewport(WidgetTester tester, {Size size = const Size(360, 800)}) {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  GoogleFonts.config.allowRuntimeFetching = false;
  AppMotion.enableContinuousAnimations = false;

  setUp(() {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    FlutterSecureStorage.setMockInitialValues(<String, String>{});
  });

  group('SessionStorage & AuthNotifier security upgrades', () {
    test('rejects a role the app does not serve on login and clears any stored token',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage(<String, String>{
        'voice2fix_jwt_token': 'old-citizen-token',
        'voice2fix_user_profile': jsonEncode(const UserProfile(
          id: 'old',
          fullName: 'Old Citizen',
          email: 'old@example.com',
          mobileNumber: '9876543210',
        ).toJson()),
      });
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/login',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/login'),
            statusCode: 200,
            data: <String, dynamic>{
              'access_token': 'officer-token',
              'user': <String, dynamic>{
                'user_id': 'OFF-1',
                'full_name': 'Officer Rao',
                'email': 'officer@gov.in',
                'mobile_number': '9999999999',
                'role': 'contractor',
              },
            },
          ));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final ok = await container.read(authProvider.notifier).login(
            email: 'officer@gov.in',
            password: 'Password123',
            rememberMe: true,
          );

      expect(ok, isFalse);
      final state = container.read(authProvider);
      expect(state.status, AuthStatus.unauthenticated);
      expect(state.errorMessage, contains('web portal'));
      expect(secure.data['voice2fix_jwt_token'], isNull);
      expect(secure.data['voice2fix_user_profile'], isNull);
      expect(storage.cachedToken, isNull);
    });

    test('signs an officer in to the field task list',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage(<String, String>{
        'voice2fix_jwt_token': 'old-citizen-token',
        'voice2fix_user_profile': jsonEncode(const UserProfile(
          id: 'old',
          fullName: 'Old Citizen',
          email: 'old@example.com',
          mobileNumber: '9876543210',
        ).toJson()),
      });
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/login',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/login'),
            statusCode: 200,
            data: <String, dynamic>{
              'access_token': 'officer-token',
              'user': <String, dynamic>{
                'user_id': 'OFF-1',
                'full_name': 'Officer Rao',
                'email': 'officer@gov.in',
                'mobile_number': '9999999999',
                'role': 'officer',
              },
            },
          ));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final ok = await container.read(authProvider.notifier).login(
            email: 'officer@gov.in',
            password: 'Password123',
            rememberMe: true,
          );

      expect(ok, isTrue);
      final state = container.read(authProvider);
      expect(state.status, AuthStatus.authenticated);
      expect(AuthNotifier.staffRoles, contains(state.user?.role));
    });

    test('rememberMe=false keeps token in memory only and clears prior storage',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage(<String, String>{
        'voice2fix_jwt_token': 'stale-persisted-token',
        'voice2fix_user_profile': jsonEncode(const UserProfile(
          id: 'old',
          fullName: 'Old User',
          email: 'old@example.com',
          mobileNumber: '9876543210',
        ).toJson()),
      });
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/login',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/login'),
            statusCode: 200,
            data: <String, dynamic>{
              'access_token': 'ephemeral-jwt',
              'user': <String, dynamic>{
                'user_id': 'CIT-1',
                'full_name': 'Asha Patil',
                'email': 'asha@example.com',
                'mobile_number': '+919876543210',
                'role': 'citizen',
              },
            },
          ));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final ok = await container.read(authProvider.notifier).login(
            email: 'asha@example.com',
            password: 'Password123',
            rememberMe: false,
          );

      expect(ok, isTrue);
      expect(storage.cachedToken, 'ephemeral-jwt');
      expect(storage.isSessionPersisted, isFalse);
      expect(secure.data['voice2fix_jwt_token'], isNull);
      expect(secure.data['voice2fix_user_profile'], isNull);
      expect(prefs.getString('voice2fix_jwt_token'), isNull);
      expect(prefs.getString('voice2fix_user_profile'), isNull);
    });

    test('rememberMe=true stores user JSON in secure storage, not SharedPrefs',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage();
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);

      const user = UserProfile(
        id: 'CIT-42',
        fullName: 'Meera Joshi',
        email: 'meera@example.com',
        mobileNumber: '+919876543210',
      );
      await storage.saveSession(token: 'persisted-jwt', user: user, persist: true);

      expect(secure.data['voice2fix_jwt_token'], 'persisted-jwt');
      expect(secure.data['voice2fix_user_profile'], isNotNull);
      expect(prefs.getString('voice2fix_jwt_token'), isNull);
      expect(prefs.getString('voice2fix_user_profile'), isNull);
    });

    test('login does not orphan token when /api/auth/me fetch fails', () async {
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage();
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/login',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/login'),
            statusCode: 200,
            data: const <String, dynamic>{
              'access_token': 'candidate-jwt',
            },
          ));
      when(
        () => mockApi.get<dynamic>(
          '/api/auth/me',
          options: any(named: 'options'),
        ),
      ).thenThrow(const ApiException(message: 'Network down', isNetworkError: true));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final ok = await container.read(authProvider.notifier).login(
            email: 'citizen@example.com',
            password: 'Password123',
          );

      expect(ok, isFalse);
      expect(storage.cachedToken, isNull);
      expect(secure.data['voice2fix_jwt_token'], isNull);
      expect(prefs.getString('voice2fix_jwt_token'), isNull);
    });

    test('verifySession rejects expired JWT offline and clears storage',
        () async {
      final expiredJwt = _makeJwt(
        exp: DateTime.now().subtract(const Duration(minutes: 5)),
      );
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage(<String, String>{
        'voice2fix_jwt_token': expiredJwt,
        'voice2fix_user_profile': jsonEncode(const UserProfile(
          id: 'CIT-1',
          fullName: 'Asha Patil',
          email: 'asha@example.com',
          mobileNumber: '+919876543210',
        ).toJson()),
      });
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();

      when(
        () => mockApi.get<dynamic>(
          '/api/auth/me',
          options: any(named: 'options'),
        ),
      ).thenThrow(const ApiException(message: 'Offline', isNetworkError: true));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final ok = await container.read(authProvider.notifier).verifySession();

      expect(ok, isFalse);
      expect(container.read(authProvider).status, AuthStatus.unauthenticated);
      expect(secure.data['voice2fix_jwt_token'], isNull);
      expect(secure.data['voice2fix_user_profile'], isNull);
    });

    test('verifySession allows non-expired JWT offline fallback for citizen',
        () async {
      final validJwt = _makeJwt(
        exp: DateTime.now().add(const Duration(hours: 2)),
      );
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage(<String, String>{
        'voice2fix_jwt_token': validJwt,
        'voice2fix_user_profile': jsonEncode(const UserProfile(
          id: 'CIT-1',
          fullName: 'Asha Patil',
          email: 'asha@example.com',
          mobileNumber: '+919876543210',
          role: 'citizen',
        ).toJson()),
      });
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();

      when(
        () => mockApi.get<dynamic>(
          '/api/auth/me',
          options: any(named: 'options'),
        ),
      ).thenThrow(const ApiException(message: 'Offline', isNetworkError: true));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final ok = await container.read(authProvider.notifier).verifySession();

      expect(ok, isTrue);
      expect(container.read(authProvider).user?.fullName, 'Asha Patil');
    });

    test('forgotPassword never exposes dev_code in returned message', () async {
      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/forgot-password',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/forgot-password'),
            statusCode: 200,
            data: const <String, dynamic>{
              'message': 'Code is 991122',
              'dev_code': '991122',
            },
          ));

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      final res = await container
          .read(authProvider.notifier)
          .forgotPassword(email: 'asha@example.com');

      expect(res.success, isTrue);
      expect(res.message, isNot(contains('991122')));
    });
  });

  group('Auth & Profile screens render cleanly at 360x800', () {
    testWidgets('LoginScreen renders without overflow and defers errors',
        (tester) async {
      _setPhoneViewport(tester);
      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      _stubTranslation(mockApi);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: const LoginScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      expect(find.text('Welcome back'), findsOneWidget);
      expect(find.text('Email address is required'), findsNothing);
    });

    testWidgets('RegisterScreen renders without overflow and has no role picker',
        (tester) async {
      _setPhoneViewport(tester);
      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      _stubTranslation(mockApi);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: const RegisterScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      expect(find.text('Full name is required'), findsNothing);
      expect(find.byType(DropdownButton<String>), findsNothing);
    });

    testWidgets(
        'ForgotPasswordScreen step 2 uses AutofillGroup and hides dev_code',
        (tester) async {
      _setPhoneViewport(tester);
      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      _stubTranslation(mockApi);

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/forgot-password',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/forgot-password'),
            statusCode: 200,
            data: const <String, dynamic>{
              'message': 'sent',
              'dev_code': '774411',
            },
          ));

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: const ForgotPasswordScreen(initialEmail: 'asha@example.com'),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('Send verification code'));
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      expect(find.byType(AutofillGroup), findsOneWidget);
      expect(find.textContaining('774411'), findsNothing);
      final codeField = tester.widget<TextField>(find.byType(TextField).at(0));
      expect(codeField.controller?.text, isEmpty);
      expect(codeField.autofillHints, contains(AutofillHints.oneTimeCode));
      final newPassField = tester.widget<TextField>(find.byType(TextField).at(1));
      expect(newPassField.autofillHints, contains(AutofillHints.newPassword));
    });

    testWidgets(
        'ProfileScreen reset sheet hides dev_code, edit shows Profile updated, and toggleChannel errors visibly',
        (tester) async {
      _setPhoneViewport(tester);
      final prefs = await SharedPreferences.getInstance();
      final secure = _InMemorySecureStorage(<String, String>{
        'voice2fix_jwt_token': _makeJwt(
          exp: DateTime.now().add(const Duration(hours: 2)),
        ),
        'voice2fix_user_profile': jsonEncode(const UserProfile(
          id: 'CIT-1',
          fullName: 'Asha Patil',
          email: 'asha@example.com',
          mobileNumber: '+919876543210',
          role: 'citizen',
        ).toJson()),
      });
      final storage = SessionStorage(secureStorage: secure, prefs: prefs);
      final mockApi = MockApiClient();
      _stubTranslation(mockApi);
      _stubEmptyDashboard(mockApi);

      when(
        () => mockApi.get<dynamic>(
          '/api/auth/me',
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/me'),
            statusCode: 200,
            data: const <String, dynamic>{
              'user': <String, dynamic>{
                'user_id': 'CIT-1',
                'full_name': 'Asha Patil',
                'email': 'asha@example.com',
                'mobile_number': '+919876543210',
                'role': 'citizen',
              },
            },
          ));

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/forgot-password',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/auth/forgot-password'),
            statusCode: 200,
            data: const <String, dynamic>{
              'message': 'Code sent',
              'dev_code': '839204',
            },
          ));

      var failNextUpdate = false;
      when(
        () => mockApi.put<dynamic>(
          '/api/auth/profile',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async {
        if (failNextUpdate) {
          throw const ApiException(message: 'Failed to update channel.');
        }
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/auth/profile'),
          statusCode: 200,
          data: const <String, dynamic>{
            'profile': <String, dynamic>{
              'user_id': 'CIT-1',
              'full_name': 'Asha Patil',
              'email': 'asha@example.com',
              'mobile_number': '+919876543210',
              'role': 'citizen',
            },
          },
        );
      });

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(storage),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);
      await container.read(authProvider.notifier).verifySession();

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: const Scaffold(body: ProfileScreen()),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(RefreshIndicator), findsOneWidget);
      expect(find.text('Citizen'), findsOneWidget);

      // 1. Reset password sheet hides dev_code and has confirm password + cooldown.
      final listScrollable = find.byType(Scrollable).first;
      final resetRow = find.text('Reset Password via Email');
      await tester.scrollUntilVisible(
        resetRow,
        200,
        scrollable: listScrollable,
      );
      await tester.pumpAndSettle();
      await tester.tap(resetRow);
      await tester.pumpAndSettle();

      await tester.tap(find.text('Send verification code'));
      await tester.pumpAndSettle();

      expect(find.textContaining('839204'), findsNothing);
      expect(find.text('Confirm new password'), findsOneWidget);
      expect(find.textContaining('Resend in'), findsOneWidget);

      // Dismiss reset sheet.
      Navigator.of(tester.element(find.text('Update password'))).pop();
      await tester.pumpAndSettle();

      // 2. Change email sheet exposes password visibility toggle.
      final changeEmailRow = find.text('Change Email');
      await tester.scrollUntilVisible(
        changeEmailRow,
        -150,
        scrollable: listScrollable,
      );
      await tester.pumpAndSettle();
      await tester.tap(changeEmailRow);
      await tester.pumpAndSettle();
      expect(find.byIcon(LucideIcons.eye), findsOneWidget);
      Navigator.of(tester.element(find.text('New email address'))).pop();
      await tester.pumpAndSettle();

      // 3. Edit profile sheet accepts +91 phone and shows "Profile updated" (not "Save changes").
      final editBtn = find.text('Edit Profile');
      await tester.scrollUntilVisible(
        editBtn,
        -250,
        scrollable: listScrollable,
      );
      await tester.pumpAndSettle();
      await tester.tap(editBtn);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save changes'));
      await tester.pumpAndSettle();
      expect(find.text('Profile updated'), findsOneWidget);

      // 4. toggleChannel error surfaces via SnackBar/banner.
      failNextUpdate = true;
      final updatesTab = find.text('Updates');
      await tester.scrollUntilVisible(
        updatesTab,
        150,
        scrollable: listScrollable,
      );
      await tester.pumpAndSettle();
      await tester.tap(updatesTab);
      await tester.pumpAndSettle();
      final switches = find.byType(Switch);
      await tester.scrollUntilVisible(
        switches.first,
        200,
        scrollable: listScrollable,
      );
      await tester.pumpAndSettle();
      await tester.tap(switches.first);
      await tester.pumpAndSettle();
      expect(find.text('Failed to update channel.'), findsWidgets);
    });
  });
}
