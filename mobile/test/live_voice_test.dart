import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/core/theme/app_tokens.dart';
import 'package:swag_citizen_mobile/features/chat/ai_agent_planning_card.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/draft_card_widget.dart';
import 'package:swag_citizen_mobile/features/chat/voice_3d_assistant_sheet.dart';
import 'package:swag_citizen_mobile/features/chat/voice_chat_screen.dart';
import 'package:swag_citizen_mobile/features/dashboard/dashboard_models.dart';

class _MockApiClient extends Mock implements ApiClient {}

class _TestChatNotifier extends ChatNotifier {
  @override
  ChatState build() {
    return ChatState(
      sessionId: 'SES-LIVE-TEST',
      speechLangCode: 'hi',
      autoSpeakReplies: true,
      messages: <ChatMessage>[
        ChatMessage(
          id: 'MSG-BOT-1',
          voiceReplyOnly: true,
          sender: ChatSender.bot,
          kind: ChatMessageKind.text,
          timestamp: DateTime(2026, 12, 5, 11, 0),
          text: 'मैंने आपकी शिकायत समझ ली है।',
          speakText: 'आपकी शिकायत दर्ज की जा रही है।',
          analysis: const LiveVoiceAnalysis(
            detectedLanguage: 'hi',
            transcript: 'मेरे घर के पास पानी नहीं आ रहा है',
            category: 'Water Supply',
            subcategory: 'No water supply',
            department: 'Water Supply Department',
            urgency: 'HIGH',
            location: 'Shivaji Nagar',
            confidence: 0.91,
            sttProvider: 'groq',
            model: 'openai/gpt-oss-120b',
          ),
        ),
      ],
    );
  }
}

class _Open3dTestChatNotifier extends ChatNotifier {
  @override
  ChatState build() {
    return const ChatState(
      sessionId: 'SES-3D-TEST',
      is3dAgentVisible: true,
    );
  }
}

class _ConfirmedTicketChatNotifier extends ChatNotifier {
  @override
  ChatState build() {
    const liveTicket = GrievanceTicket(
      ticketId: 'GRV-00801',
      status: 'RECEIVED',
      category: 'Water Supply',
      subcategory: 'Irregular water supply',
      department: 'Water Supply Department',
      urgency: 'HIGH',
      priorityBand: 'HIGH',
      description: 'No water supply in Bhokar Town for the last three days.',
      location: 'Bhokar Town, Bhokar',
      broadLocationTaluka: 'Bhokar',
      broadLocationLocality: 'Bhokar Town',
    );
    return ChatState(
      sessionId: 'SES-TKT-TEST',
      messages: <ChatMessage>[
        ChatMessage(
          id: 'MSG-TKT-1',
          sender: ChatSender.bot,
          kind: ChatMessageKind.ticket,
          timestamp: DateTime(2026, 12, 13, 10, 0),
          ticketId: 'GRV-00801',
          department: 'Water Supply Department',
          liveTicket: liveTicket,
        ),
      ],
    );
  }
}

