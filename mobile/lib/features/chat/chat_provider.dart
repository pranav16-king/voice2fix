import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/i18n/locale_provider.dart';
import '../../core/network/api_client.dart';
import '../../core/notifications/notification_service.dart';
import '../auth/auth_provider.dart';
import '../dashboard/dashboard_models.dart';
import '../dashboard/dashboard_provider.dart';
import 'chat_models.dart';
import 'draft_location.dart';
import 'live_speech_channel.dart';
import 'voice_hardware_service.dart';

@immutable
class PolishSuggestionResult {
  const PolishSuggestionResult({
    required this.improved,
    this.improvedEn,
    this.changes = const <String>[],
  });

  final String improved;
  final String? improvedEn;
  final List<String> changes;
}

@immutable
class ChatState {
  const ChatState({
    required this.sessionId,
    this.messages = const <ChatMessage>[],
    this.recentSessions = const <RecentChatSession>[],
    this.isLoadingRecentSessions = false,
    this.activeDraft,
    this.confirmedTicketId,
    this.confirmedDepartment,
    this.categories = const <CategoryOption>[],
    this.isSending = false,
    this.isCheckingIntent = false,
    this.isGrievancePipelineActive = false,
    this.intentElapsedMs,
    this.intentReason,
    this.intentLanguage,
    this.intentModel,
    this.pendingQueryText,
    this.isListening = false,
    this.livePartialTranscript = '',
    this.speechLangCode = 'auto',
    this.autoSpeakReplies = true,
    this.isSpeaking = false,
    this.latestAnalysis,
    this.waveformLevels = const <double>[0.25, 0.45, 0.3, 0.6, 0.4, 0.5, 0.3],
    this.locationRequest = 0,
    this.isModifying = false,
    this.isConfirming = false,
    this.isUploadingPhoto = false,
    this.is3dAgentVisible = false,
    this.liveTalkEnabled = true,
    this.agentMood = 'neutral',
    this.errorBanner,
  });

  final String sessionId;
  final List<ChatMessage> messages;
  final List<RecentChatSession> recentSessions;
  final bool isLoadingRecentSessions;
  final GrievanceDraft? activeDraft;
  final String? confirmedTicketId;
  final String? confirmedDepartment;
  final List<CategoryOption> categories;
  final bool isSending;
  final bool isCheckingIntent;
  final bool isGrievancePipelineActive;
  final int? intentElapsedMs;
  final String? intentReason;
  final String? intentLanguage;
  final String? intentModel;
  final String? pendingQueryText;
  final bool isListening;
  final String livePartialTranscript;
  final String speechLangCode;
  final bool autoSpeakReplies;
  final bool isSpeaking;
  final LiveVoiceAnalysis? latestAnalysis;
  final List<double> waveformLevels;
  final int locationRequest;
  final bool isModifying;
  final bool isConfirming;
  final bool isUploadingPhoto;
  final bool is3dAgentVisible;
  final bool liveTalkEnabled;
  final String agentMood;
  final String? errorBanner;

  ChatState copyWith({
    String? sessionId,
    List<ChatMessage>? messages,
    List<RecentChatSession>? recentSessions,
    bool? isLoadingRecentSessions,
    GrievanceDraft? activeDraft,
    bool clearDraft = false,
    String? confirmedTicketId,
    bool clearConfirmedTicket = false,
    String? confirmedDepartment,
    List<CategoryOption>? categories,
    bool? isSending,
    bool? isCheckingIntent,
    bool? isGrievancePipelineActive,
    int? intentElapsedMs,
    String? intentReason,
    String? intentLanguage,
    String? intentModel,
    String? pendingQueryText,
    bool clearIntentTelemetry = false,
    bool? isListening,
    String? livePartialTranscript,
    String? speechLangCode,
    bool? autoSpeakReplies,
    bool? isSpeaking,
    LiveVoiceAnalysis? latestAnalysis,
    bool clearLatestAnalysis = false,
    List<double>? waveformLevels,
    int? locationRequest,
    bool? isModifying,
    bool? isConfirming,
    bool? isUploadingPhoto,
    bool? is3dAgentVisible,
    bool? liveTalkEnabled,
    String? agentMood,
    String? errorBanner,
    bool clearErrorBanner = false,
  }) {
    return ChatState(
      sessionId: sessionId ?? this.sessionId,
      messages: messages ?? this.messages,
      recentSessions: recentSessions ?? this.recentSessions,
      isLoadingRecentSessions:
          isLoadingRecentSessions ?? this.isLoadingRecentSessions,
      activeDraft: clearDraft ? null : (activeDraft ?? this.activeDraft),
      confirmedTicketId: clearConfirmedTicket
          ? null
          : (confirmedTicketId ?? this.confirmedTicketId),
      confirmedDepartment: clearConfirmedTicket
          ? null
          : (confirmedDepartment ?? this.confirmedDepartment),
      categories: categories ?? this.categories,
      isSending: isSending ?? this.isSending,
      isCheckingIntent: clearIntentTelemetry
          ? false
          : (isCheckingIntent ?? this.isCheckingIntent),
      isGrievancePipelineActive: clearIntentTelemetry
          ? false
          : (isGrievancePipelineActive ?? this.isGrievancePipelineActive),
      intentElapsedMs: clearIntentTelemetry
          ? null
          : (intentElapsedMs ?? this.intentElapsedMs),
      intentReason:
          clearIntentTelemetry ? null : (intentReason ?? this.intentReason),
      intentLanguage:
          clearIntentTelemetry ? null : (intentLanguage ?? this.intentLanguage),
      intentModel:
          clearIntentTelemetry ? null : (intentModel ?? this.intentModel),
      pendingQueryText: clearIntentTelemetry
          ? null
          : (pendingQueryText ?? this.pendingQueryText),
      isListening: isListening ?? this.isListening,
      livePartialTranscript:
          livePartialTranscript ?? this.livePartialTranscript,
      speechLangCode: speechLangCode ?? this.speechLangCode,
      autoSpeakReplies: autoSpeakReplies ?? this.autoSpeakReplies,
      isSpeaking: isSpeaking ?? this.isSpeaking,
      latestAnalysis:
          clearLatestAnalysis ? null : (latestAnalysis ?? this.latestAnalysis),
      waveformLevels: waveformLevels ?? this.waveformLevels,
      locationRequest: locationRequest ?? this.locationRequest,
      isModifying: isModifying ?? this.isModifying,
      isConfirming: isConfirming ?? this.isConfirming,
      isUploadingPhoto: isUploadingPhoto ?? this.isUploadingPhoto,
      is3dAgentVisible: is3dAgentVisible ?? this.is3dAgentVisible,
      liveTalkEnabled: liveTalkEnabled ?? this.liveTalkEnabled,
      agentMood: agentMood ?? this.agentMood,
      errorBanner: clearErrorBanner ? null : (errorBanner ?? this.errorBanner),
    );
  }
}

/// Manages Voice Chat conversational live speech-to-text intake, TTS,
/// Draft extraction/patch/polish/evidence, and Citizen Confirmation Gate.
class ChatNotifier extends Notifier<ChatState> {
  Timer? _retryListenTimer;
  int _silentRetryCount = 0;
  bool _listenStartInFlight = false;
  final LiveSpeechChannel _liveSpeech = LiveSpeechChannel();
  StreamSubscription<LiveSpeechEvent>? _speechSub;
  Completer<void>? _speakCompleter;
  int _speakRequestToken = 0;

  @override
  ChatState build() {
    final hardware = ref.read(voiceHardwareServiceProvider);
    ref.onDispose(() {
      _speakRequestToken++;
      _completePendingSpeech();
      _retryListenTimer?.cancel();
      unawaited(_speechSub?.cancel());
      unawaited(_liveSpeech.cancelListening());
      unawaited(hardware.stopSpeaking());
    });
    return ChatState(
      sessionId: _newSessionId(),
      categories: const <CategoryOption>[],
    );
  }

