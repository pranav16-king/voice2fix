import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/draft_card_widget.dart';
import 'package:swag_citizen_mobile/features/chat/voice_chat_screen.dart';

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

void main() {
  setUpAll(() {
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  testWidgets('VoiceChatScreen renders HI/MR/EN speech chips & live analysis pill cleanly at 390x844', (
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

    expect(find.text('Auto'), findsOneWidget);
    expect(find.text('हिंदी'), findsOneWidget);
    expect(find.text('मराठी'), findsOneWidget);
    expect(find.text('Live AI Voice Analysis'), findsOneWidget);
    expect(find.text('Department: Water Supply Department'), findsOneWidget);

    await tester.tap(find.text('मराठी'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
  });

  testWidgets('DraftCardWidget localizes missing details instead of showing raw snake_case keys', (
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
}
