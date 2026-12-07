import 'dart:async';
import 'dart:io';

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
    this.activeDraft,
    this.confirmedTicketId,
    this.confirmedDepartment,
    this.categories = const <CategoryOption>[],
    this.isSending = false,
    this.isRecording = false,
    this.isLiveStreaming = false,
    this.livePartialTranscript = '',
    this.speechLangCode = 'auto',
    this.autoSpeakReplies = true,
    this.isSpeaking = false,
    this.latestAnalysis,
    this.recordingSeconds = 0,
    this.waveformLevels = const <double>[0.25, 0.45, 0.3, 0.6, 0.4, 0.5, 0.3],
    this.isModifying = false,
    this.isConfirming = false,
    this.isUploadingPhoto = false,
    this.playingMessageId,
    this.errorBanner,
  });

  final String sessionId;
  final List<ChatMessage> messages;
  final GrievanceDraft? activeDraft;
  final String? confirmedTicketId;
  final String? confirmedDepartment;
  final List<CategoryOption> categories;
  final bool isSending;
  final bool isRecording;
  final bool isLiveStreaming;
  final String livePartialTranscript;
  final String speechLangCode;
  final bool autoSpeakReplies;
  final bool isSpeaking;
  final LiveVoiceAnalysis? latestAnalysis;
  final int recordingSeconds;
  final List<double> waveformLevels;
  final bool isModifying;
  final bool isConfirming;
  final bool isUploadingPhoto;
  final String? playingMessageId;
  final String? errorBanner;

  ChatState copyWith({
    String? sessionId,
    List<ChatMessage>? messages,
    GrievanceDraft? activeDraft,
    bool clearDraft = false,
    String? confirmedTicketId,
    bool clearConfirmedTicket = false,
    String? confirmedDepartment,
    List<CategoryOption>? categories,
    bool? isSending,
    bool? isRecording,
    bool? isLiveStreaming,
    String? livePartialTranscript,
    String? speechLangCode,
    bool? autoSpeakReplies,
    bool? isSpeaking,
    LiveVoiceAnalysis? latestAnalysis,
    bool clearLatestAnalysis = false,
    int? recordingSeconds,
    List<double>? waveformLevels,
    bool? isModifying,
    bool? isConfirming,
    bool? isUploadingPhoto,
    String? playingMessageId,
    bool clearPlayingMessage = false,
    String? errorBanner,
    bool clearErrorBanner = false,
  }) {
    return ChatState(
      sessionId: sessionId ?? this.sessionId,
      messages: messages ?? this.messages,
      activeDraft: clearDraft ? null : (activeDraft ?? this.activeDraft),
      confirmedTicketId: clearConfirmedTicket
          ? null
          : (confirmedTicketId ?? this.confirmedTicketId),
      confirmedDepartment: clearConfirmedTicket
          ? null
          : (confirmedDepartment ?? this.confirmedDepartment),
      categories: categories ?? this.categories,
      isSending: isSending ?? this.isSending,
      isRecording: isRecording ?? this.isRecording,
      isLiveStreaming: isLiveStreaming ?? this.isLiveStreaming,
      livePartialTranscript: livePartialTranscript ?? this.livePartialTranscript,
      speechLangCode: speechLangCode ?? this.speechLangCode,
      autoSpeakReplies: autoSpeakReplies ?? this.autoSpeakReplies,
      isSpeaking: isSpeaking ?? this.isSpeaking,
      latestAnalysis: clearLatestAnalysis
          ? null
          : (latestAnalysis ?? this.latestAnalysis),
      recordingSeconds: recordingSeconds ?? this.recordingSeconds,
      waveformLevels: waveformLevels ?? this.waveformLevels,
      isModifying: isModifying ?? this.isModifying,
      isConfirming: isConfirming ?? this.isConfirming,
      isUploadingPhoto: isUploadingPhoto ?? this.isUploadingPhoto,
      playingMessageId: clearPlayingMessage
          ? null
          : (playingMessageId ?? this.playingMessageId),
      errorBanner:
          clearErrorBanner ? null : (errorBanner ?? this.errorBanner),
    );
  }
}