  ApiClient get _api => ref.read(apiClientProvider);
  VoiceHardwareService get _hardware => ref.read(voiceHardwareServiceProvider);
  String get _langCode => ref.read(localeProvider).code;
  String get _effectiveSpeechLang =>
      state.speechLangCode == 'auto' ? _langCode : state.speechLangCode;

  void setSpeechLanguage(String code) {
    if (!{'auto', 'en', 'hi', 'mr'}.contains(code)) return;
    state = state.copyWith(speechLangCode: code);
  }

  void toggleAutoSpeak() {
    final next = !state.autoSpeakReplies;
    if (!next) {
      unawaited(stopSpeaking());
    }
    state = state.copyWith(autoSpeakReplies: next);
  }

  void _completePendingSpeech() {
    final pending = _speakCompleter;
    if (pending != null && !pending.isCompleted) {
      pending.complete();
    }
    _speakCompleter = null;
  }

  Future<void> stopSpeaking() async {
    _speakRequestToken++;
    _completePendingSpeech();
    await _hardware.stopSpeaking();
    if (ref.mounted) {
      state = state.copyWith(isSpeaking: false);
    }
  }

  static String _newSessionId() {
    final ts =
        DateTime.now().millisecondsSinceEpoch.toRadixString(36).toUpperCase();
    return 'SES-$ts';
  }

  void clearErrorBanner() {
    if (state.errorBanner != null) {
      state = state.copyWith(clearErrorBanner: true);
    }
  }

  void startNewSession() {
    _retryListenTimer?.cancel();
    _silentRetryCount = 0;
    if (state.isListening) {
      unawaited(cancelListening());
    }
    unawaited(stopSpeaking());
    state = ChatState(
      sessionId: _newSessionId(),
      categories: state.categories,
      recentSessions: state.recentSessions,
      speechLangCode: state.speechLangCode,
      autoSpeakReplies: state.autoSpeakReplies,
      liveTalkEnabled: state.liveTalkEnabled,
    );
  }

  Future<void> loadRecentSessions() async {
    state =
        state.copyWith(isLoadingRecentSessions: true, clearErrorBanner: true);
    try {
      final response = await _api.get<dynamic>('/api/chat/sessions');
      if (!ref.mounted) return;
      final data = response.data;
      final rows = data is Map<String, dynamic> && data['sessions'] is List
          ? (data['sessions'] as List<dynamic>)
              .whereType<Map<String, dynamic>>()
              .map(RecentChatSession.fromJson)
              .where((session) => session.sessionId.isNotEmpty)
              .toList(growable: false)
          : const <RecentChatSession>[];
      state = state.copyWith(
        recentSessions: rows,
        isLoadingRecentSessions: false,
      );
    } on ApiException catch (e) {
      if (ref.mounted) {
        state = state.copyWith(
          isLoadingRecentSessions: false,
          errorBanner: e.message,
        );
      }
    } catch (_) {
      if (ref.mounted) {
        state = state.copyWith(
          isLoadingRecentSessions: false,
          errorBanner:
              'Could not load recent chats. Check your connection and retry.',
        );
      }
    }
  }

  Future<bool> openRecentSession(String sessionId) async {
    try {
      final response = await _api.get<dynamic>('/api/chat/sessions/$sessionId');
      if (!ref.mounted || response.data is! Map<String, dynamic>) return false;
      final data = response.data as Map<String, dynamic>;
      final session = data['session'] is Map<String, dynamic>
          ? data['session'] as Map<String, dynamic>
          : const <String, dynamic>{};
      final messages = data['messages'] is List
          ? (data['messages'] as List<dynamic>)
              .whereType<Map<String, dynamic>>()
              .map(ChatMessage.fromStoredJson)
              .toList(growable: true)
          : <ChatMessage>[];
      final drafts = data['drafts'] is List
          ? (data['drafts'] as List<dynamic>)
              .whereType<Map<String, dynamic>>()
              .toList(growable: false)
          : const <Map<String, dynamic>>[];
      final latest = drafts.lastOrNull;
      // Stored turns from earlier servers have no analysis object. Resolve the
      // exact leaf from the catalog only when the server omitted department.
      if (latest != null &&
          !latest.containsKey('department') &&
          latest['category_id'] != null &&
          state.categories.isEmpty) {
        await loadCategories();
        if (!ref.mounted) return false;
      }
      final latestDraft = latest == null
          ? null
          : GrievanceDraft.fromJson(latest, catalog: state.categories);
      final activeDraft = latestDraft != null &&
              !latestDraft.isCancelled &&
              latestDraft.status != 'SUBMITTED'
          ? latestDraft
          : null;
      messages.removeWhere((message) => message.kind == ChatMessageKind.draft);
      if (activeDraft != null) {
        messages.add(ChatMessage(
          id: 'MSG-DRF-${activeDraft.draftId}-v${activeDraft.version}',
          sender: ChatSender.bot,
          kind: ChatMessageKind.draft,
          timestamp: activeDraft.versions.lastOrNull?.timestamp ??
              DateTime.fromMillisecondsSinceEpoch(0),
          draftId: activeDraft.draftId,
        ));
      }
      messages.sort((a, b) => a.timestamp.compareTo(b.timestamp));
      final lastAssistant = messages.lastWhere(
        (message) =>
            message.sender == ChatSender.bot && message.analysis != null,
        orElse: () => ChatMessage(
          id: '',
          sender: ChatSender.bot,
          kind: ChatMessageKind.text,
          timestamp: DateTime.fromMillisecondsSinceEpoch(0),
        ),
      );
      final List<GrievanceTicket> sessionTickets = messages
          .map((m) => m.liveTicket)
          .whereType<GrievanceTicket>()
          .toList(growable: false);
      for (final t in sessionTickets) {
        ref.read(dashboardProvider.notifier).upsertTicket(t);
      }
      state = ChatState(
        sessionId: sessionId,
        messages: messages,
        activeDraft: activeDraft,
        categories: state.categories,
        recentSessions: state.recentSessions,
        latestAnalysis: lastAssistant.analysis,
        speechLangCode: state.speechLangCode,
        autoSpeakReplies: state.autoSpeakReplies,
        liveTalkEnabled: state.liveTalkEnabled,
      );
      if (session['session_id'] == null) return false;
      return true;
    } on ApiException catch (e) {
      if (ref.mounted) state = state.copyWith(errorBanner: e.message);
      return false;
    } catch (_) {
      if (ref.mounted) {
        state = state.copyWith(
            errorBanner: 'Could not open this chat. Please try again.');
      }
      return false;
    }
  }

  Future<void> loadCategories() async {
    try {
      final response = await _api.get<dynamic>('/api/categories');
      if (!ref.mounted) return;
      final data = response.data;
      final parsed = <CategoryOption>[];
      if (data is Map<String, dynamic> && data['categories'] is List) {
        for (final item in data['categories'] as List<dynamic>) {
          if (item is Map<String, dynamic>) {
            parsed.add(CategoryOption.fromJson(item));
          }
        }
      }
      state = state.copyWith(categories: parsed, clearErrorBanner: true);
    } catch (_) {
      // Keep the authoritative list empty when the API is unavailable.
      // The screen can retry; never show invented category master records.
      if (ref.mounted) {
        state = state.copyWith(
            errorBanner:
                'Could not load categories. Check your connection and retry.');
      }
    }
  }

