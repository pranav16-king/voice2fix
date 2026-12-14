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
import 'package:swag_citizen_mobile/app_router.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/i18n/locale_provider.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/core/theme/app_tokens.dart';
import 'package:swag_citizen_mobile/features/auth/auth_provider.dart';
import 'package:swag_citizen_mobile/features/auth/forgot_password_screen.dart';
import 'package:swag_citizen_mobile/features/auth/login_screen.dart';

class MockApiClient extends Mock implements ApiClient {}

void _stubEmptyDashboard(MockApiClient mockApi) {
  for (final path in const <String>['/api/citizen/dashboard', '/api/grievances']) {
    when(
      () => mockApi.get<dynamic>(
        path,
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((_) async {
      return Response<dynamic>(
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
      );
    });
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  GoogleFonts.config.allowRuntimeFetching = false;
  AppMotion.enableContinuousAnimations = false;

  setUp(() {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    FlutterSecureStorage.setMockInitialValues(<String, String>{});
  });

  group('Theme tokens & typography', () {
    test('light and dark color palettes match SKILL.md hex specs', () {
      expect(AppColors.light.background, const Color(0xFFF7F5EF));
      expect(AppColors.light.surface, const Color(0xFFFFFFFF));
      expect(AppColors.light.surfaceAlt, const Color(0xFFF1EEE7));
      expect(AppColors.light.border, const Color(0xFFE4E0D6));
      expect(AppColors.light.primary, const Color(0xFF3F63C8));
      expect(AppColors.light.primaryDark, const Color(0xFF2F4BA0));
      expect(AppColors.light.primaryLight, const Color(0xFFDCE6FB));
      expect(AppColors.light.secondary, const Color(0xFFF28A2E));
      expect(AppColors.light.textPrimary, const Color(0xFF1B1A1F));
      expect(AppColors.light.textSecondary, const Color(0xFF55535B));

      expect(AppColors.green.panelTint, const Color(0xFFEEF4EE));
      expect(AppColors.green.accent, const Color(0xFF2F9E6B));
      expect(AppColors.green.accentInk, const Color(0xFF1F6F4A));

      expect(AppColors.lavender.panelTint, const Color(0xFFF0EAF6));
      expect(AppColors.lavender.accent, const Color(0xFFB79CF2));
      expect(AppColors.lavender.accentInk, const Color(0xFF5A3E8E));
      expect(AppColors.lavender.onPrimary, const Color(0xFF1B1A1F));
    });

    test('Devanagari text theme applies +10% line-height over English', () {
      final enTheme = AppTheme.buildTextTheme(AppColors.light, AppLanguage.en);
      final mrTheme = AppTheme.buildTextTheme(AppColors.light, AppLanguage.mr);

      expect(enTheme.bodyLarge!.height, closeTo(22 / 15, 0.01));
      expect(mrTheme.bodyLarge!.height, closeTo((22 / 15) * 1.10, 0.01));
    });
  });

  group('TranslationService LRU cache', () {
    test('caches translations and evicts least recently used entries',
        () async {
      final mockApi = MockApiClient();
      var callCount = 0;

      when(
        () => mockApi.post<dynamic>(
          '/translate',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((invocation) async {
        callCount++;
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        final texts = (body['texts'] as List<dynamic>).cast<String>();
        final text = texts.first;
        expect(body['lang'], 'mr');
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/translate'),
          statusCode: 200,
          data: <String, dynamic>{
            'translated': <String>['MR:$text'],
            'translated_text': 'MR:$text',
          },
        );
      });

      final service = TranslationService(
        apiClient: mockApi,
        maxCacheEntries: 2,
      );

      expect(
          await service.translate('pothole', targetLang: 'mr'), 'MR:pothole');
      expect(
          await service.translate('pothole', targetLang: 'mr'), 'MR:pothole');
      expect(callCount, 1);

      expect(await service.translate('water', targetLang: 'mr'), 'MR:water');
      expect(callCount, 2);

      await service.translate('pothole', targetLang: 'mr');
      await service.translate('waste', targetLang: 'mr');
      expect(callCount, 3);

      await service.translate('pothole', targetLang: 'mr');
      expect(callCount, 3);
      await service.translate('water', targetLang: 'mr');
      expect(callCount, 4);
    });
  });

  group('Splash, Auth screens & validation', () {
    testWidgets('SplashScreen routes to /login when unauthenticated',
        (tester) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      when(
        () => mockApi.post<dynamic>(
          '/translate',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((invocation) async {
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        final texts = (body['texts'] as List<dynamic>).cast<String>();
        final target = body['lang']?.toString() ?? 'en';
        final translated = texts.map((s) {
          if (s == 'Sign in to continue') {
            return target == 'mr'
                ? 'पुढे जाण्यासाठी साइन इन करा'
                : 'आगे बढ़ने के लिए साइन इन करें';
          }
          return s;
        }).toList();
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/translate'),
          statusCode: 200,
          data: <String, dynamic>{'translated': translated},
        );
      });
      when(
        () => mockApi.post<dynamic>(
          '/set-language',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/set-language'),
            statusCode: 200,
            data: <String, dynamic>{'lang': 'mr'},
          ));

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: Consumer(
            builder: (context, ref, _) {
              final router = ref.watch(appRouterProvider);
              final lang = ref.watch(localeProvider);
              return MaterialApp.router(
                routerConfig: router,
                theme: AppTheme.light(lang),
                localizationsDelegates: GlobalMaterialLocalizations.delegates,
              );
            },
          ),
        ),
      );

      await tester.pump();
      expect(find.text('Initializing Agentic AI...'), findsOneWidget);

      await tester.pump(const Duration(milliseconds: 1600));
      await tester.pumpAndSettle();

      expect(find.text('Sign in to continue'), findsOneWidget);
    });

    testWidgets(
        'SplashScreen validates JWT via /api/auth/me and routes to /app',
        (tester) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      FlutterSecureStorage.setMockInitialValues(<String, String>{
        'voice2fix_jwt_token': 'valid-jwt-token',
      });
      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      when(
        () => mockApi.post<dynamic>(
          '/translate',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((invocation) async {
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        final texts = (body['texts'] as List<dynamic>).cast<String>();
        final target = body['lang']?.toString() ?? 'en';
        final translated = texts.map((s) {
          if (s == 'Sign in to continue') {
            return target == 'mr'
                ? 'पुढे जाण्यासाठी साइन इन करा'
                : 'आगे बढ़ने के लिए साइन इन करें';
          }
          return s;
        }).toList();
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/translate'),
          statusCode: 200,
          data: <String, dynamic>{'translated': translated},
        );
      });
      when(
        () => mockApi.post<dynamic>(
          '/set-language',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/set-language'),
            statusCode: 200,
            data: <String, dynamic>{'lang': 'mr'},
          ));
      _stubEmptyDashboard(mockApi);

      when(
        () => mockApi.get<dynamic>(
          '/api/auth/me',
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async {
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/auth/me'),
          statusCode: 200,
          data: <String, dynamic>{
            'user': <String, dynamic>{
              'user_id': 'USR-101',
              'full_name': 'Aarav Deshmukh',
              'email': 'aarav@example.com',
              'mobile_number': '+919876543210',
              'preferred_language': 'en',
            },
          },
        );
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: Consumer(
            builder: (context, ref, _) {
              final router = ref.watch(appRouterProvider);
              final lang = ref.watch(localeProvider);
              return MaterialApp.router(
                routerConfig: router,
                theme: AppTheme.light(lang),
                localizationsDelegates: GlobalMaterialLocalizations.delegates,
              );
            },
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 1600));
      await tester.pumpAndSettle();

      expect(find.byIcon(LucideIcons.activity), findsOneWidget);
      expect(find.byIcon(LucideIcons.clipboardList), findsOneWidget);
      expect(find.byIcon(LucideIcons.messageCircle), findsOneWidget);
      expect(find.byIcon(LucideIcons.user), findsOneWidget);
      await tester.tap(find.byIcon(LucideIcons.user));
      await tester.pumpAndSettle();
      expect(find.text('Aarav Deshmukh'), findsOneWidget);
    });

    testWidgets(
        'LoginScreen switches language immediately between MR / EN / HI',
        (tester) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      when(
        () => mockApi.post<dynamic>(
          '/translate',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((invocation) async {
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        final texts = (body['texts'] as List<dynamic>).cast<String>();
        final target = body['lang']?.toString() ?? 'en';
        final translated = texts.map((s) {
          if (s == 'Sign in to continue') {
            return target == 'mr'
                ? 'पुढे जाण्यासाठी साइन इन करा'
                : 'आगे बढ़ने के लिए साइन इन करें';
          }
          return s;
        }).toList();
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/translate'),
          statusCode: 200,
          data: <String, dynamic>{'translated': translated},
        );
      });
      when(
        () => mockApi.post<dynamic>(
          '/set-language',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/set-language'),
            statusCode: 200,
            data: <String, dynamic>{'lang': 'mr'},
          ));

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: Consumer(
            builder: (context, ref, _) {
              final lang = ref.watch(localeProvider);
              return MaterialApp(
                theme: AppTheme.light(lang),
                locale: ref.read(localeProvider.notifier).flutterLocale,
                supportedLocales: const [
                  Locale('en', 'US'),
                  Locale('mr', 'IN'),
                  Locale('hi', 'IN'),
                ],
                localizationsDelegates: GlobalMaterialLocalizations.delegates,
                home: const LoginScreen(),
              );
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Sign in to continue'), findsOneWidget);

      final marathiBtn = find.text('मराठी');
      await tester.ensureVisible(marathiBtn);
      await tester.tap(marathiBtn);
      await tester.pump();
      await tester.pumpAndSettle();
      expect(find.text('पुढे जाण्यासाठी साइन इन करा'), findsOneWidget);

      final hindiBtn = find.text('हिंदी');
      await tester.ensureVisible(hindiBtn);
      await tester.tap(hindiBtn);
      await tester.pump();
      await tester.pumpAndSettle();
      expect(find.text('आगे बढ़ने के लिए साइन इन करें'), findsOneWidget);
    });

    testWidgets(
        'RegisterScreen enforces 4 mandatory fields + confirm + terms and navigates to /app on success',
        (tester) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      when(
        () => mockApi.post<dynamic>(
          '/translate',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((invocation) async {
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        final texts = (body['texts'] as List<dynamic>).cast<String>();
        final target = body['lang']?.toString() ?? 'en';
        final translated = texts.map((s) {
          if (s == 'Sign in to continue') {
            return target == 'mr'
                ? 'पुढे जाण्यासाठी साइन इन करा'
                : 'आगे बढ़ने के लिए साइन इन करें';
          }
          return s;
        }).toList();
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/translate'),
          statusCode: 200,
          data: <String, dynamic>{'translated': translated},
        );
      });
      when(
        () => mockApi.post<dynamic>(
          '/set-language',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/set-language'),
            statusCode: 200,
            data: <String, dynamic>{'lang': 'mr'},
          ));
      _stubEmptyDashboard(mockApi);

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/register',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async {
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/auth/register'),
          statusCode: 201,
          data: <String, dynamic>{
            'access_token': 'jwt-demo-token',
            'user': <String, dynamic>{
              'user_id': 'usr_1',
              'full_name': 'Priya Kulkarni',
              'email': 'priya@example.com',
              'mobile_number': '9876543210',
              'preferred_language': 'en',
            },
          },
        );
      });

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          apiClientProvider.overrideWithValue(mockApi),
        ],
      );
      addTearDown(container.dispose);

      await container.read(authProvider.notifier).verifySession();

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: Consumer(
            builder: (context, ref, _) {
              final router = ref.watch(appRouterProvider);
              final lang = ref.watch(localeProvider);
              return MaterialApp.router(
                routerConfig: router,
                theme: AppTheme.light(lang),
                localizationsDelegates: GlobalMaterialLocalizations.delegates,
              );
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      container.read(appRouterProvider).go('/register');
      await tester.pumpAndSettle();

      final submitButton = find.widgetWithText(InkWell, 'Create account');
      await tester.ensureVisible(submitButton);
      await tester.tap(submitButton);
      await tester.pumpAndSettle();

      expect(find.text('Full name is required'), findsOneWidget);
      expect(find.text('Mobile number is required'), findsOneWidget);
      expect(find.text('Email address is required'), findsOneWidget);
      expect(find.text('Password is required'), findsOneWidget);
      expect(
        find.text(
            'Accept the Terms & Conditions and Privacy Policy to continue'),
        findsOneWidget,
      );

      final fields = find.byType(TextField);
      await tester.enterText(fields.at(0), 'Priya Kulkarni');
      await tester.enterText(fields.at(1), '9876543210');
      await tester.enterText(fields.at(2), 'priya@example.com');
      await tester.enterText(fields.at(3), 'Password123');
      await tester.enterText(fields.at(4), 'Password123');

      final checkbox = find.byType(Checkbox);
      await tester.ensureVisible(checkbox);
      await tester.tap(checkbox);
      await tester.pumpAndSettle();

      await tester.ensureVisible(submitButton);
      await tester.tap(submitButton);
      await tester.pumpAndSettle();

      expect(find.byIcon(LucideIcons.activity), findsOneWidget);
      expect(find.byIcon(LucideIcons.clipboardList), findsOneWidget);
      expect(find.byIcon(LucideIcons.messageCircle), findsOneWidget);
      expect(find.byIcon(LucideIcons.user), findsOneWidget);
      await tester.tap(find.byIcon(LucideIcons.user));
      await tester.pumpAndSettle();
      expect(find.text('Priya Kulkarni'), findsOneWidget);
    });

    testWidgets('ForgotPasswordScreen completes Step 1 and Step 2 reset',
        (tester) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final mockApi = MockApiClient();
      when(
        () => mockApi.post<dynamic>(
          '/translate',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((invocation) async {
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        final texts = (body['texts'] as List<dynamic>).cast<String>();
        final target = body['lang']?.toString() ?? 'en';
        final translated = texts.map((s) {
          if (s == 'Sign in to continue') {
            return target == 'mr'
                ? 'पुढे जाण्यासाठी साइन इन करा'
                : 'आगे बढ़ने के लिए साइन इन करें';
          }
          return s;
        }).toList();
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/translate'),
          statusCode: 200,
          data: <String, dynamic>{'translated': translated},
        );
      });
      when(
        () => mockApi.post<dynamic>(
          '/set-language',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/set-language'),
            statusCode: 200,
            data: <String, dynamic>{'lang': 'mr'},
          ));

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/forgot-password',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async {
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/auth/forgot-password'),
          statusCode: 200,
          data: <String, dynamic>{'message': 'Code sent'},
        );
      });

      when(
        () => mockApi.post<dynamic>(
          '/api/auth/reset-password',
          data: any(named: 'data'),
          options: any(named: 'options'),
        ),
      ).thenAnswer((_) async {
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/auth/reset-password'),
          statusCode: 200,
          data: <String, dynamic>{'message': 'Password reset successful'},
        );
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
          ],
          child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: const ForgotPasswordScreen(initialEmail: 'priya@example.com'),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('Send verification code'));
      await tester.pumpAndSettle();

      expect(find.text('Verification code'), findsOneWidget);

      final fields = find.byType(TextField);
      await tester.enterText(fields.at(0), '482910');
      await tester.enterText(fields.at(1), 'NewPass123');
      await tester.enterText(fields.at(2), 'NewPass123');

      final updateBtn = find.text('Update password');
      await tester.ensureVisible(updateBtn);
      await tester.tap(updateBtn);
      await tester.pumpAndSettle();

      expect(find.text('Password updated'), findsOneWidget);
    });
  });
}