/// Manages Voice Chat conversational intake, recording, TTS,
/// Draft extraction/patch/polish/evidence, and Citizen Confirmation Gate.
class ChatNotifier extends Notifier<ChatState> {
  Timer? _recTimer;
  final LiveSpeechChannel _liveSpeech = LiveSpeechChannel();
  StreamSubscription<LiveSpeechEvent>? _speechSub;
  Completer<String?>? _speechFinalCompleter;
  bool _nativeSpeechDisabledForSession = false;

  static const List<CategoryOption> _fallbackCategories = <CategoryOption>[
    CategoryOption(
      categoryId: 'C001',
      category: 'Roads & Infrastructure',
      subcategory: 'Potholes / damaged roads',
      responsibleDepartment: 'Public Works Department',
    ),
    CategoryOption(
      categoryId: 'C002',
      category: 'Water Supply',
      subcategory: 'Pipeline leakage',
      responsibleDepartment: 'Water Supply Department',
    ),
    CategoryOption(
      categoryId: 'C003',
      category: 'Sanitation and Waste',
      subcategory: 'Missed waste collection',
      responsibleDepartment: 'Sanitation Department',
    ),
    CategoryOption(
      categoryId: 'C004',
      category: 'Electricity',
      subcategory: 'Streetlight not working',
      responsibleDepartment: 'Electrical Department',
    ),
    CategoryOption(
      categoryId: 'C005',
      category: 'Public Safety',
      subcategory: 'Civic safety / harassment',
      responsibleDepartment: 'Safety Cell',
      sensitive: true,
    ),
  ];

  @override
  ChatState build() {
    ref.onDispose(() {
      _recTimer?.cancel();
      unawaited(_speechSub?.cancel());
      unawaited(_liveSpeech.cancelListening());
    });
    return ChatState(
      sessionId: _newSessionId(),
      categories: _fallbackCategories,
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

  Future<void> stopSpeaking() async {
    await _hardware.stopSpeaking();
    if (ref.mounted) {
      state = state.copyWith(isSpeaking: false);
    }
  }

  static String _newSessionId() {
    final ts = DateTime.now().millisecondsSinceEpoch.toRadixString(36).toUpperCase();
    return 'SES-$ts';
  }

  void clearErrorBanner() {
    if (state.errorBanner != null) {
      state = state.copyWith(clearErrorBanner: true);
    }
  }

  void startNewSession() {
    _recTimer?.cancel();
    state = ChatState(
      sessionId: _newSessionId(),
      categories: state.categories,
    );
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
      if (parsed.isNotEmpty) {
        state = state.copyWith(categories: parsed);
      }
    } catch (_) {
      // Keep fallback categories gracefully if offline.
    }
  }

  Future<void> sendTextMessage(String rawText) async {
    final text = rawText.trim();
    if (text.isEmpty || state.isSending) return;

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
      clearErrorBanner: true,
    );

    await _dispatchTextToBackend(userMsg);
  }

  Future<void> retryFailedMessage(ChatMessage failed) async {
    if (state.isSending) return;
    final updated = state.messages.map((m) {
      if (m.id == failed.id) {
        return m.copyWith(isPending: true, isFailed: false, queuedOffline: false);
      }
      return m;
    }).toList(growable: false);
    state = state.copyWith(
      messages: updated,
      isSending: true,
      clearErrorBanner: true,
    );
    await _dispatchTextToBackend(failed.copyWith(isPending: true, isFailed: false));
  }

  Future<void> _dispatchTextToBackend(
    ChatMessage userMsg, {
    bool speakReply = false,
    String? explicitLanguage,
    String sourceMode = 'TEXT',
  }) async {
    try {
      final response = await _api.post<dynamic>(
        '/api/chat/message',
        data: <String, dynamic>{
          'session_id': state.sessionId,
          'message': userMsg.text,
          'text': userMsg.text,
          'language': explicitLanguage ?? _effectiveSpeechLang,
          'source_mode': sourceMode,
          if (state.activeDraft != null && !state.activeDraft!.isCancelled)
            'draft_id': state.activeDraft!.draftId,
        },
      );
      if (!ref.mounted) return;
      _applyChatResponse(userMsg.id, response.data, speakReply: speakReply);
    } on ApiException catch (e) {
      if (!ref.mounted) return;
      _markMessageFailed(userMsg.id, e.message, isOffline: e.isNetworkError || e.isTimeout);
    } catch (_) {
      if (!ref.mounted) return;
      _markMessageFailed(
        userMsg.id,
        'Unable to reach assistant. Check your connection and retry.',
        isOffline: true,
      );
    }
  }