  Future<void> sendTextMessage(
    String rawText, {
    String? intentHint,
    bool? speakReplyOverride,
  }) async {
    final text = rawText.trim();
    if (text.isEmpty || state.isSending) return;
    if (state.isListening) {
      await cancelListening();
      if (!ref.mounted) return;
    }

    final userMsg = ChatMessage(
      id: 'MSG-U-${DateTime.now().microsecondsSinceEpoch}',
      sender: ChatSender.user,
      kind: ChatMessageKind.text,
      timestamp: DateTime.now(),
      text: text,
      isPending: true,
    );

    state = state.copyWith(
      messages: <ChatMessage>[...state.messages, userMsg],
      isSending: true,
      isCheckingIntent: intentHint == null,
      isGrievancePipelineActive: intentHint == 'grievance',
      pendingQueryText: text,
      agentMood: 'neutral',
      clearErrorBanner: true,
    );

    await _dispatchTextToBackend(
      userMsg,
      speakReply: speakReplyOverride ?? false,
      intentHint: intentHint,
    );
  }

  Future<void> retryFailedMessage(ChatMessage failed) async {
    if (state.isSending) return;
    final updated = state.messages.map((m) {
      if (m.id == failed.id) {
        return m.copyWith(
            isPending: true, isFailed: false, queuedOffline: false);
      }
      return m;
    }).toList(growable: false);
    state = state.copyWith(
      messages: updated,
      isSending: true,
      isCheckingIntent: true,
      isGrievancePipelineActive: false,
      pendingQueryText: failed.text,
      clearErrorBanner: true,
    );
    await _dispatchTextToBackend(
        failed.copyWith(isPending: true, isFailed: false),
        sourceMode: failed.isVoiceTurn ? 'VOICE' : 'TEXT');
  }

  GrievanceDraft? get _openDraft {
    final draft = state.activeDraft;
    if (draft == null ||
        draft.isCancelled ||
        draft.isConfirmed ||
        draft.status.toUpperCase() == 'SUBMITTED') {
      return null;
    }
    return draft;
  }

  Future<bool> _handleDraftAction(String messageId, dynamic data,
      {bool finalSpeech = true}) async {
    if (data is! Map || data['intent'] != 'draft_action') return false;
    final draft = _openDraft;
    final action = data['draft_action'];
    final voice = state.messages.any((m) => m.id == messageId && m.isVoiceTurn);
    state = state.copyWith(
      clearIntentTelemetry: true,
      messages: state.messages
          .map((m) => m.id == messageId
              ? m.copyWith(
                  isPending: false,
                  transcript: data['transcript']?.toString() ?? m.transcript)
              : m)
          .toList(),
    );
    if (!finalSpeech ||
        draft == null ||
        draft.draftId != data['action_draft_id'] ||
        state.isConfirming ||
        state.isModifying) {
      state = state.copyWith(
          isSending: false,
          errorBanner: !finalSpeech
              ? 'Speech was incomplete. Repeat the command or use the draft buttons.'
              : 'Please check the current draft before continuing.');
      return true;
    }
    if (action == 'location') {
      state = state.copyWith(isSending: false);
      requestCurrentLocation();
      return true;
    }
    String? feedback;
    if (action == 'submit') {
      final ticket = await confirmDraft(draft.draftId);
      if (ticket != null) {
        feedback = switch (_effectiveSpeechLang) {
          'hi' => 'शिकायत दर्ज हो गई। टिकट $ticket',
          'mr' => 'तक्रार नोंदवली आहे. तिकीट $ticket',
          _ => 'Grievance submitted. Ticket $ticket',
        };
      }
    } else if (action == 'cancel' && await cancelDraft(draft.draftId)) {
      feedback = switch (_effectiveSpeechLang) {
        'hi' => 'ड्राफ्ट रद्द हो गया।',
        'mr' => 'मसुदा रद्द केला आहे.',
        _ => 'Draft cancelled.',
      };
    }
    if (ref.mounted) {
      state = state.copyWith(isSending: false);
      if (voice && feedback != null && state.is3dAgentVisible) {
        unawaited(readAloud(feedback, languageCode: _effectiveSpeechLang));
      }
    }
    return true;
  }

  Future<void> _dispatchTextToBackend(
    ChatMessage userMsg, {
    bool speakReply = false,
    String? explicitLanguage,
    bool finalSpeech = true,
    String sourceMode = 'TEXT',
    String? intentHint,
  }) async {
    String? resolvedIntent = intentHint;
    int? resolvedIntentMs;
    String? resolvedIntentReason;

    bool pending() =>
        ref.mounted &&
        state.messages.any((m) => m.id == userMsg.id && m.isPending);

    if (_openDraft == null &&
        (resolvedIntent == null || resolvedIntent.isEmpty)) {
      state = state.copyWith(isCheckingIntent: true);
      final sw = Stopwatch()..start();
      try {
        final intentResp = await _api.post<dynamic>(
          '/api/chat/intent',
          data: <String, dynamic>{
            'session_id': state.sessionId,
            'text': userMsg.text,
            'language': explicitLanguage ?? _effectiveSpeechLang,
            'source_mode': sourceMode,
            if (_openDraft != null) 'draft_id': state.activeDraft!.draftId,
          },
          options: Options(
            sendTimeout: const Duration(seconds: 6),
            receiveTimeout: const Duration(seconds: 12),
          ),
        );
        sw.stop();
        if (!pending()) return;
        final d = intentResp.data;
        if (d is Map<String, dynamic>) {
          final isGrv = d['is_grievance'] == true ||
              (d['intent']?.toString().trim().toLowerCase() == 'grievance');
          resolvedIntent = isGrv ? 'grievance' : 'query';
          resolvedIntentMs = (d['elapsed_ms'] is num)
              ? (d['elapsed_ms'] as num).toInt()
              : sw.elapsedMilliseconds;
          resolvedIntentReason = d['reason']?.toString();
          state = state.copyWith(
            isCheckingIntent: false,
            isGrievancePipelineActive: isGrv,
            intentElapsedMs: resolvedIntentMs,
            intentReason: resolvedIntentReason,
            intentLanguage: d['language']?.toString(),
            intentModel: d['model']?.toString(),
          );
        }
      } on ApiException catch (e) {
        sw.stop();
        if (e.statusCode == 401 || e.statusCode == 403) {
          if (!pending()) return;
          _markMessageFailed(userMsg.id, e.message,
              isOffline: e.isNetworkError || e.isTimeout);
          return;
        }
        if (pending()) {
          state = state.copyWith(isCheckingIntent: false);
        }
      } catch (_) {
        sw.stop();
        if (pending()) {
          state = state.copyWith(isCheckingIntent: false);
        }
      }
    }

    if (!pending()) return;
    try {
      final response = await _api.post<dynamic>(
        '/api/chat/message',
        data: <String, dynamic>{
          'session_id': state.sessionId,
          'progress_id': userMsg.id,
          'message': userMsg.text,
          'text': userMsg.text,
          'language': explicitLanguage ?? _effectiveSpeechLang,
          'source_mode': sourceMode,
          if (resolvedIntent != null && resolvedIntent.isNotEmpty)
            'intent': resolvedIntent,
          if (resolvedIntentMs != null) 'intent_ms': resolvedIntentMs,
          if (resolvedIntentReason != null && resolvedIntentReason.isNotEmpty)
            'intent_reason': resolvedIntentReason,
          if (_openDraft != null) 'draft_id': state.activeDraft!.draftId,
        },
      );
      if (!pending()) return;
      if (await _handleDraftAction(userMsg.id, response.data,
          finalSpeech: finalSpeech)) {
        return;
      }
      if (pending()) {
        _applyChatResponse(userMsg.id, response.data, speakReply: speakReply);
      }
    } on ApiException catch (e) {
      if (!pending()) return;
      _markMessageFailed(userMsg.id, e.message,
          isOffline: e.isNetworkError || e.isTimeout);
    } catch (_) {
      if (!pending()) return;
      _markMessageFailed(
        userMsg.id,
        'Unable to reach assistant. Check your connection and retry.',
        isOffline: true,
      );
    }
  }

