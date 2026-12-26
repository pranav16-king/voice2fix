import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';

void main() {
  group('Voice echo protection', () {
    const aiReply =
        'I understood your complaint under Electricity, routed to Electricity Distribution Department with High urgency. Where is the issue? Say or type the locality and taluka, or use current location on the draft if you are there. Note: This concern will be handled confidentially by an authorised human officer.';

    test('detects pure and noisy assistant self-echo', () {
      expect(
        ChatNotifier.looksLikeSelfEcho(
          'routed to Electricity Distribution Department with High urgency',
          aiReply,
        ),
        isTrue,
      );
      expect(
        ChatNotifier.looksLikeSelfEcho(
          'I understood your complaint Industries routed to Electricity Distribution department with higherency',
          aiReply,
        ),
        isTrue,
      );
    });

    test('strips leaked assistant speech and preserves trailing citizen location', () {
      const mixed =
          'I understood your complaint routed to Electricity Distribution Department with high urgency note this concern will be handled confidentially by an authorised human officer Buldhana near Chitrapat Nagar';
      final cleaned = ChatNotifier.stripSelfEcho(mixed, aiReply);
      expect(cleaned.toLowerCase(), contains('buldhana'));
      expect(cleaned.toLowerCase(), contains('chitrapat nagar'));
      expect(cleaned.toLowerCase(), isNot(contains('electricity distribution')));
      expect(cleaned.toLowerCase(), isNot(contains('authorised human officer')));
    });

    test('does not strip genuine short citizen reply', () {
      expect(ChatNotifier.stripSelfEcho('CIDCO, Nanded', aiReply), 'CIDCO, Nanded');
      expect(ChatNotifier.looksLikeSelfEcho('CIDCO, Nanded', aiReply), isFalse);
    });

    test('blocks echoed submit grievance command and honors interruption lock', () {
      const promptWithSubmit =
          'Draft is ready for your review. Please say Submit grievance to confirm or Cancel draft.';
      expect(
        ChatNotifier.isEchoedDraftCommand('submit grievance', promptWithSubmit),
        isTrue,
      );
      expect(
        ChatNotifier.filterEchoTranscript(
          'submit grievance',
          promptWithSubmit,
          isSpeaking: true,
          allowInterruptions: true,
        ),
        isEmpty,
      );
      expect(
        ChatNotifier.filterEchoTranscript(
          'CIDCO Nanded',
          promptWithSubmit,
          isSpeaking: true,
          allowInterruptions: false,
        ),
        isEmpty,
      );
      expect(
        ChatNotifier.filterEchoTranscript(
          'CIDCO Nanded',
          promptWithSubmit,
          isSpeaking: true,
          allowInterruptions: true,
        ),
        'CIDCO Nanded',
      );
      expect(
        ChatNotifier.isEchoedDraftCommand('submit grievance', 'How can I help you today?'),
        isFalse,
      );
    });

    test('rejects stale response generation IDs after interruption', () {
      expect(ChatNotifier.isStaleResponseGeneration(1, 2), isTrue);
      expect(ChatNotifier.isStaleResponseGeneration(2, 2), isFalse);
    });

    test('recognizes stop commands, acknowledgements, and explicit language switches', () {
      expect(ChatNotifier.isStopSpeakingCommand('Stop speaking, माझं आधी ऐक.'), isTrue);
      expect(ChatNotifier.isStopSpeakingCommand('थांब'), isTrue);
      expect(ChatNotifier.isStopSpeakingCommand('Water pipe is leaking in CIDCO'), isFalse);

      expect(ChatNotifier.isShortAcknowledgement('हं'), isTrue);
      expect(ChatNotifier.isShortAcknowledgement('hmm'), isTrue);
      expect(ChatNotifier.isShortAcknowledgement('yes submit'), isFalse);

      expect(
        ChatNotifier.detectExplicitResponseLanguageCommand('मला मराठीत answer दे, English नको.'),
        'mr',
      );
      expect(
        ChatNotifier.detectExplicitResponseLanguageCommand('माझ्याशी इंग्रजीत बोला.'),
        'en',
      );
      expect(
        ChatNotifier.detectExplicitResponseLanguageCommand('अब मराठी में जवाब दो।'),
        'mr',
      );
      expect(
        ChatNotifier.detectExplicitResponseLanguageCommand('अब से English में बात करो।'),
        'en',
      );
      expect(
        ChatNotifier.detectExplicitResponseLanguageCommand('Show my grievance history'),
        isNull,
      );
    });
  });

  group('GrievanceDraft memory & readiness fields', () {
    test('parses district, landmark, conversation_state, and can_submit', () {
      final draft = GrievanceDraft.fromJson(const <String, dynamic>{
        'draft_id': 'DRF-1',
        'session_id': 'SES-1',
        'version': 3,
        'status': 'DRAFT_READY',
        'language': 'en',
        'category_id': 'C003',
        'category': 'Water Supply',
        'subcategory': 'Pipeline leakage',
        'department': 'Water Supply Department',
        'description': 'Pipeline leaking near government school in CIDCO.',
        'location': 'Near government school, CIDCO, Nanded',
        'district': 'Nanded',
        'landmark': 'government school',
        'broad_location_taluka': 'Nanded',
        'broad_location_locality': 'CIDCO',
        'conversation_state': 'AWAITING_CITIZEN_CONFIRMATION',
        'can_submit': true,
        'ready_for_review': true,
        'instruction_count': 4,
      });

      expect(draft.district, 'Nanded');
      expect(draft.landmark, 'government school');
      expect(draft.conversationState, 'AWAITING_CITIZEN_CONFIRMATION');
      expect(draft.canSubmit, isTrue);
      expect(draft.readyForReview, isTrue);
      expect(draft.instructionCount, 4);
    });
  });
}