  void _markMessageFailed(String msgId, String reason, {bool isOffline = false}) {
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
      errorBanner: reason,
    );
  }

  Future<bool> startRecording() async {
    if (state.isRecording || state.isSending) return false;
    await stopSpeaking();

    final liveSupported =
        !_nativeSpeechDisabledForSession && await _liveSpeech.isAvailable();
    if (!ref.mounted) return false;

    if (liveSupported) {
      final startedLive = await _startLiveSpeechRecognizer();
      if (startedLive) return true;
    }
    return _startHardwareAudioRecorder();
  }

  Future<bool> _startLiveSpeechRecognizer() async {
    await _speechSub?.cancel();
    _speechFinalCompleter = Completer<String?>();
    final targetLang = _effectiveSpeechLang;

    _speechSub = _liveSpeech.events().listen((event) async {
      if (!ref.mounted) return;
      switch (event.type) {
        case 'rms':
          if (state.isRecording && state.isLiveStreaming) {
            state = state.copyWith(
              waveformLevels: <double>[
                ...state.waveformLevels.skip(1),
                event.rmsLevel,
              ],
            );
          }
          break;
        case 'partial':
          if (event.text.isNotEmpty) {
            state = state.copyWith(livePartialTranscript: event.text);
          }
          break;
        case 'final':
          final txt = event.text.isNotEmpty
              ? event.text
              : state.livePartialTranscript.trim();
          if (_speechFinalCompleter != null &&
              !_speechFinalCompleter!.isCompleted) {
            _speechFinalCompleter!.complete(txt);
          }
          if (state.isRecording && state.isLiveStreaming && txt.isNotEmpty) {
            await _finalizeLiveTranscriptSubmission(txt, targetLang);
          }
          break;
        case 'error':
          final partial = event.partialText.isNotEmpty
              ? event.partialText
              : state.livePartialTranscript.trim();
          if (partial.isNotEmpty) {
            if (_speechFinalCompleter != null &&
                !_speechFinalCompleter!.isCompleted) {
              _speechFinalCompleter!.complete(partial);
            }
            if (state.isRecording && state.isLiveStreaming) {
              await _finalizeLiveTranscriptSubmission(partial, targetLang);
            }
          } else {
            // Native SpeechRecognizer unavailable or errored cleanly before any speech -> fall back to audio recorder
            if (_speechFinalCompleter != null &&
                !_speechFinalCompleter!.isCompleted) {
              _speechFinalCompleter!.complete(null);
            }
            if (state.isRecording && state.isLiveStreaming) {
              _recTimer?.cancel();
              await _speechSub?.cancel();
              _speechSub = null;
              await _liveSpeech.cancelListening();
              // Error codes 3 (audio), 5 (client), 9 (permissions) on vendor stubs -> prefer Whisper recorder fallback.
              if (event.errorCode == 3 || event.errorCode == 5) {
                _nativeSpeechDisabledForSession = true;
              }
              state = state.copyWith(
                isRecording: false,
                isLiveStreaming: false,
                livePartialTranscript: '',
                recordingSeconds: 0,
              );
              await _startHardwareAudioRecorder();
            }
          }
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
      return false;
    }

    state = state.copyWith(
      isRecording: true,
      isLiveStreaming: true,
      livePartialTranscript: '',
      recordingSeconds: 0,
      clearErrorBanner: true,
    );

    _recTimer?.cancel();
    _recTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!ref.mounted || !state.isRecording) {
        timer.cancel();
        return;
      }
      state = state.copyWith(recordingSeconds: state.recordingSeconds + 1);
    });
    return true;
  }

  Future<bool> _startHardwareAudioRecorder() async {
    final started = await _hardware.startRecording();
    if (!ref.mounted) return false;

    if (!started) {
      state = state.copyWith(
        errorBanner:
            'Microphone unavailable or permission denied. Please type your complaint instead.',
      );
      return false;
    }

    state = state.copyWith(
      isRecording: true,
      isLiveStreaming: false,
      livePartialTranscript: '',
      recordingSeconds: 0,
      clearErrorBanner: true,
    );

    _recTimer?.cancel();
    _recTimer = Timer.periodic(const Duration(milliseconds: 500), (timer) async {
      if (!ref.mounted || !state.isRecording) {
        timer.cancel();
        return;
      }
      final amp = await _hardware.readNormalizedAmplitude();
      if (!ref.mounted) return;
      final nextLevels = <double>[...state.waveformLevels.skip(1), amp];
      final nextSecs =
          timer.tick % 2 == 0 ? state.recordingSeconds + 1 : state.recordingSeconds;
      state = state.copyWith(
        recordingSeconds: nextSecs,
        waveformLevels: nextLevels,
      );
    });
    return true;
  }

  Future<void> _finalizeLiveTranscriptSubmission(
    String spokenText,
    String targetLang,
  ) async {
    _recTimer?.cancel();
    await _speechSub?.cancel();
    _speechSub = null;
    final clean = spokenText.trim();
    state = state.copyWith(
      isRecording: false,
      isLiveStreaming: false,
      livePartialTranscript: '',
      recordingSeconds: 0,
    );
    if (clean.isEmpty) {
      state = state.copyWith(
        errorBanner: 'No clear speech captured. Please speak clearly or type.',
      );
      return;
    }

    final userMsg = ChatMessage(
      id: 'MSG-LV-${DateTime.now().microsecondsSinceEpoch}',
      sender: ChatSender.user,
      kind: ChatMessageKind.text,
      timestamp: DateTime.now(),
      text: clean,
      transcript: clean,
      isPending: true,
    );
    state = state.copyWith(
      messages: <ChatMessage>[...state.messages, userMsg],
      isSending: true,
      clearErrorBanner: true,
    );
    await _dispatchTextToBackend(
      userMsg,
      speakReply: true,
      explicitLanguage: targetLang,
      sourceMode: 'VOICE',
    );
  }

  Future<void> cancelRecording() async {
    _recTimer?.cancel();
    if (state.isLiveStreaming) {
      await _speechSub?.cancel();
      _speechSub = null;
      await _liveSpeech.cancelListening();
    } else {
      await _hardware.cancelRecording();
    }
    if (!ref.mounted) return;
    state = state.copyWith(
      isRecording: false,
      isLiveStreaming: false,
      livePartialTranscript: '',
      recordingSeconds: 0,
    );
  }

  Future<void> stopAndSendRecording() async {
    if (state.isLiveStreaming) {
      final partialBeforeStop = state.livePartialTranscript.trim();
      final nativePartial = await _liveSpeech.stopListening();
      String? resolved;
      try {
        resolved = await _speechFinalCompleter?.future.timeout(
          const Duration(milliseconds: 1400),
          onTimeout: () => null,
        );
      } catch (_) {
        resolved = null;
      }
      if (!ref.mounted) return;
      if (!state.isRecording) {
        // Already submitted by onResults callback while waiting.
        return;
      }
      final candidate = (resolved != null && resolved.trim().isNotEmpty)
          ? resolved.trim()
          : (nativePartial.isNotEmpty ? nativePartial : partialBeforeStop);
      if (candidate.isNotEmpty) {
        await _finalizeLiveTranscriptSubmission(
          candidate,
          _effectiveSpeechLang,
        );
        return;
      }
      await cancelRecording();
      state = state.copyWith(
        errorBanner:
            'No speech recognized. Please speak clearly in English, Hindi, or Marathi.',
      );
      return;
    }

    _recTimer?.cancel();
    final duration = state.recordingSeconds > 0 ? state.recordingSeconds : 1;
    final path = await _hardware.stopRecording();
    if (!ref.mounted) return;
    state = state.copyWith(
      isRecording: false,
      isLiveStreaming: false,
      livePartialTranscript: '',
      recordingSeconds: 0,
    );

    if (path == null || path.isEmpty) {
      state = state.copyWith(
        errorBanner: 'No audio captured. Please try speaking again or type.',
      );
      return;
    }
    await sendVoiceFile(filePath: path, durationSeconds: duration);
  }

  Future<void> sendVoiceFile({
    String? filePath,
    Uint8List? bytes,
    String filename = 'voice_complaint.m4a',
    int durationSeconds = 4,
  }) async {
    final msgId = 'MSG-V-${DateTime.now().microsecondsSinceEpoch}';
    final voiceMsg = ChatMessage(
      id: msgId,
      sender: ChatSender.user,
      kind: ChatMessageKind.voice,
      timestamp: DateTime.now(),
      voicePath: filePath,
      voiceDurationSeconds: durationSeconds,
      waveformBars: state.waveformLevels,
      isPending: true,
    );

    state = state.copyWith(
      messages: <ChatMessage>[...state.messages, voiceMsg],
      isSending: true,
      clearErrorBanner: true,
    );

    try {
      Uint8List? uploadBytes = bytes;
      if (uploadBytes == null && !kIsWeb && filePath != null) {
        final file = File(filePath);
        if (await file.exists()) {
          uploadBytes = await file.readAsBytes();
        }
      }

      final entry = MultipartFileEntry(
        fieldName: 'file',
        filename: filename,
        filePath: uploadBytes == null ? filePath : null,
        bytes: uploadBytes,
        contentType: DioMediaType.parse('audio/mp4'),
      );

      final response = await _api.uploadMultipart<dynamic>(
        '/api/chat/voice',
        fields: <String, dynamic>{
          'session_id': state.sessionId,
          'language': _effectiveSpeechLang,
          'language_hint': state.speechLangCode,
          if (state.activeDraft != null && !state.activeDraft!.isCancelled)
            'draft_id': state.activeDraft!.draftId,
        },
        files: <MultipartFileEntry>[entry],
      );
      if (!ref.mounted) return;
      _applyChatResponse(msgId, response.data, speakReply: true);
    } on ApiException catch (e) {
      if (!ref.mounted) return;
      _markMessageFailed(msgId, e.message, isOffline: e.isNetworkError || e.isTimeout);
    } catch (_) {
      if (!ref.mounted) return;
      _markMessageFailed(
        msgId,
        'Unable to process voice note. Please try typing your complaint.',
        isOffline: true,
      );
    }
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
    LiveVoiceAnalysis? parsedAnalysis;
    GrievanceDraft? parsedDraft;

    if (data is Map<String, dynamic>) {
      returnedSession = data['session_id']?.toString();
      transcript = (data['transcript'] ??
              data['verbatim_text'] ??
              (data['transcription'] is Map<String, dynamic>
                  ? (data['transcription'] as Map<String, dynamic>)['verbatim_text']
                  : null))
          ?.toString();
      botReply = (data['reply'] ??
              data['bot_message'] ??
              data['assistant_message'] ??
              data['message'])
          ?.toString();
      speakText = data['speak_text']?.toString();

      final rawAnalysis = data['analysis'];
      if (rawAnalysis is Map<String, dynamic>) {
        parsedAnalysis = LiveVoiceAnalysis.fromJson(rawAnalysis);
      }

      final rawDraft = data['draft'];
      if (rawDraft is Map<String, dynamic>) {
        parsedDraft = GrievanceDraft.fromJson(
          rawDraft,
          previous: state.activeDraft,
        );
      } else if (data['draft_id'] != null) {
        parsedDraft = GrievanceDraft.fromJson(
          data,
          previous: state.activeDraft,
        );
      }
    }

    var nextMessages = state.messages.map((m) {
      if (m.id == userMsgId) {
        return m.copyWith(
          isPending: false,
          isFailed: false,
          transcript: transcript ?? m.transcript,
        );
      }
      return m;
    }).toList();

    if (botReply != null && botReply.trim().isNotEmpty) {
      nextMessages.add(
        ChatMessage(
          id: 'MSG-B-${DateTime.now().microsecondsSinceEpoch}',
          sender: ChatSender.bot,
          kind: ChatMessageKind.text,
          timestamp: DateTime.now(),
          text: botReply.trim(),
          speakText: speakText?.trim(),
          analysis: parsedAnalysis,
        ),
      );
    }

    if (parsedDraft != null) {
      // Remove older inline draft bubbles so latest version sits cleanly at the bottom.
      nextMessages = nextMessages
          .where((m) => m.kind != ChatMessageKind.draft)
          .toList();
      nextMessages.add(
        ChatMessage(
          id: 'MSG-DRF-${parsedDraft.draftId}-v${parsedDraft.version}',
          sender: ChatSender.bot,
          kind: ChatMessageKind.draft,
          timestamp: DateTime.now(),
          draftId: parsedDraft.draftId,
        ),
      );
    }

    state = state.copyWith(
      sessionId: returnedSession ?? state.sessionId,
      messages: nextMessages,
      activeDraft: parsedDraft ?? state.activeDraft,
      latestAnalysis: parsedAnalysis ?? state.latestAnalysis,
      isSending: false,
      clearConfirmedTicket: parsedDraft != null,
    );

    final toSpeak = (speakText != null && speakText.trim().isNotEmpty)
        ? speakText.trim()
        : (botReply ?? '').trim();
    if (speakReply && state.autoSpeakReplies && toSpeak.isNotEmpty) {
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
        botReply = (data['reply'] ?? data['message'] ?? data['question'])?.toString();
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

  /// Saves direct field edits (`PUT /api/drafts/{id}`) and optionally returns polish suggestion.
  Future<({bool ok, PolishSuggestionResult? polish, String? error})>
      updateDraftManually(
    String draftId, {
    required String category,
    String? subcategory,
    required String location,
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

      DraftAttachment newAtt = DraftAttachment.fromJson(attMap).copyWith(
        localBytes: picked.bytes,
        assetPath: picked.assetPath,
      );
      if (newAtt.attId.isEmpty) {
        newAtt = newAtt.copyWith(
          attId: 'ATT-${DateTime.now().millisecondsSinceEpoch}',
          filename: picked.filename,
          sizeBytes: picked.bytes.length,
        );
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
            attachments: updatedAtts.isNotEmpty ? updatedAtts : <DraftAttachment>[newAtt],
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
    if (state.isConfirming) return null;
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
          department =
              (data['department'] ?? data['responsible_department'] ?? department)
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

      if (createdTicket != null) {
        ref.read(dashboardProvider.notifier).upsertTicket(createdTicket);
      }

      final resolvedTicketId =
          ticketId.isNotEmpty ? ticketId : 'GRV-SUBMITTED';
      final confirmedDraft = state.activeDraft?.copyWith(status: 'CONFIRMED');
      final ticketMsg = ChatMessage(
        id: 'MSG-TKT-${DateTime.now().microsecondsSinceEpoch}',
        sender: ChatSender.bot,
        kind: ChatMessageKind.ticket,
        timestamp: DateTime.now(),
        ticketId: resolvedTicketId,
        department: department,
        draftId: draftId,
      );

      state = state.copyWith(
        activeDraft: confirmedDraft,
        confirmedTicketId: resolvedTicketId,
        confirmedDepartment: department,
        messages: <ChatMessage>[...state.messages, ticketMsg],
        isConfirming: false,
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
      state = state.copyWith(isConfirming: false, errorBanner: e.message);
      return null;
    } catch (_) {
      if (!ref.mounted) return null;
      state = state.copyWith(
        isConfirming: false,
        errorBanner: 'Unable to submit grievance right now. Please try again.',
      );
      return null;
    }
  }

  /// Cancels draft (`POST /api/drafts/{id}/cancel`), marking it cancelled cleanly.
  Future<bool> cancelDraft(String draftId) async {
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

  Future<void> togglePlayVoice(ChatMessage message) async {
    if (state.playingMessageId == message.id) {
      await _hardware.stopAudio();
      if (!ref.mounted) return;
      state = state.copyWith(clearPlayingMessage: true);
      return;
    }
    if (message.voicePath == null) return;
    state = state.copyWith(playingMessageId: message.id);
    final ok = await _hardware.playAudio(
      message.voicePath!,
      onComplete: () {
        if (ref.mounted) {
          state = state.copyWith(clearPlayingMessage: true);
        }
      },
    );
    if (!ok && ref.mounted) {
      state = state.copyWith(clearPlayingMessage: true);
    }
  }

  Future<void> readAloud(String text, {String? languageCode}) async {
    final clean = text.trim();
    if (clean.isEmpty) return;
    final targetLang = languageCode ??
        state.latestAnalysis?.detectedLanguage ??
        state.activeDraft?.language ??
        _langCode;
    state = state.copyWith(isSpeaking: true);
    try {
      await _hardware.speakText(clean, languageCode: targetLang);
    } finally {
      if (ref.mounted) {
        state = state.copyWith(isSpeaking: false);
      }
    }
  }

  void _syncDraftIntoMessages(GrievanceDraft updatedDraft, {String? botNote}) {
    final cleaned = state.messages
        .where((m) => m.kind != ChatMessageKind.draft)
        .toList();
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