  void _markMessageFailed(String msgId, String reason,
      {bool isOffline = false}) {
    final updated = state.messages.map((m) {
      if (m.id == msgId) {
        return m.copyWith(
          isPending: false,
          isFailed: true,
          queuedOffline: isOffline,
        );
      }
      return m;
    }).toList(growable: false);
    state = state.copyWith(
      messages: updated,
      isSending: false,
      agentMood: 'sad',
      clearIntentTelemetry: true,
      errorBanner: reason,
    );
  }

  /// Starts continuous live speech-to-text streaming and sends recognized text
  /// directly to `/api/chat/message` (zero audio file saving or uploading).
  Future<bool> startListening({bool resetSilenceRetries = true}) async {
    if (state.isListening ||
        _listenStartInFlight ||
        state.isSending ||
        state.isConfirming ||
        state.isModifying) {
      return false;
    }
    _listenStartInFlight = true;
    _retryListenTimer?.cancel();
    if (resetSilenceRetries) {
      _silentRetryCount = 0;
    }
    try {
      _liveSpeech.unlockAudioGesture();
      await stopSpeaking();

      final liveSupported = await _liveSpeech.isAvailable();
      if (!ref.mounted) return false;
      if (!liveSupported) {
        state = state.copyWith(
          isListening: false,
          livePartialTranscript: '',
          agentMood: 'sad',
          errorBanner:
              'Live speech recognition is unavailable on this device. Please type your message.',
        );
        return false;
      }

      return await _startLiveSpeechRecognizer();
    } finally {
      _listenStartInFlight = false;
    }
  }

  Future<bool> _startLiveSpeechRecognizer() async {
    await _speechSub?.cancel();
    _speechSub = null;
    if (!ref.mounted) return false;
    final targetLang = _effectiveSpeechLang;

    _speechSub = _liveSpeech.events().listen((event) async {
      if (!ref.mounted) return;
      switch (event.type) {
        case 'rms':
          if (state.isListening) {
            state = state.copyWith(
              waveformLevels: <double>[
                ...state.waveformLevels.skip(1),
                event.rmsLevel,
              ],
            );
          }
          break;
        case 'speech_start':
          _silentRetryCount = 0;
          break;
        case 'partial':
          if (event.text.isNotEmpty) {
            _silentRetryCount = 0;
            state = state.copyWith(livePartialTranscript: event.text);
          }
          break;
        case 'final':
          final txt = event.text.isNotEmpty
              ? event.text
              : state.livePartialTranscript.trim();
          if (!state.isListening) return;
          if (txt.isNotEmpty) {
            _silentRetryCount = 0;
            await _finalizeLiveTranscriptSubmission(
              txt,
              targetLang,
              finalSpeech: event.text.isNotEmpty,
            );
          } else {
            await _handleSilentRecognizerStop();
          }
          break;
        case 'error':
          final partial = event.partialText.isNotEmpty
              ? event.partialText
              : state.livePartialTranscript.trim();
          if (!state.isListening) return;
          if (partial.isNotEmpty) {
            _silentRetryCount = 0;
            await _finalizeLiveTranscriptSubmission(partial, targetLang);
            return;
          }
          final code = event.errorCode;
          // Transient timeout / no-match / busy codes while citizen hasn't spoken yet:
          // cleanly re-arm live speech without recording files or failing.
          if (code == 6 || code == 7 || code == 8) {
            await _handleSilentRecognizerStop(busyDelay: code == 8);
            return;
          }
          await _speechSub?.cancel();
          _speechSub = null;
          await _liveSpeech.cancelListening();
          if (!ref.mounted) return;
          state = state.copyWith(
            isListening: false,
            livePartialTranscript: '',
            agentMood: 'sad',
            errorBanner: code == 9
                ? 'Microphone permission is required for live voice input. Please allow it or type your message.'
                : (event.errorMessage?.trim().isNotEmpty == true
                    ? '${event.errorMessage}. Tap the assistant to retry or type your message.'
                    : 'Speech recognition unavailable right now. Please type your message.'),
          );
          break;
        default:
          break;
      }
    });

    final ok = await _liveSpeech.startListening(languageCode: targetLang);
    if (!ref.mounted) return false;
    if (!ok) {
      await _speechSub?.cancel();
      _speechSub = null;
      state = state.copyWith(
        isListening: false,
        livePartialTranscript: '',
        agentMood: 'sad',
        errorBanner:
            'Could not start live speech recognition. Check microphone permission or type your message.',
      );
      return false;
    }

    state = state.copyWith(
      isListening: true,
      livePartialTranscript: '',
      agentMood: 'neutral',
      clearErrorBanner: true,
    );
    return true;
  }

  Future<void> _handleSilentRecognizerStop({bool busyDelay = false}) async {
    await _speechSub?.cancel();
    _speechSub = null;
    if (!ref.mounted) return;
    state = state.copyWith(
      isListening: false,
      livePartialTranscript: '',
    );
    if (state.is3dAgentVisible &&
        state.liveTalkEnabled &&
        !state.isSending &&
        !state.isSpeaking &&
        _silentRetryCount < 5) {
      _silentRetryCount++;
      _retryListenTimer?.cancel();
      _retryListenTimer =
          Timer(Duration(milliseconds: busyDelay ? 750 : 400), () {
        if (!ref.mounted) return;
        if (state.is3dAgentVisible &&
            state.liveTalkEnabled &&
            !state.isSending &&
            !state.isSpeaking &&
            !state.isListening) {
          unawaited(startListening(resetSilenceRetries: false));
        }
      });
    }
  }

  Future<void> _finalizeLiveTranscriptSubmission(
    String spokenText,
    String targetLang, {
    bool finalSpeech = false,
  }) async {
    if (!state.isListening) return;
    final clean = spokenText.trim();
    _retryListenTimer?.cancel();
    final sub = _speechSub;
    _speechSub = null;
    state = state.copyWith(
      isListening: false,
      livePartialTranscript: '',
    );
    await sub?.cancel();
    if (!ref.mounted || clean.isEmpty) return;

    final userMsg = ChatMessage(
      id: 'MSG-LV-${DateTime.now().microsecondsSinceEpoch}',
      sender: ChatSender.user,
      kind: ChatMessageKind.text,
      timestamp: DateTime.now(),
      text: clean,
      transcript: clean,
      isPending: true,
      isVoiceTurn: true,
    );
    state = state.copyWith(
      messages: <ChatMessage>[...state.messages, userMsg],
      isSending: true,
      isCheckingIntent: true,
      isGrievancePipelineActive: false,
      pendingQueryText: clean,
      agentMood: 'neutral',
      clearErrorBanner: true,
    );
    await _dispatchTextToBackend(
      userMsg,
      speakReply: true,
      explicitLanguage: targetLang,
      finalSpeech: finalSpeech,
      sourceMode: 'VOICE',
    );
  }

  Future<void> cancelListening() async {
    _retryListenTimer?.cancel();
    await _speechSub?.cancel();
    _speechSub = null;
    await _liveSpeech.cancelListening();
    if (!ref.mounted) return;
    state = state.copyWith(
      isListening: false,
      livePartialTranscript: '',
    );
  }