void main() {
  setUpAll(() {
    GoogleFonts.config.allowRuntimeFetching = false;
    AppMotion.enableContinuousAnimations = false;
  });

  testWidgets(
      'VoiceChatScreen renders HI/MR/EN speech chips & live analysis pill cleanly at 390x844',
      (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          chatProvider.overrideWith(_TestChatNotifier.new),
        ],
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: const VoiceChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('मैंने आपकी शिकायत समझ ली है।', findRichText: true), findsOneWidget);
    expect(find.text('Live AI Voice Analysis'), findsOneWidget);
    expect(find.text('Department: Water Supply Department'), findsOneWidget);

    await tester.tap(find.byIcon(LucideIcons.slidersHorizontal));
    await tester.pumpAndSettle();
    expect(find.text('Auto'), findsOneWidget);
    expect(find.text('हिंदी'), findsWidgets);
    expect(find.text('मराठी'), findsWidgets);

    await tester.tap(find.text('मराठी').first);
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'DraftCardWidget localizes missing details instead of showing raw snake_case keys',
      (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    const draft = GrievanceDraft(
      draftId: 'DRF-20261205-0001',
      sessionId: 'SES-1',
      version: 1,
      status: 'COLLECTING',
      language: 'en',
      category: 'Roads and Footpaths',
      subcategory: 'Potholes',
      description: 'Road pothole issue',
      descriptionEn: 'Road pothole issue',
      location: '',
      urgency: DraftUrgency.medium,
      missingDetails: <String>['location', 'photo_optional'],
    );

    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: Scaffold(
            body: SingleChildScrollView(
              child: DraftCardWidget(
                draft: draft,
                strings: AppStrings.of(AppLanguage.en),
                onConfirm: () {},
                onModify: () {},
                onCancel: () {},
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Add Location'), findsOneWidget);
    expect(find.text('Photo (Optional)'), findsOneWidget);
    expect(find.text('photo_optional'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'Voice3dFloatingAgent uses 15%-reduced 158x198 default bottom-right size and drags anywhere',
      (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          chatProvider.overrideWith(_Open3dTestChatNotifier.new),
        ],
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: const VoiceChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final finder = find.byType(Voice3dFloatingAgent);
    expect(finder, findsOneWidget);

    final initialRect = tester.getRect(finder);
    expect(initialRect.width, closeTo(158, 0.5));
    expect(initialRect.height, closeTo(198, 0.5));
    // Default position sits on the right side above the bottom bar
    expect(initialRect.right, greaterThan(340));
    expect(initialRect.bottom, greaterThan(500));

    // Drag directly from the 3D robot stage toward top-left
    await tester.drag(finder, const Offset(-120, -220));
    await tester.pumpAndSettle();

    final movedRect = tester.getRect(finder);
    expect(movedRect.left, lessThan(initialRect.left - 80));
    expect(movedRect.top, lessThan(initialRect.top - 160));
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'AiAgentPlanningCard renders interactive timeline during generation and 8-field grievance report in chat',
      (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: Scaffold(
            body: SingleChildScrollView(
              child: AiAgentPlanningCard(
                isGenerating: true,
                speechLangCode: 'en',
                strings: AppStrings.of(AppLanguage.en),
                initiallyExpanded: true,
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('AI Agents are analyzing...'), findsOneWidget);
    expect(find.text('Extract issue, taluka & locality'), findsOneWidget);
    expect(find.text('intake_nlp_extractor'), findsOneWidget);
    expect(tester.takeException(), isNull);

    await tester.pumpWidget(
      ProviderScope(
        key: const ValueKey('report-scope'),
        overrides: [
          chatProvider.overrideWith(_ConfirmedTicketChatNotifier.new),
        ],
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: const VoiceChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Grievance registered'), findsOneWidget);
    expect(find.text('GRV-00801'), findsOneWidget);
    expect(find.text('No water supply in Bhokar Town for the last three days.'),
        findsOneWidget);
    expect(find.text('Water Supply · Irregular water supply'), findsOneWidget);
    expect(find.text('Bhokar'), findsOneWidget);
    expect(find.text('Bhokar Town'), findsOneWidget);
    expect(find.text('HIGH'), findsOneWidget);
    expect(find.text('Track status'), findsOneWidget);
    expect(find.text('View details'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'Voice3dFloatingAgent hides Listen/Stop buttons and streams live speech straight to /api/chat/message text',
      (tester) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final mockApi = _MockApiClient();
    registerFallbackValue(RequestOptions(path: '/'));
    when(
      () => mockApi.post<dynamic>(
        '/api/chat/intent',
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((_) async => Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/intent'),
          statusCode: 200,
          data: <String, dynamic>{
            'intent': 'query',
            'is_grievance': false,
            'language': 'en',
          },
        ));

    Map<String, dynamic>? sentChatPayload;
    when(
      () => mockApi.post<dynamic>(
        '/api/chat/message',
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((inv) async {
      sentChatPayload = inv.namedArguments[#data] as Map<String, dynamic>?;
      return Response<dynamic>(
        requestOptions: RequestOptions(path: '/api/chat/message'),
        statusCode: 200,
        data: <String, dynamic>{
          'session_id': 'SES-VOICE-TEXT',
          'intent': 'query',
          'reply': 'Your complaint status is IN_REVIEW.',
          'speak_text': 'Your complaint status is IN_REVIEW.',
        },
      );
    });

    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('com.voice2fix.civic/speech'),
      (call) async {
        switch (call.method) {
          case 'isAvailable':
          case 'startListening':
            return true;
          case 'stopListening':
            return '';
          default:
            return null;
        }
      },
    );
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('com.voice2fix.civic/speech_events'),
      (call) async => null,
    );
    addTearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
        const MethodChannel('com.voice2fix.civic/speech'),
        null,
      );
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
        const MethodChannel('com.voice2fix.civic/speech_events'),
        null,
      );
    });

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(mockApi),
        ],
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: const VoiceChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Tap mic button in composer bar -> opens 3D agent & starts listening cleanly
    await tester.tap(find.byIcon(LucideIcons.mic).last);
    await tester.pumpAndSettle();

    expect(find.byType(Voice3dFloatingAgent), findsOneWidget);
    expect(find.text('Listening...'), findsOneWidget);
    expect(find.text('Listen'), findsNothing);
    expect(find.text('Stop listening'), findsNothing);
    expect(find.byIcon(LucideIcons.micOff), findsNothing);
    expect(find.byKey(const ValueKey('composer_mic_active')), findsOneWidget);
    expect(find.byType(TextField), findsOneWidget);

    // Emit partial & final speech recognition events directly through EventChannel codec
    const codec = StandardMethodCodec();
    await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage(
      'com.voice2fix.civic/speech_events',
      codec.encodeSuccessEnvelope(<String, dynamic>{
        'type': 'partial',
        'text': 'Check my report',
      }),
      (_) {},
    );
    await tester.pump();
    expect(find.text('"Check my report"'), findsOneWidget);

    await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage(
      'com.voice2fix.civic/speech_events',
      codec.encodeSuccessEnvelope(<String, dynamic>{
        'type': 'final',
        'text': 'Check my report status',
      }),
      (_) {},
    );
    await tester.pump(const Duration(milliseconds: 2100));
    await tester.pumpAndSettle();

    expect(sentChatPayload?['text'], 'Check my report status');
    expect(sentChatPayload?['source_mode'], 'VOICE');
    expect(find.text('Check my report status'), findsOneWidget);
    expect(find.text('Your complaint status is IN_REVIEW.'), findsOneWidget);
    // Audio playback bubble (play icon) must never render for voice-to-text messages
    expect(find.byIcon(LucideIcons.play), findsNothing);
    expect(find.byIcon(LucideIcons.pause), findsNothing);

    // Text input remains available & active while 3D agent stays open
    await tester.enterText(find.byType(TextField), 'Follow up text query');
    await tester.pump();
    expect(find.byKey(const ValueKey('composer_send_btn')), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('composer_send_btn')));
    await tester.pumpAndSettle();
    expect(find.byType(Voice3dFloatingAgent), findsOneWidget);

    // Re-tapping connected composer mic closes the 3D agent cleanly
    await tester.tap(find.byKey(const ValueKey('composer_mic_active')));
    await tester.pumpAndSettle();
    expect(find.byType(Voice3dFloatingAgent), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'close3dAgentDock cancels in-flight voice /api/chat/message cleanly without error banner',
      (tester) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final mockApi = _MockApiClient();
    registerFallbackValue(RequestOptions(path: '/'));
    when(
      () => mockApi.post<dynamic>(
        '/api/chat/intent',
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((_) async => Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/intent'),
          statusCode: 200,
          data: <String, dynamic>{
            'intent': 'query',
            'is_grievance': false,
            'language': 'en',
          },
        ));

    CancelToken? capturedToken;
    when(
      () => mockApi.post<dynamic>(
        '/api/chat/message',
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((inv) async {
      capturedToken = inv.namedArguments[#cancelToken] as CancelToken?;
      if (capturedToken != null) {
        await capturedToken!.whenCancel;
      }
      throw const ApiException(
        message: 'Request cancelled.',
        isCancelled: true,
      );
    });

    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('com.voice2fix.civic/speech'),
      (call) async {
        switch (call.method) {
          case 'isAvailable':
          case 'startListening':
            return true;
          case 'stopListening':
            return '';
          default:
            return null;
        }
      },
    );
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('com.voice2fix.civic/speech_events'),
      (call) async => null,
    );
    addTearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
        const MethodChannel('com.voice2fix.civic/speech'),
        null,
      );
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
        const MethodChannel('com.voice2fix.civic/speech_events'),
        null,
      );
    });

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(mockApi),
        ],
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: const VoiceChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final container = ProviderScope.containerOf(
      tester.element(find.byType(VoiceChatScreen)),
    );

    await tester.tap(find.byIcon(LucideIcons.mic).last);
    await tester.pumpAndSettle();
    expect(find.byType(Voice3dFloatingAgent), findsOneWidget);

    const codec = StandardMethodCodec();
    await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage(
      'com.voice2fix.civic/speech_events',
      codec.encodeSuccessEnvelope(<String, dynamic>{
        'type': 'final',
        'text': 'Check my report status',
      }),
      (_) {},
    );
    await tester.pump(const Duration(milliseconds: 2100));
    await tester.pump(const Duration(milliseconds: 50));

    expect(capturedToken, isNotNull);
    expect(capturedToken!.isCancelled, isFalse);
    expect(container.read(chatProvider).isSending, isTrue);

    await tester.tap(find.byKey(const ValueKey('composer_mic_active')));
    await tester.pumpAndSettle();

    expect(capturedToken!.isCancelled, isTrue);
    expect(find.byType(Voice3dFloatingAgent), findsNothing);
    expect(container.read(chatProvider).isSending, isFalse);
    expect(container.read(chatProvider).errorBanner, isNull);
    expect(find.text('Request cancelled.'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'sendTextMessage preempts an in-flight turn and accepts the next command immediately',
      (tester) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final mockApi = _MockApiClient();
    registerFallbackValue(RequestOptions(path: '/'));
    when(
      () => mockApi.post<dynamic>(
        '/api/chat/intent',
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((_) async => Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/intent'),
          statusCode: 200,
          data: <String, dynamic>{
            'intent': 'query',
            'is_grievance': false,
            'language': 'en',
          },
        ));

    final tokens = <CancelToken?>[];
    var callNum = 0;
    when(
      () => mockApi.post<dynamic>(
        '/api/chat/message',
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((inv) async {
      callNum++;
      final token = inv.namedArguments[#cancelToken] as CancelToken?;
      tokens.add(token);
      if (callNum == 1 && token != null) {
        await token.whenCancel;
        throw const ApiException(
          message: 'Request cancelled.',
          isCancelled: true,
        );
      }
      return Response<dynamic>(
        requestOptions: RequestOptions(path: '/api/chat/message'),
        statusCode: 200,
        data: <String, dynamic>{
          'session_id': 'SES-PREEMPT',
          'intent': 'query',
          'reply': 'Here are your ticket details.',
          'speak_text': 'Here are your ticket details.',
        },
      );
    });

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(mockApi),
        ],
        child: MaterialApp(
          theme: AppTheme.light(AppLanguage.en),
          home: const VoiceChatScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final container = ProviderScope.containerOf(
      tester.element(find.byType(VoiceChatScreen)),
    );

    await tester.enterText(find.byType(TextField), 'show me my complete history');
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('composer_send_btn')));
    await tester.pump(const Duration(milliseconds: 50));

    expect(tokens.length, 1);
    expect(tokens.first!.isCancelled, isFalse);
    expect(container.read(chatProvider).isSending, isTrue);

    // Send a second command while the first is still in flight -> must preempt and succeed
    await tester.enterText(find.byType(TextField), 'show me in details');
    await tester.pump();
    expect(find.byKey(const ValueKey('composer_send_btn')), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('composer_send_btn')));
    await tester.pumpAndSettle();

    expect(tokens.length, 2);
    expect(tokens.first!.isCancelled, isTrue);
    expect(container.read(chatProvider).isSending, isFalse);
    expect(find.text('Thinking...'), findsNothing);
    expect(find.text('Here are your ticket details.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('looksLikeSelfEcho filters TTS speaker bleed without blocking real barge-in', () {
    const reply = 'You have five tickets. GRV 20261219 0005 is closed.';
    expect(ChatNotifier.looksLikeSelfEcho('five tickets is closed', reply), isTrue);
    expect(ChatNotifier.looksLikeSelfEcho('You have five tickets', reply), isTrue);
    expect(ChatNotifier.looksLikeSelfEcho('show me in details', reply), isFalse);
    expect(ChatNotifier.looksLikeSelfEcho('stop', reply), isFalse);
  });
}
