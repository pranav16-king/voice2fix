import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/live_speech_channel.dart';
import 'package:swag_citizen_mobile/features/chat/voice_guidance.dart';

void main() {
  test('all pause settings fit server speech detection', () {
    expect(PauseSensitivity.values.map((s) => s.serverSilenceMs),
        [700, 1000, 1500]);
  });

  test('emergency advice covers three languages', () {
    expect(emergencyGuidance('live wire by the school', 'en'), contains('112'));
    expect(emergencyGuidance('गैस लीक हो रही है', 'hi'), contains('112'));
    expect(emergencyGuidance('एक व्यक्ती जखमी आहे', 'mr'), contains('112'));
    expect(emergencyGuidance('street light is off', 'en'), isEmpty);
  });

  test('Android confidence and conflicting digits flag just the number', () {
    final e = LiveSpeechEvent.fromMap({
      'type': 'final', 'text': 'Ward 12', 'confidence': 0.3,
      'alternatives': ['Ward 12', 'Ward 20'], 'localeTag': 'en-IN',
    });
    expect(e.confidence, 0.3);
    expect(e.localeTag, 'en-IN');
    expect(clarifySpeech('en', e.text, e.alternatives), contains('just the number'));
  });

  test('draft recap keeps the place and original digit script', () {
    final draft = GrievanceDraft.fromJson({
      'draft_id': 'test', 'description': 'वॉर्ड १२, 9876543210',
      'broad_location_locality': 'सिडको', 'broad_location_taluka': 'Nanded',
    });
    final result = draftReadback(draft, 'mr', 'Nanded');
    expect(result, contains('सिडको'));
    expect(result, contains('१२'));
    expect(result, isNot(contains('9876543210')));
    expect(result, isNot(contains('Nanded')));
  });
}