  void _applyChatResponse(
    String userMsgId,
    dynamic data, {
    bool speakReply = false,
  }) {
    String? returnedSession;
    String? botReply;
    String? speakText;
    String? transcript;
    String? returnedIntent;
    String? returnedMood;
    List<AgentTraceStep> parsedSteps = const <AgentTraceStep>[];
    LiveVoiceAnalysis? parsedAnalysis;
    GrievanceDraft? parsedDraft;

    if (data is Map<String, dynamic>) {
      returnedSession = data['session_id']?.toString();
      returnedIntent = data['intent']?.toString();
      returnedMood = data['agent_emotion']?.toString().trim().toLowerCase();
      transcript = (data['transcript'] ??
              data['verbatim_text'] ??
              (data['transcription'] is Map<String, dynamic>
                  ? (data['transcription']
                      as Map<String, dynamic>)['verbatim_text']
                  : null))
          ?.toString();
      botReply = (data['reply'] ??
              data['bot_message'] ??
              data['assistant_message'] ??
              data['message'])
          ?.toString();
      speakText = data['speak_text']?.toString();

      final rawSteps = data['agent_steps'];
      if (rawSteps is List) {
        parsedSteps = rawSteps
            .whereType<Map<String, dynamic>>()
            .map(AgentTraceStep.fromJson)
            .toList(growable: false);
      }

      final rawAnalysis = data['analysis'];
      if (rawAnalysis is Map<String, dynamic>) {
        parsedAnalysis = LiveVoiceAnalysis.fromJson(
          rawAnalysis,
          agentSteps: parsedSteps.isNotEmpty ? parsedSteps : null,
        );
      }

      final rawDraft = data['draft'];
      if (rawDraft is Map<String, dynamic>) {
        parsedDraft = GrievanceDraft.fromJson(
          rawDraft,
          previous: state.activeDraft,
          analysis: rawAnalysis is Map<String, dynamic> ? rawAnalysis : null,
        );
      } else if (data['draft_id'] != null) {
        parsedDraft = GrievanceDraft.fromJson(
          data,
          previous: state.activeDraft,
          analysis: rawAnalysis is Map<String, dynamic> ? rawAnalysis : null,
        );
      }
    }

    final effIntent = returnedIntent ??
        parsedAnalysis?.intent ??
        (parsedDraft != null ? 'grievance' : 'query');
    final isVoiceTurn = state.messages
            .where((m) => m.id == userMsgId)
            .firstOrNull
            ?.isVoiceTurn ==
        true;

    var nextMessages = state.messages.map((m) {
      if (m.id == userMsgId) {
        return m.copyWith(
          isPending: false,
          isFailed: false,
          transcript: transcript ?? m.transcript,
          intent: effIntent,
        );
      }
      return m;
    }).toList();

    final responseText = (botReply ?? '').trim().isNotEmpty
        ? botReply!.trim()
        : (speakText ?? '').trim();
    if (responseText.isNotEmpty) {
      nextMessages.add(
        ChatMessage(
          id: 'MSG-B-${DateTime.now().microsecondsSinceEpoch}',
          sender: ChatSender.bot,
          kind: ChatMessageKind.text,
          timestamp: DateTime.now(),
          text: responseText,
          speakText: speakText?.trim(),
          intent: effIntent,
          analysis: parsedAnalysis,
          agentSteps: parsedSteps,
        ),
      );
    }

    if (parsedDraft != null) {
      // Remove older inline draft bubbles so latest version sits cleanly at the bottom.
      nextMessages =
          nextMessages.where((m) => m.kind != ChatMessageKind.draft).toList();
      nextMessages.add(
        ChatMessage(
          id: 'MSG-DRF-${parsedDraft.draftId}-v${parsedDraft.version}',
          sender: ChatSender.bot,
          kind: ChatMessageKind.draft,
          timestamp: DateTime.now(),
          draftId: parsedDraft.draftId,
          intent: 'grievance',
          analysis: parsedAnalysis,
          agentSteps: parsedSteps,
        ),
      );
    }

    final resolvedMood =
        (returnedMood == 'happy' ||
                returnedMood == 'sad' ||
                returnedMood == 'neutral')
            ? returnedMood!
            : (parsedDraft != null ? 'happy' : 'neutral');

    state = state.copyWith(
      sessionId: returnedSession ?? state.sessionId,
      messages: nextMessages,
      activeDraft: parsedDraft ?? state.activeDraft,
      latestAnalysis: parsedAnalysis ?? state.latestAnalysis,
      isSending: false,
      agentMood: resolvedMood,
      clearIntentTelemetry: true,
      clearConfirmedTicket: parsedDraft != null,
    );

    final toSpeak = (speakText != null && speakText.trim().isNotEmpty)
        ? speakText.trim()
        : (botReply ?? '').trim();
    if ((isVoiceTurn || (speakReply && state.autoSpeakReplies)) &&
        toSpeak.isNotEmpty) {
      final ttsLang = parsedAnalysis?.detectedLanguage ??
          parsedDraft?.language ??
          _effectiveSpeechLang;
      unawaited(readAloud(toSpeak, languageCode: ttsLang));
    }
  }

