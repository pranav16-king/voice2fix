import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/i18n/locale_provider.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/storage/session_storage.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/voice_hardware_service.dart';

class _MockApiClient extends Mock implements ApiClient {}

class _FakeVoiceHardwareService extends VoiceHardwareService {
  final List<({String text, String languageCode})> spoken =
      <({String text, String languageCode})>[];
  int stopCalls = 0;
  bool holdSpeak = false;
  Completer<bool>? pendingSpeak;

  @override
  Future<bool> speakText(String text, {required String languageCode}) async {
    spoken.add((text: text, languageCode: languageCode));
    if (holdSpeak) {
      final gate = Completer<bool>();
      pendingSpeak = gate;
      return gate.future;
    }
    return true;
  }

  @override
  Future<void> stopSpeaking() async {
    stopCalls++;
    final gate = pendingSpeak;
    if (gate != null && !gate.isCompleted) {
      gate.complete(false);
    }
  }
}

Future<void> _emitSpeechEvent(Map<String, dynamic> event) async {
  const codec = StandardMethodCodec();
  await TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
      .handlePlatformMessage(
    'com.voice2fix.civic/speech_events',
    codec.encodeSuccessEnvelope(event),
    (_) {},
  );
}

void main() {
  const speechMethodChannel = MethodChannel('com.voice2fix.civic/speech');
  const speechEventChannel = MethodChannel('com.voice2fix.civic/speech_events');

  setUpAll(() {
    registerFallbackValue(RequestOptions(path: '/'));
  });

  void installSpeechMock() {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(speechMethodChannel, (call) async {
      switch (call.method) {
        case 'isAvailable':
        case 'startListening':
          return true;
        case 'stopListening':
          return '';
        default:
          return null;
      }
    });
    messenger.setMockMethodCallHandler(speechEventChannel, (call) async => null);
    addTearDown(() {
      messenger.setMockMethodCallHandler(speechMethodChannel, null);
      messenger.setMockMethodCallHandler(speechEventChannel, null);
    });
  }

  test('PauseSensitivity values and incomplete-utterance pause extensions', () {
    expect(PauseSensitivity.fast.prefValue, 'fast');
    expect(PauseSensitivity.fast.silenceMs, 1000);
    expect(PauseSensitivity.adaptive.prefValue, 'adaptive');
    expect(PauseSensitivity.adaptive.silenceMs, 2000);
    expect(PauseSensitivity.relaxed.prefValue, 'relaxed');
    expect(PauseSensitivity.relaxed.silenceMs, 3000);

    expect(PauseSensitivity.fromPref('fast'), PauseSensitivity.fast);
    expect(PauseSensitivity.fromPref('relaxed'), PauseSensitivity.relaxed);
    expect(PauseSensitivity.fromPref('unknown'), PauseSensitivity.adaptive);
    expect(PauseSensitivity.fromPref(null), PauseSensitivity.adaptive);

    // Streaming duplex clause check must NOT delay short complete greetings.
    expect(ChatNotifier.looksSemanticallyIncompleteClause('Hello'), isFalse);
    expect(
      ChatNotifier.looksSemanticallyIncompleteClause('Check my report status'),
      isFalse,
    );
    expect(
      ChatNotifier.looksSemanticallyIncompleteClause('आमच्या भागात आणि'),
      isTrue,
    );
    expect(
      ChatNotifier.looksSemanticallyIncompleteClause('Near CIDCO,'),
      isTrue,
    );
    expect(
      ChatNotifier.looksLikeSilenceHallucination(
        'Thank you for watching. Please subscribe to my channel.',
      ),
      isTrue,
    );
    expect(
      ChatNotifier.looksLikeSilenceHallucination('पाणी पाइपलाइन फुटली आहे'),
      isFalse,
    );

    expect(
      ChatNotifier.computePauseDuration(
        'No water supply near Shivaji Nagar school today.',
        PauseSensitivity.adaptive,
      ),
      const Duration(milliseconds: 2000),
    );
    expect(
      ChatNotifier.computePauseDuration(
        'No water supply near,',
        PauseSensitivity.adaptive,
      ),
      const Duration(milliseconds: 3500),
    );
    expect(
      ChatNotifier.computePauseDuration(
        'माझ्या घरासमोर पाणी नाही आणि',
        PauseSensitivity.relaxed,
      ),
      const Duration(milliseconds: 4000),
    );
    expect(
      ChatNotifier.computePauseDuration(
        'Water leak',
        PauseSensitivity.fast,
      ),
      const Duration(milliseconds: 2500),
    );
  });

  testWidgets(
    'Test 2: natural pauses (500ms, 1000ms, 1500ms) in adaptive mode aggregate into one /api/chat/message call',
    (tester) async {
      SharedPreferences.setMockInitialValues(<String, Object>{});
      final prefs = await SharedPreferences.getInstance();
      installSpeechMock();

      final mockApi = _MockApiClient();
      when(() => mockApi.baseUrl).thenReturn('http://127.0.0.1:8000');
      final sentPayloads = <Map<String, dynamic>>[];
      when(
        () => mockApi.post<dynamic>(
          '/api/chat/message',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((inv) async {
        final payload = inv.namedArguments[#data] as Map<String, dynamic>;
        sentPayloads.add(Map<String, dynamic>.from(payload));
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/message'),
          statusCode: 200,
          data: <String, dynamic>{
            'session_id': payload['session_id'],
            'intent': 'grievance',
            'reply': 'Draft prepared for your water supply complaint.',
            'analysis': <String, dynamic>{
              'detected_language': 'en',
              'intent': 'grievance',
            },
          },
        );
      });

      final fakeHw = _FakeVoiceHardwareService();
      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(SessionStorage(prefs: prefs)),
          apiClientProvider.overrideWithValue(mockApi),
          voiceHardwareServiceProvider.overrideWithValue(fakeHw),
        ],
      );
      addTearDown(container.dispose);

      final phases = <VoiceConversationPhase>[];
      final sub = container.listen<VoiceConversationPhase>(
        chatProvider.select((s) => s.voicePhase),
        (prev, next) => phases.add(next),
      );
      addTearDown(sub.close);

      final notifier = container.read(chatProvider.notifier);
      await notifier.open3dAgentDock(autoListen: true);
      await tester.pump();
      expect(
        container.read(chatProvider).voicePhase,
        VoiceConversationPhase.listening,
      );

      // Segment 1 followed by 500ms pause
      await _emitSpeechEvent(<String, dynamic>{
        'type': 'final',
        'text': 'There is a water leak',
      });
      await tester.pump();
      expect(
        container.read(chatProvider).voicePhase,
        VoiceConversationPhase.waitingForContinuation,
      );
      expect(sentPayloads, isEmpty);

      await tester.pump(const Duration(milliseconds: 500));
      expect(sentPayloads, isEmpty);
      expect(container.read(chatProvider).isListening, isTrue);

      // Segment 2 followed by 1000ms pause
      await _emitSpeechEvent(<String, dynamic>{
        'type': 'final',
        'text': 'near Shivaji Nagar school',
      });
      await tester.pump(const Duration(milliseconds: 1000));
      expect(sentPayloads, isEmpty);
      expect(container.read(chatProvider).isListening, isTrue);

      // Segment 3 followed by 1500ms pause (< 2000ms adaptive window)
      await _emitSpeechEvent(<String, dynamic>{
        'type': 'final',
        'text': 'for the last three days.',
      });
      await tester.pump(const Duration(milliseconds: 1500));
      expect(sentPayloads, isEmpty);
      expect(
        container.read(chatProvider).bufferedUtterance,
        'There is a water leak near Shivaji Nagar school for the last three days.',
      );

      // Cross the 2000ms silence boundary -> ONE combined request dispatched.
      await tester.pump(const Duration(milliseconds: 600));
      expect(sentPayloads, hasLength(1));
      expect(
        sentPayloads.single['text'],
        'There is a water leak near Shivaji Nagar school for the last three days.',
      );
      expect(
        sentPayloads.single['verbatim_transcript'],
        'There is a water leak near Shivaji Nagar school for the last three days.',
      );
      expect(sentPayloads.single['source_mode'], 'VOICE');
      expect(container.read(chatProvider).bufferedUtterance, isEmpty);
      expect(phases, contains(VoiceConversationPhase.waitingForContinuation));
      expect(phases, contains(VoiceConversationPhase.finalizingTranscript));
      expect(phases, contains(VoiceConversationPhase.validatingLanguage));
      expect(phases, contains(VoiceConversationPhase.processing));
      await tester.pump(const Duration(milliseconds: 500));
    },
  );

  testWidgets(
    'finalizePendingUtterance flushes buffered utterance immediately',
    (tester) async {
      SharedPreferences.setMockInitialValues(<String, Object>{});
      final prefs = await SharedPreferences.getInstance();
      installSpeechMock();

      final mockApi = _MockApiClient();
      when(() => mockApi.baseUrl).thenReturn('http://127.0.0.1:8000');
      final sentPayloads = <Map<String, dynamic>>[];
      when(
        () => mockApi.post<dynamic>(
          '/api/chat/message',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((inv) async {
        sentPayloads.add(
          Map<String, dynamic>.from(
            inv.namedArguments[#data] as Map<String, dynamic>,
          ),
        );
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/message'),
          statusCode: 200,
          data: <String, dynamic>{
            'intent': 'query',
            'reply': 'Checked.',
          },
        );
      });

      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(SessionStorage(prefs: prefs)),
          apiClientProvider.overrideWithValue(mockApi),
          voiceHardwareServiceProvider.overrideWithValue(_FakeVoiceHardwareService()),
        ],
      );
      addTearDown(container.dispose);

      final notifier = container.read(chatProvider.notifier);
      await notifier.open3dAgentDock(autoListen: true);
      await tester.pump();

      await _emitSpeechEvent(<String, dynamic>{
        'type': 'final',
        'text': 'Check my report',
      });
      await tester.pump(const Duration(milliseconds: 100));
      expect(sentPayloads, isEmpty);

      notifier.finalizePendingUtterance();
      await tester.pump(const Duration(milliseconds: 500));
      expect(sentPayloads, hasLength(1));
      expect(sentPayloads.single['text'], 'Check my report');
    },
  );

  testWidgets(
    'Test 5: allowInterruptions gates barge-in while AI is speaking',
    (tester) async {
      SharedPreferences.setMockInitialValues(<String, Object>{});
      final prefs = await SharedPreferences.getInstance();
      installSpeechMock();

      final fakeHw = _FakeVoiceHardwareService()..holdSpeak = true;
      final mockApi = _MockApiClient();
      when(() => mockApi.baseUrl).thenReturn('http://127.0.0.1:8000');
      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(SessionStorage(prefs: prefs)),
          apiClientProvider.overrideWithValue(mockApi),
          voiceHardwareServiceProvider.overrideWithValue(fakeHw),
        ],
      );
      addTearDown(container.dispose);

      final notifier = container.read(chatProvider.notifier);
      await notifier.open3dAgentDock(autoListen: true);
      await tester.pump();

      // Start AI speech while recognizer stays active for barge-in testing.
      unawaited(
        notifier.readAloud(
          'Your water complaint GRV 1001 is currently under review by the department.',
        ),
      );
      await tester.pump();
      expect(container.read(chatProvider).isSpeaking, isTrue);

      // Disable interruptions -> non-echo partial/final must NOT interrupt.
      notifier.toggleAllowInterruptions();
      expect(container.read(chatProvider).allowInterruptions, isFalse);
      final stopsBeforeBlocked = fakeHw.stopCalls;

      await _emitSpeechEvent(<String, dynamic>{
        'type': 'partial',
        'text': 'Wait stop talking',
      });
      await tester.pump();
      expect(container.read(chatProvider).isSpeaking, isTrue);
      expect(
        container.read(chatProvider).voicePhase,
        VoiceConversationPhase.aiSpeaking,
      );
      expect(fakeHw.stopCalls, stopsBeforeBlocked);

      await _emitSpeechEvent(<String, dynamic>{
        'type': 'final',
        'text': 'Cancel everything now',
      });
      await tester.pump();
      expect(container.read(chatProvider).isSpeaking, isTrue);
      expect(fakeHw.stopCalls, stopsBeforeBlocked);

      // Re-arm listening & enable interruptions -> echo still ignored, real barge-in stops TTS.
      notifier.toggleAllowInterruptions();
      expect(container.read(chatProvider).allowInterruptions, isTrue);
      await tester.pump(const Duration(milliseconds: 300));
      expect(container.read(chatProvider).isListening, isTrue);

      await _emitSpeechEvent(<String, dynamic>{
        'type': 'partial',
        'text': 'currently under review by the department',
      });
      await tester.pump();
      expect(container.read(chatProvider).isSpeaking, isTrue);
      expect(fakeHw.stopCalls, stopsBeforeBlocked);

      await _emitSpeechEvent(<String, dynamic>{
        'type': 'partial',
        'text': 'Show ticket details',
      });
      await tester.pump();
      expect(fakeHw.stopCalls, greaterThan(stopsBeforeBlocked));
      expect(container.read(chatProvider).isSpeaking, isFalse);
      expect(
        container.read(chatProvider).voicePhase,
        VoiceConversationPhase.userSpeaking,
      );
      await tester.pump(const Duration(milliseconds: 500));
    },
  );

  test(
    'Test 7: independent AI voice settings persist across fresh ProviderContainers and startNewSession',
    () async {
      SharedPreferences.setMockInitialValues(<String, Object>{});
      final prefs = await SharedPreferences.getInstance();
      final mockApi = _MockApiClient();

      final container1 = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          apiClientProvider.overrideWithValue(mockApi),
          voiceHardwareServiceProvider.overrideWithValue(_FakeVoiceHardwareService()),
        ],
      );
      final n1 = container1.read(chatProvider.notifier);
      n1.setSpeechLanguage('mr');
      n1.setResponseLanguageMode('hi');
      n1.setPauseSensitivity(PauseSensitivity.relaxed);
      n1.toggleAllowInterruptions(); // true -> false
      n1.toggleAutoSpeak(); // true -> false
      n1.toggleLiveTalk(); // true -> false

      // startNewSession must never reset persisted AI settings.
      n1.startNewSession();
      final afterNewSession = container1.read(chatProvider);
      expect(afterNewSession.speechLangCode, 'mr');
      expect(afterNewSession.responseLangMode, 'hi');
      expect(afterNewSession.pauseSensitivity, PauseSensitivity.relaxed);
      expect(afterNewSession.allowInterruptions, isFalse);
      expect(afterNewSession.autoSpeakReplies, isFalse);
      expect(afterNewSession.liveTalkEnabled, isFalse);
      container1.dispose();

      // Fresh ProviderContainer backed by the same SharedPreferences.
      final container2 = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          apiClientProvider.overrideWithValue(mockApi),
          voiceHardwareServiceProvider.overrideWithValue(_FakeVoiceHardwareService()),
        ],
      );
      addTearDown(container2.dispose);
      final restored = container2.read(chatProvider);
      expect(restored.speechLangCode, 'mr');
      expect(restored.responseLangMode, 'hi');
      expect(restored.pauseSensitivity, PauseSensitivity.relaxed);
      expect(restored.allowInterruptions, isFalse);
      expect(restored.autoSpeakReplies, isFalse);
      expect(restored.liveTalkEnabled, isFalse);
    },
  );

  testWidgets(
    'speechLangCode=auto with English UI sends no forced language override and speaks detected Marathi',
    (tester) async {
      SharedPreferences.setMockInitialValues(<String, Object>{
        LocaleNotifier.prefKey: 'en',
        ChatNotifier.speechLangPrefKey: 'auto',
        ChatNotifier.responseLangPrefKey: 'same',
      });
      final prefs = await SharedPreferences.getInstance();
      installSpeechMock();

      final mockApi = _MockApiClient();
      when(() => mockApi.baseUrl).thenReturn('http://127.0.0.1:8000');
      Map<String, dynamic>? capturedPayload;
      when(
        () => mockApi.post<dynamic>(
          '/api/chat/message',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((inv) async {
        capturedPayload = Map<String, dynamic>.from(
          inv.namedArguments[#data] as Map<String, dynamic>,
        );
        return Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/chat/message'),
          statusCode: 200,
          data: <String, dynamic>{
            'session_id': capturedPayload!['session_id'],
            'intent': 'grievance',
            'reply': 'तुमची पाण्याची तक्रार नोंदवण्यासाठी मसुदा तयार केला आहे.',
            'speak_text': 'तुमची पाण्याची तक्रार नोंदवण्यासाठी मसुदा तयार केला आहे.',
            'analysis': <String, dynamic>{
              'detected_language': 'mr',
              'intent': 'grievance',
            },
          },
        );
      });

      final fakeHw = _FakeVoiceHardwareService();
      final container = ProviderContainer(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionStorageProvider.overrideWithValue(SessionStorage(prefs: prefs)),
          apiClientProvider.overrideWithValue(mockApi),
          voiceHardwareServiceProvider.overrideWithValue(fakeHw),
        ],
      );
      addTearDown(container.dispose);

      expect(container.read(localeProvider), AppLanguage.en);
      expect(container.read(chatProvider).speechLangCode, 'auto');

      final notifier = container.read(chatProvider.notifier);
      await notifier.open3dAgentDock(autoListen: true);
      await tester.pump();

      await _emitSpeechEvent(<String, dynamic>{
        'type': 'final',
        'text': 'माझ्या भागात पाणी येत नाही.',
      });
      await tester.pump(const Duration(milliseconds: 2100));
      await tester.pump(const Duration(milliseconds: 500));

      expect(capturedPayload, isNotNull);
      expect(capturedPayload!.containsKey('language'), isFalse);
      expect(capturedPayload!['response_language'], 'same');
      expect(
        capturedPayload!['verbatim_transcript'],
        'माझ्या भागात पाणी येत नाही.',
      );
      expect(fakeHw.spoken, isNotEmpty);
      expect(fakeHw.spoken.last.languageCode, 'mr');
    },
  );

  test('GrievanceDraft.fromJson parses optional duration, households, transcripts, and confirmedLanguage', () {
    final draft = GrievanceDraft.fromJson(<String, dynamic>{
      'draft_id': 'DRF-100',
      'session_id': 'SES-100',
      'version': 2,
      'status': 'COLLECTING',
      'language': 'en',
      'draft_language': 'hi',
      'confirmed_speech_language': 'mr',
      'category': 'Water Supply',
      'description': 'No water',
      'location': 'Bhokar',
      'urgency': 'HIGH',
      'duration_text': '3 days',
      'affected_households': 25,
      'verbatim_transcript': 'तीन दिवसांपासून पाणी नाही',
      'corrected_transcript': 'तीन दिवसांपासून पाणी येत नाही.',
    });
    expect(draft.durationText, '3 days');
    expect(draft.affectedHouseholds, '25');
    expect(draft.verbatimTranscript, 'तीन दिवसांपासून पाणी नाही');
    expect(draft.correctedTranscript, 'तीन दिवसांपासून पाणी येत नाही.');
    expect(draft.confirmedLanguage, 'mr');

    final copy = draft.copyWith(durationText: '4 days');
    expect(copy.durationText, '4 days');
    expect(copy.affectedHouseholds, '25');
    expect(copy.confirmedLanguage, 'mr');
  });
}
