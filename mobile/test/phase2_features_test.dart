import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/i18n/locale_provider.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/notifications/notification_service.dart';
import 'package:swag_citizen_mobile/core/storage/session_storage.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/features/auth/auth_provider.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/draft_card_widget.dart';
import 'package:swag_citizen_mobile/features/chat/modify_draft_screen.dart';
import 'package:swag_citizen_mobile/features/complaint/complaint_detail_screen.dart';
import 'package:swag_citizen_mobile/features/dashboard/dashboard_provider.dart';
import 'package:swag_citizen_mobile/features/profile/profile_screen.dart';
import 'package:swag_citizen_mobile/features/shell/main_shell_screen.dart';

class _MockApiClient extends Mock implements ApiClient {}

class _TestAuthNotifier extends AuthNotifier {
  _TestAuthNotifier(this._initialState);
  final AuthState _initialState;

  @override
  AuthState build() => _initialState;
}

class _TestChatNotifier extends ChatNotifier {
  _TestChatNotifier(this._initialState);
  final ChatState _initialState;

  @override
  ChatState build() => _initialState;
}

AuthState _authenticatedCitizenState() {
  return const AuthState(
    status: AuthStatus.authenticated,
    token: 'jwt-citizen-token',
    user: UserProfile(
      id: 'USR-001',
      fullName: 'Priya Deshmukh',
      email: 'priya@example.com',
      mobileNumber: '+919876543210',
      preferredLanguage: 'en',
      pseudonym: 'CIT-9A2F',
      emailVerified: true,
      ward: 'Ward 4 · Vishnupuri',
    ),
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  GoogleFonts.config.allowRuntimeFetching = false;

  setUp(() {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    FlutterSecureStorage.setMockInitialValues(<String, String>{
      'voice2fix_jwt_token': 'jwt-citizen-token',
    });
  });

  group('Phase 2 Mobile Shell & Tab Navigation', () {
    testWidgets(
      'MainShellScreen opens on centre Voice Chat tab by default & switches lazily',
      (tester) async {
        tester.view.physicalSize = const Size(390, 844);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);

        final prefs = await SharedPreferences.getInstance();
        final mockApi = _MockApiClient();

        when(
          () => mockApi.get<dynamic>(
            '/api/citizen/dashboard',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer((_) async {
          return Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/citizen/dashboard'),
            statusCode: 200,
            data: <String, dynamic>{
              'counts': <String, dynamic>{
                'total': 4,
                'pending': 1,
                'in_progress': 2,
                'resolved': 1,
                'severe': 1,
              },
              'tickets': <Map<String, dynamic>>[
                <String, dynamic>{
                  'ticket_id': 'GRV-20261205-0001',
                  'status': 'IN_PROGRESS',
                  'category': 'Roads & Potholes',
                  'urgency': 'HIGH',
                  'summary_en': 'Deep pothole near Vishnupuri Gate 4',
                  'location': 'Vishnupuri Gate 4',
                  'created_at': '2026-12-02T10:30:00Z',
                },
              ],
            },
          );
        });

        when(
          () => mockApi.get<dynamic>(
            '/api/grievances',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer((_) async {
          return Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/grievances'),
            statusCode: 200,
            data: <String, dynamic>{
              'grievances': <Map<String, dynamic>>[
                <String, dynamic>{
                  'ticket_id': 'GRV-20261205-0001',
                  'status': 'IN_PROGRESS',
                  'category': 'Roads & Potholes',
                  'urgency': 'HIGH',
                  'summary_en': 'Deep pothole near Vishnupuri Gate 4',
                  'location': 'Vishnupuri Gate 4',
                  'created_at': '2026-12-02T10:30:00Z',
                },
              ],
            },
          );
        });

        await tester.pumpWidget(
          ProviderScope(
            overrides: [
              sharedPreferencesProvider.overrideWithValue(prefs),
              apiClientProvider.overrideWithValue(mockApi),
              authProvider.overrideWith(
                () => _TestAuthNotifier(_authenticatedCitizenState()),
              ),
            ],
            child: Consumer(
              builder: (context, ref, _) {
                final lang = ref.watch(localeProvider);
                return MaterialApp(
                  theme: AppTheme.light(lang),
                  localizationsDelegates: GlobalMaterialLocalizations.delegates,
                  home: const MainShellScreen(),
                );
              },
            ),
          ),
        );

        await tester.pumpAndSettle();

        // Voice Report is active by default (index 1)
        expect(find.text('AI Civic Intake Assistant'), findsOneWidget);
        expect(find.text('Dashboard'), findsOneWidget);
        expect(find.text('Speak'), findsOneWidget);
        expect(find.text('Profile'), findsOneWidget);

        // Tap Dashboard tab -> renders 3 stat cards, blue/orange hero cards, Discover & Learn, Recent Complaints
        await tester.tap(find.text('Dashboard'));
        await tester.pumpAndSettle();
        expect(find.text('Reports Filed'), findsOneWidget);
        expect(find.text('Under Review'), findsOneWidget);
        expect(find.text('File New Report'), findsOneWidget);
        expect(find.text('Track Existing Reports'), findsOneWidget);
        expect(find.text('Discover & Learn'), findsOneWidget);
        expect(find.text('Draft Reports'), findsOneWidget);
        expect(find.text('Information Reporting'), findsOneWidget);
        expect(find.text('Grievance Guidelines'), findsOneWidget);
        expect(find.text('Recent Complaints'), findsOneWidget);
        expect(find.text('View All'), findsWidgets);
        expect(find.text('GRV-20261205-0001'), findsOneWidget);
        expect(find.textContaining('2 Dec 2026'), findsOneWidget);

        // Tap 'File New Report' -> returns back to Voice Report tab
        await tester.tap(find.text('File New Report'));
        await tester.pumpAndSettle();
        expect(find.text('AI Civic Intake Assistant'), findsOneWidget);
      },
    );
  });

  group('Phase 2 Draft Card & Modify Draft', () {
    testWidgets('DraftCardWidget & ModifyDraftScreen render cleanly', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final mockApi = _MockApiClient();

      const draft = GrievanceDraft(
        draftId: 'DRF-20261205-0042',
        sessionId: 'SES-1',
        version: 2,
        status: 'DRAFT_READY',
        category: 'Roads & Potholes',
        subcategory: 'Deep pothole',
        location: 'Vishnupuri Gate 4',
        urgency: DraftUrgency.high,
        description: 'खूप खोल खड्डे आहेत.',
        descriptionEn: 'Very deep potholes near Vishnupuri Gate 4.',
        language: 'mr',
        confidence: 0.91,
        changedFields: <String>['location'],
        versions: <DraftVersionEntry>[
          DraftVersionEntry(
            version: 1,
            changeSource: 'CHAT',
            summary: 'Initial draft created',
            changedFields: <String>[],
          ),
          DraftVersionEntry(
            version: 2,
            changeSource: 'PATCH',
            summary: 'Updated location to Gate 4',
            changedFields: <String>['location'],
          ),
        ],
      );

      when(
        () => mockApi.get<dynamic>(
          '/api/drafts/DRF-20261205-0042',
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((_) async {
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/drafts/DRF-20261205-0042'),
          statusCode: 200,
          data: <String, dynamic>{
            'draft': <String, dynamic>{
              'draft_id': draft.draftId,
              'version': draft.version,
              'category': draft.category,
              'location': draft.location,
              'urgency': 'HIGH',
              'description': draft.description,
              'description_en': draft.descriptionEn,
              'language': draft.language,
              'confidence': draft.confidence,
            },
          },
        );
      });

      var confirmTapped = false;

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
            authProvider.overrideWith(
              () => _TestAuthNotifier(_authenticatedCitizenState()),
            ),
            chatProvider.overrideWith(
              () => _TestChatNotifier(
                const ChatState(sessionId: 'SES-1', activeDraft: draft),
              ),
            ),
          ],
          child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: Scaffold(
              body: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    DraftCardWidget(
                      draft: draft,
                      strings: AppStrings.of(AppLanguage.en),
                      onConfirm: () => confirmTapped = true,
                      onModify: () {},
                      onCancel: () {},
                    ),
                    const SizedBox(height: 16),
                    SizedBox(
                      height: 600,
                      child: ModifyDraftScreen(
                        draftId: draft.draftId,
                        initialDraft: draft,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pumpAndSettle();

      expect(find.textContaining('DRF-20261205-0042'), findsWidgets);
      expect(find.text('Confirm & Submit'), findsOneWidget);
      await tester.tap(find.text('Confirm & Submit'));
      await tester.pump();
      expect(confirmTapped, isTrue);

      // Modify Draft segmented toggle & version history
      expect(find.text('Chat (Voice/Text)'), findsOneWidget);
      expect(find.text('Edit Manually'), findsOneWidget);
      await tester.tap(find.text('Edit Manually'));
      await tester.pumpAndSettle();
      expect(find.text('Confirm Update'), findsOneWidget);
      expect(find.text('AI Polish'), findsOneWidget);
    });
  });

  group('Phase 2 Profile Security & Dynamic Translation Switch', () {
    testWidgets('ProfileScreen exposes Change Email, Reset Password & Language switch',
        (tester) async {
      tester.view.physicalSize = const Size(412, 915);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final mockApi = _MockApiClient();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
            authProvider.overrideWith(
              () => _TestAuthNotifier(_authenticatedCitizenState()),
            ),
          ],
          child: Consumer(
            builder: (context, ref, _) {
              final lang = ref.watch(localeProvider);
              return MaterialApp(
                theme: AppTheme.light(lang),
                localizationsDelegates: GlobalMaterialLocalizations.delegates,
                home: const Scaffold(body: ProfileScreen()),
              );
            },
          ),
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('Priya Deshmukh'), findsOneWidget);
      expect(find.text('Change Email'), findsOneWidget);
      expect(find.text('Reset Password via Email'), findsOneWidget);

      await tester.tap(find.text('Change Email'));
      await tester.pumpAndSettle();
      expect(find.text('New email address'), findsOneWidget);
      expect(find.text('Current password'), findsOneWidget);

      // Dismiss sheet cleanly and switch language to Marathi
      Navigator.of(tester.element(find.text('New email address'))).pop();
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.text('मराठी'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('मराठी'));
      await tester.pumpAndSettle();
      expect(find.text('प्रोफाइल'), findsOneWidget);
    });
  });

  group('Phase 2 Complaint Detail, Audit Badges & Dispute Flow', () {
    testWidgets(
      'ComplaintDetailScreen shows AI_SYSTEM vs HUMAN badges & submits Dispute',
      (tester) async {
        tester.view.physicalSize = const Size(412, 915);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);

        final prefs = await SharedPreferences.getInstance();
        final mockApi = _MockApiClient();

        when(
          () => mockApi.get<dynamic>(
            '/api/grievances/GRV-20261205-0001',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer((_) async {
          return Response<dynamic>(
            requestOptions: RequestOptions(
              path: '/api/grievances/GRV-20261205-0001',
            ),
            statusCode: 200,
            data: <String, dynamic>{
              'ticket': <String, dynamic>{
                'ticket_id': 'GRV-20261205-0001',
                'status': 'RESOLVED_PENDING_CITIZEN',
                'category': 'Roads & Potholes',
                'department': 'Public Works Department',
                'urgency': 'HIGH',
                'summary_en': 'Deep pothole near Vishnupuri Gate 4',
                'location': 'Vishnupuri Gate 4',
                'resolution_text': 'Filled with hot asphalt mix.',
              },
            },
          );
        });

        when(
          () => mockApi.get<dynamic>(
            '/api/grievances/GRV-20261205-0001/timeline',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer((_) async {
          return Response<dynamic>(
            requestOptions: RequestOptions(
              path: '/api/grievances/GRV-20261205-0001/timeline',
            ),
            statusCode: 200,
            data: <String, dynamic>{
              'timeline': <Map<String, dynamic>>[
                <String, dynamic>{
                  'event_id': 'EVT-1',
                  'event_type': 'POLICY_EVALUATED',
                  'actor': 'AI_SYSTEM',
                  'model': 'policy-guard-v1',
                  'confidence': 0.94,
                  'rule_applied': 'R-05',
                  'reasoning': 'Confidence above threshold; auto-routed to PWD.',
                },
                <String, dynamic>{
                  'event_id': 'EVT-2',
                  'event_type': 'WORKORDER_RESOLVED',
                  'actor': 'DEPARTMENT',
                  'reasoning': 'PWD crew patched the road.',
                },
              ],
            },
          );
        });

        when(
          () => mockApi.post<dynamic>(
            '/api/grievances/GRV-20261205-0001/dispute',
            data: any(named: 'data'),
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer((_) async {
          return Response<dynamic>(
            requestOptions: RequestOptions(
              path: '/api/grievances/GRV-20261205-0001/dispute',
            ),
            statusCode: 200,
            data: <String, dynamic>{
              'ok': true,
              'ticket': <String, dynamic>{
                'ticket_id': 'GRV-20261205-0001',
                'status': 'REOPENED',
                'was_disputed': true,
                'reopen_count': 1,
                'category': 'Roads & Potholes',
                'summary_en': 'Deep pothole near Vishnupuri Gate 4',
              },
            },
          );
        });

        await tester.pumpWidget(
          ProviderScope(
            overrides: [
              sharedPreferencesProvider.overrideWithValue(prefs),
              apiClientProvider.overrideWithValue(mockApi),
              authProvider.overrideWith(
                () => _TestAuthNotifier(_authenticatedCitizenState()),
              ),
            ],
            child: MaterialApp(
              theme: AppTheme.light(AppLanguage.en),
              localizationsDelegates: GlobalMaterialLocalizations.delegates,
              home: const ComplaintDetailScreen(
                ticketId: 'GRV-20261205-0001',
              ),
            ),
          ),
        );

        await tester.pumpAndSettle();

        expect(find.text('AI_SYSTEM'), findsOneWidget);
        expect(find.text('DEPARTMENT'), findsOneWidget);
        expect(find.text('0.94'), findsOneWidget);

        await tester.tap(find.text('Dispute Resolution'));
        await tester.pumpAndSettle();

        expect(find.text('Dispute & Reopen Grievance'), findsOneWidget);
        await tester.enterText(
          find.byType(TextField).last,
          'Road patch came off again',
        );
        await tester.tap(find.text('Submit Dispute & Reopen'));
        await tester.pumpAndSettle();

        verify(
          () => mockApi.post<dynamic>(
            '/api/grievances/GRV-20261205-0001/dispute',
            data: <String, dynamic>{'reason': 'Road patch came off again'},
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).called(1);
      },
    );
  });

  group('Phase 2 SSE & Local Notification Bridge', () {
    testWidgets(
      'CitizenRealtimeNotifier processes SSE events into unread in-app & Profile Updates',
      (tester) async {
        tester.view.physicalSize = const Size(412, 915);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);

        final prefs = await SharedPreferences.getInstance();
        final mockApi = _MockApiClient();
        final sseController = StreamController<List<int>>();
        addTearDown(sseController.close);

        when(
          () => mockApi.get<dynamic>(
            '/api/citizen/dashboard',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer(
          (_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/citizen/dashboard'),
            statusCode: 200,
            data: const <String, dynamic>{
              'counts': <String, dynamic>{'total_tickets': 0},
              'tickets': <dynamic>[],
              'notifications': <dynamic>[],
            },
          ),
        );

        when(
          () => mockApi.get<dynamic>(
            '/api/grievances',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer(
          (_) async => Response<dynamic>(
            requestOptions: RequestOptions(path: '/api/grievances'),
            statusCode: 200,
            data: const <String, dynamic>{'grievances': <dynamic>[]},
          ),
        );

        when(
          () => mockApi.get<ResponseBody>(
            '/api/stream/citizen/USR-001',
            queryParameters: any(named: 'queryParameters'),
            options: any(named: 'options'),
            cancelToken: any(named: 'cancelToken'),
          ),
        ).thenAnswer((_) async {
          return Response<ResponseBody>(
            requestOptions: RequestOptions(path: '/api/stream/citizen/USR-001'),
            statusCode: 200,
            data: ResponseBody(
              sseController.stream.map(Uint8List.fromList),
              200,
            ),
          );
        });

        await tester.pumpWidget(
          ProviderScope(
            overrides: [
              sharedPreferencesProvider.overrideWithValue(prefs),
              apiClientProvider.overrideWithValue(mockApi),
              authProvider.overrideWith(
                () => _TestAuthNotifier(_authenticatedCitizenState()),
              ),
            ],
            child: MaterialApp(
              theme: AppTheme.light(AppLanguage.en),
              localizationsDelegates: GlobalMaterialLocalizations.delegates,
              home: const MainShellScreen(),
            ),
          ),
        );
        await tester.pumpAndSettle();

        final container = ProviderScope.containerOf(
          tester.element(find.byType(MainShellScreen)),
        );

        final ssePayload = jsonEncode(<String, dynamic>{
          'event_id': 'SSE-EVT-101',
          'event_type': 'ticket.resolved',
          'ticket_id': 'GRV-20261205-0001',
          'message': 'PWD crew fixed pothole at Gate 4.',
        });
        sseController.add(utf8.encode('data: $ssePayload\n\n'));
        await tester.pumpAndSettle();

        expect(container.read(citizenRealtimeProvider), isTrue);
        expect(
          container
              .read(dashboardProvider)
              .notifications
              .any((n) => n.id == 'SSE-EVT-101' && n.unread),
          isTrue,
        );

        await tester.tap(find.text('Profile'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Updates'));
        await tester.pumpAndSettle();

        expect(find.text('Live stream'), findsOneWidget);
        expect(find.text('PWD crew fixed pothole at Gate 4.'), findsOneWidget);
      },
    );
  });
}