  /// Patches an open draft using natural language (`POST /api/drafts/{id}/patch`).
  Future<({bool ok, String? reply, String? error})> patchDraftViaChat(
    String draftId,
    String instruction,
  ) async {
    final trimmed = instruction.trim();
    if (trimmed.isEmpty) return (ok: false, reply: null, error: null);

    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      final response = await _api.post<dynamic>(
        '/api/drafts/$draftId/patch',
        data: <String, dynamic>{
          'instruction': trimmed,
          'language': _langCode,
        },
      );
      if (!ref.mounted) return (ok: false, reply: null, error: null);

      final data = response.data;
      String? botReply;
      GrievanceDraft? updatedDraft;
      if (data is Map<String, dynamic>) {
        botReply =
            (data['reply'] ?? data['message'] ?? data['question'])?.toString();
        final rawDraft = data['draft'];
        if (rawDraft is Map<String, dynamic>) {
          updatedDraft = GrievanceDraft.fromJson(
            rawDraft,
            previous: state.activeDraft,
          );
        } else if (data['draft_id'] != null || data['patch'] != null) {
          final merged = <String, dynamic>{
            ...data,
            if (data['patch'] is Map<String, dynamic>)
              ...(data['patch'] as Map<String, dynamic>),
          };
          updatedDraft = GrievanceDraft.fromJson(
            merged,
            previous: state.activeDraft,
          );
        }
      }

      if (updatedDraft != null) {
        _syncDraftIntoMessages(updatedDraft, botNote: botReply);
      }
      state = state.copyWith(isModifying: false);
      return (ok: true, reply: botReply, error: null);
    } on ApiException catch (e) {
      if (!ref.mounted) return (ok: false, reply: null, error: e.message);
      state = state.copyWith(isModifying: false, errorBanner: e.message);
      return (ok: false, reply: null, error: e.message);
    } catch (_) {
      const msg = 'Unable to apply draft update. Please try again.';
      if (ref.mounted) {
        state = state.copyWith(isModifying: false, errorBanner: msg);
      }
      return (ok: false, reply: null, error: msg);
    }
  }

  /// Creates a fresh draft from the Manual Grievance Form (`POST /api/drafts/manual`)
  /// and runs AI Agents + Polish verification cleanly.
  Future<
      ({
        bool ok,
        GrievanceDraft? draft,
        PolishSuggestionResult? polish,
        String? error
      })> createDraftManually({
    String? categoryId,
    required String category,
    String? subcategory,
    required String location,
    DraftLocation? selectedLocation,
    String? ward,
    required DraftUrgency urgency,
    required String description,
    PickedEvidenceImage? pendingPhoto,
  }) async {
    final userMsgId = 'MSG-MAN-${DateTime.now().microsecondsSinceEpoch}';
    final userMsg = ChatMessage(
      id: userMsgId,
      sender: ChatSender.user,
      kind: ChatMessageKind.text,
      timestamp: DateTime.now(),
      text: category.trim().isEmpty
          ? '${description.trim()}\n(${location.trim()})'
          : '${description.trim()}\n($category · ${location.trim()})',
      intent: 'grievance',
      isPending: true,
    );
    state = state.copyWith(
      messages: <ChatMessage>[...state.messages, userMsg],
      isModifying: true,
      isSending: true,
      clearErrorBanner: true,
    );

    try {
      final response = await _api.post<dynamic>(
        '/api/drafts/manual',
        data: <String, dynamic>{
          if (categoryId != null && categoryId.isNotEmpty)
            'category_id': categoryId,
          if (category.trim().isNotEmpty) 'category': category.trim(),
          if (subcategory != null && subcategory.isNotEmpty)
            'subcategory': subcategory,
          'location': location.trim(),
          if (selectedLocation?.label == location.trim())
            ...selectedLocation!.fields,
          if (ward != null && ward.trim().isNotEmpty) 'ward': ward.trim(),
          'urgency': urgency.apiValue,
          'description': description.trim(),
          'session_id': state.sessionId,
          'language': _langCode,
        },
      );
      if (!ref.mounted) {
        return (ok: false, draft: null, polish: null, error: null);
      }

      _applyChatResponse(userMsgId, response.data,
          speakReply: state.autoSpeakReplies);

      final data = response.data;
      PolishSuggestionResult? polish;
      if (data is Map<String, dynamic>) {
        final rawPolish = data['polish'] ?? data['polish_suggestion'];
        if (rawPolish is Map<String, dynamic> &&
            rawPolish['improved'] != null) {
          final rawChanges = rawPolish['changes'];
          polish = PolishSuggestionResult(
            improved: rawPolish['improved'].toString(),
            improvedEn: rawPolish['improved_en']?.toString(),
            changes: rawChanges is List
                ? rawChanges.map((e) => e.toString()).toList(growable: false)
                : const <String>[],
          );
        }
      }

      final created = state.activeDraft;
      if (pendingPhoto != null && created != null) {
        await attachEvidenceImage(created.draftId, pendingPhoto);
      }

      if (ref.mounted) {
        state = state.copyWith(isModifying: false, isSending: false);
      }
      return (ok: true, draft: state.activeDraft, polish: polish, error: null);
    } on ApiException catch (e) {
      if (!ref.mounted) {
        return (ok: false, draft: null, polish: null, error: e.message);
      }
      _markMessageFailed(userMsgId, e.message,
          isOffline: e.isNetworkError || e.isTimeout);
      state = state.copyWith(
          isModifying: false, isSending: false, errorBanner: e.message);
      return (ok: false, draft: null, polish: null, error: e.message);
    } catch (_) {
      const msg = 'Unable to submit manual report right now.';
      if (ref.mounted) {
        _markMessageFailed(userMsgId, msg, isOffline: true);
        state = state.copyWith(
            isModifying: false, isSending: false, errorBanner: msg);
      }
      return (ok: false, draft: null, polish: null, error: msg);
    }
  }

  void requestCurrentLocation() {
    state = state.copyWith(locationRequest: state.locationRequest + 1);
  }

  Future<void> saveDraftLocation(
      GrievanceDraft draft, DraftLocation location) async {
    if (state.activeDraft?.draftId != draft.draftId ||
        state.isModifying ||
        state.isConfirming ||
        state.activeDraft?.isCancelled == true) {
      return;
    }
    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      final response = await _api.put<dynamic>('/api/drafts/${draft.draftId}',
          data: {'location': location.label, ...location.fields});
      if (!ref.mounted || state.activeDraft?.draftId != draft.draftId) return;
      final updated = GrievanceDraft.fromJson(
          response.data['draft'] as Map<String, dynamic>);
      _syncDraftIntoMessages(updated);
    } on ApiException catch (error) {
      if (ref.mounted) state = state.copyWith(errorBanner: error.message);
    } catch (_) {
      if (ref.mounted) {
        state = state.copyWith(
            errorBanner: 'Unable to save location. Please retry.');
      }
    } finally {
      if (ref.mounted) state = state.copyWith(isModifying: false);
    }
  }

  /// Saves direct field edits (`PUT /api/drafts/{id}`) and optionally returns polish suggestion.
  Future<({bool ok, PolishSuggestionResult? polish, String? error})>
      updateDraftManually(
    String draftId, {
    required String category,
    String? subcategory,
    required String location,
    DraftLocation? selectedLocation,
    String? ward,
    required DraftUrgency urgency,
    required String description,
    List<String>? missingDetails,
  }) async {
    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      final response = await _api.put<dynamic>(
        '/api/drafts/$draftId',
        data: <String, dynamic>{
          'category': category,
          if (subcategory != null && subcategory.isNotEmpty)
            'subcategory': subcategory,
          'location': location.trim(),
          if (selectedLocation?.label == location.trim())
            ...selectedLocation!.fields,
          if (ward != null && ward.trim().isNotEmpty) 'ward': ward.trim(),
          'urgency': urgency.apiValue,
          'description': description.trim(),
          if (missingDetails != null) 'missing_details': missingDetails,
          'language': _langCode,
        },
      );
      if (!ref.mounted) return (ok: false, polish: null, error: null);

      final data = response.data;
      GrievanceDraft? updatedDraft;
      PolishSuggestionResult? polish;

      if (data is Map<String, dynamic>) {
        final rawDraft = data['draft'];
        if (rawDraft is Map<String, dynamic>) {
          updatedDraft = GrievanceDraft.fromJson(
            rawDraft,
            previous: state.activeDraft,
          );
        } else {
          updatedDraft = GrievanceDraft.fromJson(
            data,
            previous: state.activeDraft,
          );
        }
        final rawPolish = data['polish'] ?? data['polish_suggestion'];
        if (rawPolish is Map<String, dynamic> &&
            rawPolish['improved'] != null) {
          final rawChanges = rawPolish['changes'];
          polish = PolishSuggestionResult(
            improved: rawPolish['improved'].toString(),
            improvedEn: rawPolish['improved_en']?.toString(),
            changes: rawChanges is List
                ? rawChanges.map((e) => e.toString()).toList(growable: false)
                : const <String>[],
          );
        }
      }

      if (updatedDraft != null) {
        _syncDraftIntoMessages(updatedDraft);
      }
      state = state.copyWith(isModifying: false);
      return (ok: true, polish: polish, error: null);
    } on ApiException catch (e) {
      if (!ref.mounted) return (ok: false, polish: null, error: e.message);
      state = state.copyWith(isModifying: false, errorBanner: e.message);
      return (ok: false, polish: null, error: e.message);
    } catch (_) {
      const msg = 'Unable to save draft edits right now.';
      if (ref.mounted) {
        state = state.copyWith(isModifying: false, errorBanner: msg);
      }
      return (ok: false, polish: null, error: msg);
    }
  }

  /// Requests AI grammar & clarity polish (`POST /api/drafts/{id}/polish`).
  Future<({PolishSuggestionResult? result, String? error})> polishDraftText(
    String draftId, {
    required String text,
    required String language,
  }) async {
    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      final response = await _api.post<dynamic>(
        '/api/drafts/$draftId/polish',
        data: <String, dynamic>{
          'text': text.trim(),
          'description': text.trim(),
          'language': language,
        },
      );
      if (!ref.mounted) return (result: null, error: null);
      state = state.copyWith(isModifying: false);

      final data = response.data;
      if (data is Map<String, dynamic>) {
        final improved =
            (data['improved'] ?? data['improved_text'] ?? data['polished'])
                ?.toString();
        if (improved != null && improved.trim().isNotEmpty) {
          final rawChanges = data['changes'];
          return (
            result: PolishSuggestionResult(
              improved: improved.trim(),
              improvedEn: data['improved_en']?.toString(),
              changes: rawChanges is List
                  ? rawChanges.map((e) => e.toString()).toList(growable: false)
                  : const <String>[],
            ),
            error: null,
          );
        }
      }
      return (result: null, error: 'No improved wording returned.');
    } on ApiException catch (e) {
      if (!ref.mounted) return (result: null, error: e.message);
      state = state.copyWith(isModifying: false, errorBanner: e.message);
      return (result: null, error: e.message);
    } catch (_) {
      const msg = 'Unable to reach AI polish service.';
      if (ref.mounted) {
        state = state.copyWith(isModifying: false, errorBanner: msg);
      }
      return (result: null, error: msg);
    }
  }

  /// Compresses & uploads evidence directly via `POST /api/drafts/{id}/attachments?analyse=true`
  /// (and falls back cleanly to `POST /api/media/upload` if needed).
  Future<bool> attachEvidenceImage(
    String draftId,
    PickedEvidenceImage picked,
  ) async {
    state = state.copyWith(isUploadingPhoto: true, clearErrorBanner: true);
    try {
      Response<dynamic>? attachRes;
      try {
        attachRes = await _api.uploadMultipart<dynamic>(
          '/api/drafts/$draftId/attachments?analyse=true',
          files: <MultipartFileEntry>[
            MultipartFileEntry(
              fieldName: 'file',
              filename: picked.filename,
              bytes: picked.bytes,
              contentType: DioMediaType.parse('image/jpeg'),
            ),
          ],
        );
      } on ApiException catch (e) {
        if (e.statusCode == 404 || e.statusCode == 405) {
          attachRes = await _api.uploadMultipart<dynamic>(
            '/api/media/upload',
            fields: <String, dynamic>{'draft_id': draftId},
            files: <MultipartFileEntry>[
              MultipartFileEntry(
                fieldName: 'file',
                filename: picked.filename,
                bytes: picked.bytes,
                contentType: DioMediaType.parse('image/jpeg'),
              ),
            ],
          );
        } else {
          rethrow;
        }
      }
      if (!ref.mounted) return false;

      final resData = attachRes.data is Map<String, dynamic>
          ? attachRes.data as Map<String, dynamic>
          : <String, dynamic>{};

      final attMap = resData['attachment'] is Map<String, dynamic>
          ? resData['attachment'] as Map<String, dynamic>
          : resData;

      final DraftAttachment newAtt = DraftAttachment.fromJson(attMap).copyWith(
        filename: picked.filename,
        sizeBytes: picked.bytes.length,
        localBytes: picked.bytes,
        assetPath: picked.assetPath,
      );
      if (newAtt.attId.isEmpty) {
        state = state.copyWith(
          isUploadingPhoto: false,
          errorBanner:
              'The server did not return an attachment reference. The photo was not added.',
        );
        return false;
      }

      if (resData['draft'] is Map<String, dynamic>) {
        final serverDraft = GrievanceDraft.fromJson(
          resData['draft'] as Map<String, dynamic>,
          previous: state.activeDraft,
        );
        final updatedAtts = serverDraft.attachments.map((a) {
          if (a.attId == newAtt.attId) return newAtt;
          return a;
        }).toList(growable: false);
        _syncDraftIntoMessages(
          serverDraft.copyWith(
            attachments: updatedAtts.isNotEmpty
                ? updatedAtts
                : <DraftAttachment>[newAtt],
            changedFields: const <String>['photos'],
          ),
        );
      } else {
        final current = state.activeDraft;
        if (current != null && current.draftId == draftId) {
          final updated = current.copyWith(
            attachments: <DraftAttachment>[...current.attachments, newAtt],
            changedFields: <String>[
              ...current.changedFields.where((f) => f != 'photos'),
              'photos',
            ],
          );
          _syncDraftIntoMessages(updated);
        }
      }

      state = state.copyWith(isUploadingPhoto: false);
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(isUploadingPhoto: false, errorBanner: e.message);
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isUploadingPhoto: false,
        errorBanner: 'Unable to upload evidence photo.',
      );
      return false;
    }
  }

  Future<void> removeAttachment(String draftId, String attId) async {
    final current = state.activeDraft;
    if (current != null && current.draftId == draftId) {
      final filtered =
          current.attachments.where((a) => a.attId != attId).toList();
      _syncDraftIntoMessages(current.copyWith(attachments: filtered));
    }
    try {
      await _api.delete<dynamic>('/api/drafts/$draftId/attachments/$attId');
    } catch (_) {
      // Safe non-fatal fallback if already detached.
    }
  }

  void updateAttachmentMetadata(String draftId, DraftAttachment updatedAtt) {
    final current = state.activeDraft;
    if (current == null || current.draftId != draftId) return;
    final list = current.attachments
        .map((a) => a.attId == updatedAtt.attId ? updatedAtt : a)
        .toList(growable: false);
    state = state.copyWith(activeDraft: current.copyWith(attachments: list));
  }

  /// Citizen Confirmation Gate (`POST /api/drafts/{id}/confirm`) turning `DRF-...` into `GRV-...`.
  Future<String?> confirmDraft(String draftId) async {
    if (state.isConfirming ||
        state.isModifying ||
        _openDraft?.draftId != draftId) {
      return null;
    }
    state = state.copyWith(isConfirming: true, clearErrorBanner: true);
    try {
      final response = await _api.post<dynamic>(
        '/api/drafts/$draftId/confirm',
        data: const <String, dynamic>{
          'submit_anyway': true,
          'confirmed_by_citizen': true,
        },
      );
      if (!ref.mounted) return null;

      final data = response.data;
      String ticketId = '';
      String department = 'Assigned Department';
      GrievanceTicket? createdTicket;

      if (data is Map<String, dynamic>) {
        final rawTicket = data['ticket'];
        if (rawTicket is Map<String, dynamic>) {
          createdTicket = GrievanceTicket.fromJson(rawTicket);
          ticketId = createdTicket.ticketId;
          if (createdTicket.department.isNotEmpty) {
            department = createdTicket.department;
          }
        } else {
          ticketId =
              (data['ticket_id'] ?? data['id'] ?? data['grievance_id'] ?? '')
                  .toString();
          department = (data['department'] ??
                  data['responsible_department'] ??
                  department)
              .toString();
          if (ticketId.isNotEmpty) {
            createdTicket = GrievanceTicket.fromJson(<String, dynamic>{
              ...data,
              'ticket_id': ticketId,
              'department': department,
              'category': state.activeDraft?.category ?? 'General',
              'location': state.activeDraft?.location ?? '',
              'description': state.activeDraft?.description ?? '',
            });
          }
        }
      }

      if (ticketId.isNotEmpty && createdTicket == null) {
        createdTicket = GrievanceTicket.fromJson(<String, dynamic>{
          'ticket_id': ticketId,
          'status': 'RECEIVED',
          'department': department,
          'category': state.activeDraft?.category ?? 'General',
          'subcategory': state.activeDraft?.subcategory ?? '',
          'description': state.activeDraft?.description ?? '',
          'complaint_text': state.activeDraft?.description ?? '',
          'location': state.activeDraft?.location ?? '',
          'broad_location_taluka': state.activeDraft?.broadLocationTaluka ?? '',
          'broad_location_locality':
              state.activeDraft?.broadLocationLocality ?? '',
          'priority_band': state.activeDraft?.urgency.apiValue ?? 'MEDIUM',
        });
      }

      if (createdTicket != null) {
        ref.read(dashboardProvider.notifier).upsertTicket(createdTicket);
      }

      if (ticketId.isEmpty) {
        state = state.copyWith(
            isConfirming: false,
            agentMood: 'sad',
            errorBanner:
                'No ticket number returned. Check your history before retrying.');
        return null;
      }
      final resolvedTicketId = ticketId;
      final confirmedDraft = state.activeDraft?.copyWith(status: 'CONFIRMED');
      final alreadyHasCard = state.messages.any(
        (m) =>
            m.kind == ChatMessageKind.ticket && m.ticketId == resolvedTicketId,
      );
      final nextMessages = <ChatMessage>[
        ...state.messages,
        if (!alreadyHasCard)
          ChatMessage(
            id: 'MSG-TKT-${DateTime.now().microsecondsSinceEpoch}',
            sender: ChatSender.bot,
            kind: ChatMessageKind.ticket,
            timestamp: DateTime.now(),
            ticketId: resolvedTicketId,
            department: department,
            draftId: draftId,
            liveTicket: createdTicket,
          ),
      ];

      state = state.copyWith(
        activeDraft: confirmedDraft,
        confirmedTicketId: resolvedTicketId,
        confirmedDepartment: department,
        messages: nextMessages,
        isConfirming: false,
        agentMood: 'happy',
      );

      final notif = CitizenNotification(
        id: 'NOTIF-$resolvedTicketId-CREATED',
        title: '$resolvedTicketId · Submitted',
        body: 'Routed to $department',
        ticketId: resolvedTicketId,
        unread: true,
        createdAt: DateTime.now(),
      );
      ref.read(dashboardProvider.notifier).pushIncomingNotification(notif);
      if (ref.read(authProvider).user?.channels['push'] != false) {
        unawaited(
          ref.read(notificationServiceProvider).showLocalNotification(
                dedupeKey: notif.id,
                title: notif.title,
                body: notif.body,
                ticketId: resolvedTicketId,
              ),
        );
      }

      unawaited(ref.read(dashboardProvider.notifier).refresh());
      return state.confirmedTicketId;
    } on ApiException catch (e) {
      if (!ref.mounted) return null;
      state = state.copyWith(
        isConfirming: false,
        agentMood: 'sad',
        errorBanner: e.message,
      );
      return null;
    } catch (_) {
      if (!ref.mounted) return null;
      state = state.copyWith(
        isConfirming: false,
        agentMood: 'sad',
        errorBanner: 'Unable to submit grievance right now. Please try again.',
      );
      return null;
    }
  }

  /// Cancels draft (`POST /api/drafts/{id}/cancel`), marking it cancelled cleanly.
  Future<bool> cancelDraft(String draftId) async {
    if (state.isConfirming ||
        state.isModifying ||
        _openDraft?.draftId != draftId) {
      return false;
    }
    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      await _api.post<dynamic>(
        '/api/drafts/$draftId/cancel',
        data: const <String, dynamic>{'reason': 'Cancelled by citizen'},
      );
      if (!ref.mounted) return false;
      final cancelled = state.activeDraft?.copyWith(status: 'CANCELLED');
      final nextMessages = <ChatMessage>[
        ...state.messages.where((m) => m.kind != ChatMessageKind.draft),
        ChatMessage(
          id: 'MSG-CAN-${DateTime.now().microsecondsSinceEpoch}',
          sender: ChatSender.system,
          kind: ChatMessageKind.text,
          timestamp: DateTime.now(),
          text: '$draftId cancelled',
        ),
      ];
      state = state.copyWith(
        activeDraft: cancelled,
        messages: nextMessages,
        isModifying: false,
      );
      return true;
    } on ApiException catch (e) {
      if (!ref.mounted) return false;
      state = state.copyWith(isModifying: false, errorBanner: e.message);
      return false;
    } catch (_) {
      if (!ref.mounted) return false;
      state = state.copyWith(
        isModifying: false,
        errorBanner: 'Unable to cancel draft.',
      );
      return false;
    }
  }

  /// Marks optional photo prompt declined on [draftId] so citizen can continue cleanly.
  Future<void> skipOptionalPhoto(String draftId) async {
    final current = state.activeDraft;
    if (current != null && current.draftId == draftId) {
      final filtered =
          current.missingDetails.where((m) => m != 'photo_optional').toList();
      _syncDraftIntoMessages(
        current.copyWith(missingDetails: filtered, photoDeclined: true),
      );
    }
    try {
      await _api.post<dynamic>('/api/drafts/$draftId/skip-photo');
    } catch (_) {
      // Optimistic decline preserves flow even if network blips.
    }
  }

  /// Refreshes authoritative status, priority, and attachments for a ticket rendered in chat.
  Future<GrievanceTicket?> refreshTicketForChat(String ticketId) async {
    if (ticketId.trim().isEmpty) return null;
    try {
      final response = await _api.get<dynamic>('/api/grievances/$ticketId');
      if (!ref.mounted) return null;
      final data = response.data;
      final rawTicket = data is Map<String, dynamic>
          ? (data['ticket'] is Map<String, dynamic>
              ? data['ticket'] as Map<String, dynamic>
              : data)
          : null;
      if (rawTicket == null) return null;
      final fresh = GrievanceTicket.fromJson(rawTicket);
      ref.read(dashboardProvider.notifier).upsertTicket(fresh);
      final updatedMsgs = state.messages.map((m) {
        if (m.kind == ChatMessageKind.ticket && m.ticketId == fresh.ticketId) {
          return m.copyWith(
            liveTicket: fresh,
            department:
                fresh.department.isNotEmpty ? fresh.department : m.department,
          );
        }
        return m;
      }).toList(growable: false);
      state = state.copyWith(messages: updatedMsgs);
      return fresh;
    } catch (_) {
      return null;
    }
  }

  void unlockAudioGesture() {
    _liveSpeech.unlockAudioGesture();
  }

  Future<void> open3dAgentDock({bool autoListen = true}) async {
    _liveSpeech.unlockAudioGesture();
    _silentRetryCount = 0;
    state = state.copyWith(
      is3dAgentVisible: true,
      agentMood: 'neutral',
      clearErrorBanner: true,
    );
    if (autoListen && !state.isListening && !state.isSending) {
      await startListening();
    }
  }

  Future<void> close3dAgentDock() async {
    _retryListenTimer?.cancel();
    if (state.isListening) {
      await cancelListening();
    }
    await stopSpeaking();
    if (!ref.mounted) return;
    state = state.copyWith(is3dAgentVisible: false);
  }

  Future<void> toggle3dAgentDock({bool autoListen = true}) async {
    if (state.is3dAgentVisible) {
      await close3dAgentDock();
    } else {
      await open3dAgentDock(autoListen: autoListen);
    }
  }

  void toggleLiveTalk() {
    if (state.liveTalkEnabled && state.isListening) {
      unawaited(cancelListening());
    }
    state = state.copyWith(liveTalkEnabled: !state.liveTalkEnabled);
  }

  Future<void> readAloud(String text, {String? languageCode}) async {
    final clean = text.trim();
    if (clean.isEmpty) return;
    _liveSpeech.unlockAudioGesture();
    final targetLang = languageCode ??
        state.latestAnalysis?.detectedLanguage ??
        state.activeDraft?.language ??
        _langCode;
    final requestToken = ++_speakRequestToken;
    _completePendingSpeech();
    await _hardware.stopSpeaking();
    if (!ref.mounted || requestToken != _speakRequestToken) return;

    state = state.copyWith(isSpeaking: true);
    try {
      await _hardware.speakText(clean, languageCode: targetLang);
    } finally {
      if (ref.mounted && requestToken == _speakRequestToken) {
        state = state.copyWith(isSpeaking: false);
      }
    }
  }

  void _syncDraftIntoMessages(GrievanceDraft updatedDraft, {String? botNote}) {
    final cleaned =
        state.messages.where((m) => m.kind != ChatMessageKind.draft).toList();
    if (botNote != null && botNote.trim().isNotEmpty) {
      cleaned.add(
        ChatMessage(
          id: 'MSG-B-${DateTime.now().microsecondsSinceEpoch}',
          sender: ChatSender.bot,
          kind: ChatMessageKind.text,
          timestamp: DateTime.now(),
          text: botNote.trim(),
        ),
      );
    }
    cleaned.add(
      ChatMessage(
        id: 'MSG-DRF-${updatedDraft.draftId}-v${updatedDraft.version}',
        sender: ChatSender.bot,
        kind: ChatMessageKind.draft,
        timestamp: DateTime.now(),
        draftId: updatedDraft.draftId,
      ),
    );
    state = state.copyWith(
      activeDraft: updatedDraft,
      messages: cleaned,
    );
  }
}

final chatProvider =
    NotifierProvider<ChatNotifier, ChatState>(ChatNotifier.new);
