import 'dart:async';
import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart'
    show WidgetsBinding, WidgetsBindingObserver, AppLifecycleState;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../core/config/api_config.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/network/api_client.dart';
import '../../core/network/submission_sync_service.dart';
import '../../core/storage/offline_grievance_store.dart';
import '../../core/storage/session_storage.dart';
import '../../core/notifications/notification_service.dart';
import '../auth/auth_provider.dart';
import '../dashboard/dashboard_models.dart';
import '../dashboard/dashboard_provider.dart';
import 'chat_models.dart';
import 'draft_location.dart';
import 'live_speech_channel.dart';
import 'live_duplex.dart';
import 'voice_hardware_service.dart';
import 'voice_guidance.dart';
import '../../core/voice_metrics.dart';
import 'voice/core/voice_capabilities.dart';
import 'voice/stt/ws_stt_client.dart';
import 'web_voice_audio.dart';

/// Adaptive silence window sensitivity for aggregating multi-segment voice turns.
enum PauseSensitivity {
  fast,
  adaptive,
  relaxed;

  String get prefValue => switch (this) {
        PauseSensitivity.fast => 'fast',
        PauseSensitivity.adaptive => 'adaptive',
        PauseSensitivity.relaxed => 'relaxed',
      };

  int get serverSilenceMs => switch (this) {
        PauseSensitivity.fast => 700,
        PauseSensitivity.adaptive => 1000,
        PauseSensitivity.relaxed => 1500,
      };

  int get silenceMs => switch (this) {
        PauseSensitivity.fast => 1000,
        PauseSensitivity.adaptive => 2000,
        PauseSensitivity.relaxed => 3000,
      };

  static PauseSensitivity fromPref(String? raw) {
    return switch ((raw ?? '').trim().toLowerCase()) {
      'fast' => PauseSensitivity.fast,
      'relaxed' => PauseSensitivity.relaxed,
      _ => PauseSensitivity.adaptive,
    };
  }
}

/// Centralized conversation state machine for live voice intake.
enum VoiceConversationPhase {
  idle,
  connecting,
  listening,
  userSpeaking,
  waitingForContinuation,
  finalizingTranscript,
  validatingLanguage,
  processing,
  aiSpeaking,
  interrupted,
  reconnecting,
  error,
}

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
    this.isLoadingCategories = false,
    this.categoriesError,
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
    this.responseLangMode = 'same',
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
    this.allowInterruptions = true,
    this.pauseSensitivity = PauseSensitivity.adaptive,
    this.voicePhase = VoiceConversationPhase.idle,
    this.bufferedUtterance = '',
    this.agentMood = 'neutral',
    this.errorBanner,
    this.reliabilityStatus,
    this.reliabilityMessage,
  });

  final String sessionId;
  final List<ChatMessage> messages;
  final List<RecentChatSession> recentSessions;
  final bool isLoadingRecentSessions;
  final GrievanceDraft? activeDraft;
  final String? confirmedTicketId;
  final String? confirmedDepartment;
  final List<CategoryOption> categories;
  final bool isLoadingCategories;
  final String? categoriesError;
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
  final String responseLangMode;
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
  final bool allowInterruptions;
  final PauseSensitivity pauseSensitivity;
  final VoiceConversationPhase voicePhase;
  final String bufferedUtterance;
  final String agentMood;
  final String? errorBanner;
  final GrievanceReliabilityStatus? reliabilityStatus;
  final String? reliabilityMessage;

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
    bool? isLoadingCategories,
    String? categoriesError,
    bool clearCategoriesError = false,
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
    String? responseLangMode,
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
    bool? allowInterruptions,
    PauseSensitivity? pauseSensitivity,
    VoiceConversationPhase? voicePhase,
    String? bufferedUtterance,
    String? agentMood,
    String? errorBanner,
    bool clearErrorBanner = false,
    GrievanceReliabilityStatus? reliabilityStatus,
    bool clearReliabilityStatus = false,
    String? reliabilityMessage,
    bool clearReliabilityMessage = false,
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
      isLoadingCategories: isLoadingCategories ?? this.isLoadingCategories,
      categoriesError: clearCategoriesError
          ? null
          : (categoriesError ?? this.categoriesError),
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
      responseLangMode: responseLangMode ?? this.responseLangMode,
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
      allowInterruptions: allowInterruptions ?? this.allowInterruptions,
      pauseSensitivity: pauseSensitivity ?? this.pauseSensitivity,
      voicePhase: voicePhase ?? this.voicePhase,
      bufferedUtterance: bufferedUtterance ?? this.bufferedUtterance,
      agentMood: agentMood ?? this.agentMood,
      errorBanner: clearErrorBanner ? null : (errorBanner ?? this.errorBanner),
      reliabilityStatus: clearReliabilityStatus
          ? null
          : (reliabilityStatus ?? this.reliabilityStatus),
      reliabilityMessage: clearReliabilityMessage
          ? null
          : (reliabilityMessage ?? this.reliabilityMessage),
    );
  }
}

/// Manages Voice Chat conversational live speech-to-text intake, TTS,
/// Draft extraction/patch/polish/evidence, and Citizen Confirmation Gate.
class ChatNotifier extends Notifier<ChatState> with WidgetsBindingObserver {
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached ||
        state == AppLifecycleState.hidden) {
      if (_userWantsListening && this.state.is3dAgentVisible) {
        _pausedForBackground = true;
      }
      _pauseForegroundAudio();
    } else if (state == AppLifecycleState.resumed &&
        _pausedForBackground &&
        _userWantsListening &&
        this.state.is3dAgentVisible &&
        !_permissionDenied &&
        this.state.liveTalkEnabled) {
      _pausedForBackground = false;
      _scheduleResumeListeningIfAgentOpen(delayMs: 250);
    }
  }

  @override
  void didHaveMemoryPressure() => _pauseForegroundAudio();

  void _pauseForegroundAudio() {
    if (!ref.mounted ||
        (!state.is3dAgentVisible &&
            _duplex == null &&
            _reader == null &&
            !state.isListening)) {
      return;
    }
    unawaited(cancelListening(preserveUserIntent: true));
    unawaited(stopSpeaking());
  }

  void _stopForegroundAudio() {
    _userWantsListening = false;
    _pausedForBackground = false;
    _pauseForegroundAudio();
  }

  static const String speechLangPrefKey = 'voice2fix_speech_lang';
  static const String responseLangPrefKey = 'voice2fix_response_lang';
  static const String autoSpeakPrefKey = 'voice2fix_auto_speak';
  static const String liveTalkPrefKey = 'voice2fix_live_talk';
  static const String allowInterruptionsPrefKey =
      'voice2fix_allow_interruptions';
  static const String pauseSensitivityPrefKey = 'voice2fix_pause_sensitivity';

  static const Set<String> _validSpeechLangs = <String>{
    'auto',
    'en',
    'hi',
    'mr',
  };
  static const Set<String> _validResponseLangs = <String>{
    'same',
    'en',
    'hi',
    'mr',
  };
  static const Set<String> _validConcreteLangs = <String>{'en', 'hi', 'mr'};

  int _speechLangEpoch = 0;
  int _responseLangEpoch = 0;
  int _autoSpeakEpoch = 0;
  int _liveTalkEpoch = 0;
  int _allowInterruptionsEpoch = 0;
  int _pauseSensitivityEpoch = 0;

  final StringBuffer _utteranceBuffer = StringBuffer();
  final StringBuffer _originalSegments = StringBuffer();
  String? _numberClarification;
  Timer? _utteranceFlushTimer;
  Timer? _bargeInTimer;

  LiveDuplex? _duplex;
  LiveDuplex? _reader;
  WsSttClient? _wsStt;
  final WebVoiceAudio _webVoice = WebVoiceAudio();
  static const Set<String> _hardCloudVoiceFailureCodes = <String>{
    'provider_rejected',
    'quota',
    'rate_limit',
    'unauthorized',
    'forbidden',
    'disabled',
    'model',
    'speaker',
    'configuration',
    'protocol',
    'expired',
  };
  bool _utteranceMicActive = false;

  // Canary only. Keep OS recognition on existing builds until phone testing
  // unless server explicitly advertises ws_stt_available.
  static const _androidUpload = bool.fromEnvironment('VOICE_ANDROID_UTTERANCE');

  bool get _canCaptureUtterance {
    if (!kIsWeb && (!_androidUpload || defaultTargetPlatform != TargetPlatform.android)) {
      return false;
    }
    return isTrustedVoiceOrigin(_api.baseUrl) && (!kIsWeb || _webVoice.isMicSupported);
  }

  bool get _canUseWsStt {
    if (_serverVoiceCaps?.wsSttAvailable != true) return false;
    if (!kIsWeb && defaultTargetPlatform != TargetPlatform.android) return false;
    return isTrustedVoiceOrigin(_api.baseUrl) && (!kIsWeb || _webVoice.isMicSupported);
  }

  Future<void> _stopUtteranceMic() async {
    final ws = _wsStt;
    _wsStt = null;
    if (ws != null) {
      unawaited(ws.close());
    }
    await (kIsWeb ? _webVoice.stopMic() : _liveSpeech.stopUtteranceCapture());
  }

  void _suppressUtteranceMic(bool suppressed) {
    if (kIsWeb) {
      _webVoice.setSuppressed(suppressed);
    } else {
      _liveSpeech.suppressCapture(suppressed);
    }
  }

  Stopwatch? _replyTimer;
  int _webTranscribeSeq = 0;
  CancelToken? _transcription;
  String? _capabilitiesHost;
  DateTime? _retryCloudAfter;

  void _cancelTranscription() {
    _webTranscribeSeq++;
    _transcription?.cancel('superseded');
    _transcription = null;
  }

  Future<void> _refreshVoiceCapabilities(int epoch) async {
    final now = DateTime.now();
    if ((_retryCloudAfter?.isAfter(now) ?? false) ||
        (ref.read(sessionStorageProvider).cachedToken ?? '').isEmpty) {
      return;
    }
    final api = _api;
    final fetched = _serverVoiceCaps?.fetchedAt;
    if (_capabilitiesHost == api.baseUrl && fetched != null &&
        now.difference(fetched) < const Duration(minutes: 1)) {
      return;
    }
    try {
      final response = await api.get<dynamic>('/api/voice/capabilities',
        options: Options(receiveTimeout: const Duration(seconds: 2)),
      ).timeout(const Duration(seconds: 2));
      if (!ref.mounted || epoch != _listenEpoch || api.baseUrl != _api.baseUrl) return;
      final json = response.data;
      if (json is! Map<String, dynamic>) throw const FormatException();
      _capabilitiesHost = api.baseUrl;
      applyVoiceCapabilities(VoiceCapabilities.fromJson(json, fetchedAt: now));
    } catch (_) {
      if (!ref.mounted || epoch != _listenEpoch) return;
      _serverVoiceCaps = null;
      _retryCloudAfter = now.add(const Duration(minutes: 1));
    }
  }

  CancelToken? _activeTurnCancel;

  VoiceCapabilities? _serverVoiceCaps;

  bool get _isCloudVoiceSttAvailable =>
      _serverVoiceCaps?.serverSttAvailable == true &&
      !(_retryCloudAfter?.isAfter(DateTime.now()) ?? false);

  void applyVoiceCapabilities(VoiceCapabilities? capabilities) {
    _serverVoiceCaps = capabilities;
  }

  void _markCloudVoiceSttFailed(String code) {
    _retryCloudAfter = DateTime.now().add(const Duration(minutes: 1));
    VoiceMetrics.record('recognition_failure', failure: code);
  }

  void _markCloudVoiceTtsFailed(String code) {
    VoiceMetrics.record('playback_failure', failure: code);
  }

  String _voiceFallbackMessage(String code) {
    if (code == 'quota' || code == '402') {
      return 'Cloud voice credits exhausted; switched to local voice.';
    }
    if (code == 'rate_limit' || code == '429') {
      return 'Cloud voice rate limit reached; switched to local voice.';
    }
    return 'Cloud voice unavailable; switched to local voice.';
  }
  ProviderSubscription<AuthState>? _voiceAuth;
  Timer? _duplexRetryTimer;
  final ValueNotifier<double> micLevelNotifier = ValueNotifier<double>(0.25);
  Timer? _streamBubbleThrottleTimer;
  DateTime _lastStreamBubbleAt = DateTime.fromMillisecondsSinceEpoch(0);
  int _listenEpoch = 0;
  int _responseGenId = 0;
  int _liveTurn = 0;
  int _duplexRecoverAttempts = 0;
  String? _liveSession;
  String _liveLanguage = 'en';
  String? _lastSpeakText;
  String _lastSpeakLang = 'en';
  String _activeSpokenReply = '';
  String _lastSpokenReply = '';
  DateTime? _ttsEchoCooldownUntil;
  bool _resumeAllowed = false;
  bool _userWantsListening = false;
  bool _permissionDenied = false;
  bool _pausedForBackground = false;
  bool get canAutoListen =>
      (_resumeAllowed || _userWantsListening) &&
      !_permissionDenied &&
      _duplex == null;

  static final RegExp _echoNoiseRe = RegExp(r'[^\p{L}\p{N}\s]+', unicode: true);
  static final RegExp _trailingWordStripRe =
      RegExp(r'[^\p{L}\p{M}\p{N}]+', unicode: true);
  static final RegExp _trailingClausePunctRe = RegExp(r'[,;:\-–—…]$|\.{3}$');
  static final RegExp _terminalPunctRe = RegExp(r'[.!?।]$');
  static const Set<String> _incompleteTrailingWords = <String>{
    'and',
    'but',
    'or',
    'because',
    'so',
    'if',
    'then',
    'that',
    'with',
    'near',
    'at',
    'in',
    'on',
    'for',
    'to',
    'my',
    'our',
    'the',
    'since',
    'आणि',
    'पण',
    'यामुळे',
    'किंवा',
    'म्हणून',
    'कारण',
    'तर',
    'माझ्या',
    'माझा',
    'माझी',
    'मी',
    'आमच्या',
    'आमचा',
    'आमची',
    'आम्ही',
    'जवळ',
    'मध्ये',
    'पाशी',
    'मुळे',
    'साठी',
    'और',
    'लेकिन',
    'मगर',
    'क्योंकि',
    'इसलिए',
    'या',
    'अगर',
    'तो',
    'मेरा',
    'मेरी',
    'मेरे',
    'मैं',
    'हमारे',
    'हमारा',
    'हमारी',
    'हम',
    'के',
    'की',
    'का',
    'में',
    'पर',
    'से',
    'को',
    'पास',
  };

  static final RegExp _hallucinationRe = RegExp(
    r'^(?:\s*(?:'
    r'thank(?:s|\s+you)\s+for\s+watching[.!\s]*(?:please\s+subscribe(?:\s+to\s+my\s+channel)?[.!\s]*)?'
    r'|please\s+subscribe(?:\s+to\s+(?:my|the)\s+channel)?[.!\s]*'
    r'|subtitles\s+by\s+[\w\s.\-]+'
    r'|amara\.org'
    r'|देखने\s+के\s+लिए\s+धन्यवाद[.।!\s]*'
    r'|बघितल्याबद्दल\s+धन्यवाद[.।!\s]*'
    r')\s*)$',
    caseSensitive: false,
  );

  static final RegExp _unclearMarkerRe = RegExp(
    r'\[(?:inaudible|unclear|unknown|noise|silence|music)\]|<unk>|\?{3,}',
    caseSensitive: false,
  );

  /// Strict semantic clause check used for streaming duplex/cloud voice finals:
  /// holds ONLY on trailing clause punctuation or conjunctions/prepositions so
  /// short complete greetings ("Hello", "Check status") dispatch immediately.
  @visibleForTesting
  static bool looksSemanticallyIncompleteClause(String raw) {
    final text = raw.trim();
    if (text.isEmpty) return false;
    if (_trailingClausePunctRe.hasMatch(text)) return true;
    if (_terminalPunctRe.hasMatch(text)) return false;
    final words = text
        .split(RegExp(r'\s+'))
        .where((w) => w.isNotEmpty)
        .toList(growable: false);
    if (words.isEmpty) return false;
    final lastWord = words.last
        .toLowerCase()
        .replaceAll(_trailingWordStripRe, '')
        .trim();
    return lastWord.isNotEmpty && _incompleteTrailingWords.contains(lastWord);
  }

  @visibleForTesting
  static bool looksLikeSilenceHallucination(String raw) =>
      _hallucinationRe.hasMatch(raw.trim());

  String _lowConfidencePrompt(String? detectedLang) {
    return switch (_resolveResponseSpeechLang(
      detectedLang: detectedLang ?? _liveLanguage,
    )) {
      'hi' =>
        'कुछ शब्द साफ़ नहीं सुनाई दिए। कृपया नाम, जगह या नंबर फिर से बताएं।',
      'mr' =>
        'काही शब्द नीट ऐकू आले नाहीत. कृपया नाव, ठिकाण किंवा क्रमांक पुन्हा सांगा.',
      _ => 'I missed part of that. Please repeat the name, place or number.',
    };
  }

  @visibleForTesting
  static bool looksIncompleteUtterance(String raw) {
    final text = raw.trim();
    if (text.isEmpty) return false;
    if (_trailingClausePunctRe.hasMatch(text)) return true;
    if (_terminalPunctRe.hasMatch(text)) return false;
    final words = text
        .split(RegExp(r'\s+'))
        .where((w) => w.isNotEmpty)
        .toList(growable: false);
    if (words.length < 4) return true;
    final lastWord = words.last
        .toLowerCase()
        .replaceAll(_trailingWordStripRe, '')
        .trim();
    return lastWord.isNotEmpty && _incompleteTrailingWords.contains(lastWord);
  }

  @visibleForTesting
  static Duration computePauseDuration(
    String buffered,
    PauseSensitivity sensitivity,
  ) {
    final baseMs = sensitivity.silenceMs;
    if (looksIncompleteUtterance(buffered)) {
      return Duration(milliseconds: (baseMs + 1500).clamp(baseMs, 4000));
    }
    return Duration(milliseconds: baseMs);
  }

  void _clearUtteranceBuffer() {
    _originalSegments.clear();
    _numberClarification = null;
    _utteranceFlushTimer?.cancel();
    _utteranceFlushTimer = null;
    _utteranceBuffer.clear();
  }

  void _startOrResetUtteranceFlushTimer(String bufferedText) {
    _utteranceFlushTimer?.cancel();
    final pause = computePauseDuration(bufferedText, state.pauseSensitivity);
    _utteranceFlushTimer = Timer(pause, () {
      unawaited(_flushBufferedUtterance());
    });
  }

  /// Immediately flushes any buffered multi-segment voice utterance.
  void finalizePendingUtterance() {
    _utteranceFlushTimer?.cancel();
    _utteranceFlushTimer = null;
    if (_utteranceBuffer.isEmpty) return;
    unawaited(_flushBufferedUtterance(force: true));
  }

  Future<void> _flushBufferedUtterance({bool force = false}) async {
    _utteranceFlushTimer?.cancel();
    _utteranceFlushTimer = null;
    final combined = _utteranceBuffer.toString().trim();
    if (!ref.mounted) return;
    if (!force && combined.length < 320 && looksSemanticallyIncompleteClause(combined)) {
      state = state.copyWith(
        bufferedUtterance: combined,
        voicePhase: VoiceConversationPhase.waitingForContinuation,
      );
      return;
    }
    final original = _originalSegments.toString().trim();
    _clearUtteranceBuffer();
    if (combined.isEmpty) {
      state = state.copyWith(
        bufferedUtterance: '',
        voicePhase: state.isListening
            ? VoiceConversationPhase.listening
            : VoiceConversationPhase.idle,
      );
      return;
    }
    _retryListenTimer?.cancel();
    state = state.copyWith(
      bufferedUtterance: '',
      livePartialTranscript: '',
      voicePhase: VoiceConversationPhase.finalizingTranscript,
    );
    await _finalizeLiveTranscriptSubmission(
      combined,
      state.speechLangCode == 'auto' ? null : state.speechLangCode,
      finalSpeech: true,
      realtime: _duplex?.active == true,
      verbatimTranscript: original.isEmpty ? null : original,
      fromBufferedFlush: true,
    );
  }

  static VoiceConversationPhase _mapDuplexPhase(VoicePhase phase) {
    return switch (phase) {
      VoicePhase.connecting => VoiceConversationPhase.connecting,
      VoicePhase.listening => VoiceConversationPhase.listening,
      VoicePhase.transcribing => VoiceConversationPhase.userSpeaking,
      VoicePhase.processing => VoiceConversationPhase.processing,
      VoicePhase.speaking => VoiceConversationPhase.aiSpeaking,
      VoicePhase.reconnecting => VoiceConversationPhase.reconnecting,
      VoicePhase.error => VoiceConversationPhase.error,
      VoicePhase.idle || VoicePhase.ended => VoiceConversationPhase.idle,
    };
  }

  @visibleForTesting
  static bool looksLikeSelfEcho(String candidate, String activeSpoken) {
    final normSpoken =
        activeSpoken.toLowerCase().replaceAll(_echoNoiseRe, ' ').trim();
    final normCand =
        candidate.toLowerCase().replaceAll(_echoNoiseRe, ' ').trim();
    if (normSpoken.isEmpty || normCand.isEmpty) return false;
    if (normCand.length >= 8 && normSpoken.contains(normCand)) return true;
    final spokenWords =
        normSpoken.split(RegExp(r'\s+')).where((w) => w.isNotEmpty).toSet();
    final candWords =
        normCand.split(RegExp(r'\s+')).where((w) => w.isNotEmpty).toList();
    if (candWords.length < 2) return false;
    final overlap = candWords.where(spokenWords.contains).length;
    if (overlap / candWords.length >= 0.55) return true;
    // Detect >=3 consecutive echoed words inside a longer mixed ASR transcript.
    if (candWords.length >= 4 && spokenWords.length >= 4) {
      final spokenStr = ' ${normSpoken.replaceAll(RegExp(r'\s+'), ' ')} ';
      for (var i = 0; i <= candWords.length - 3; i++) {
        final trigram = ' ${candWords[i]} ${candWords[i + 1]} ${candWords[i + 2]} ';
        if (spokenStr.contains(trigram)) return true;
      }
    }
    return false;
  }

  /// Strips leaked AI TTS speech prefix/clauses while retaining genuine trailing
  /// citizen speech (e.g., "...authorised human officer Buldhana near Chitrapat Nagar").
  @visibleForTesting
  static String stripSelfEcho(String candidate, String activeSpoken) {
    final trimmed = candidate.trim();
    if (trimmed.isEmpty || activeSpoken.trim().isEmpty) return trimmed;
    final spokenWords = activeSpoken
        .toLowerCase()
        .replaceAll(_echoNoiseRe, ' ')
        .trim()
        .split(RegExp(r'\s+'))
        .where((w) => w.isNotEmpty)
        .toSet();
    if (spokenWords.isEmpty) return trimmed;
    final origTokens = trimmed.split(RegExp(r'\s+'));
    final kept = <String>[];
    var runEcho = 0;
    for (var i = 0; i < origTokens.length; i++) {
      final normTok =
          origTokens[i].toLowerCase().replaceAll(_echoNoiseRe, '').trim();
      final isEchoWord = normTok.isNotEmpty && spokenWords.contains(normTok);
      final nextIsEcho = i + 1 < origTokens.length &&
          spokenWords.contains(origTokens[i + 1]
              .toLowerCase()
              .replaceAll(_echoNoiseRe, '')
              .trim());
      if (isEchoWord && (runEcho >= 1 || nextIsEcho)) {
        runEcho++;
        continue;
      }
      if (isEchoWord && origTokens.length - i > 2 && runEcho > 0) {
        continue;
      }
      runEcho = 0;
      kept.add(origTokens[i]);
    }
    return kept.join(' ').trim();
  }

  static final RegExp _draftCommandPhraseRe = RegExp(
    r'\b(?:submit\s+(?:the\s+|my\s+)?(?:grievance|draft|complaint)|confirm\s+submi(?:t|ssion)|cancel\s+(?:the\s+|my\s+)?draft)\b',
    caseSensitive: false,
  );

  /// Filters live ASR transcripts against active/recent assistant speech playback.
  @visibleForTesting
  static String filterEchoTranscript(
    String candidate,
    String activeSpoken, {
    required bool isSpeaking,
    required bool allowInterruptions,
  }) {
    final trimmed = candidate.trim();
    if (trimmed.isEmpty) return '';
    if (isSpeaking && !allowInterruptions) return '';
    if (activeSpoken.trim().isEmpty) return trimmed;
    final stripped = stripSelfEcho(trimmed, activeSpoken);
    if (stripped.isEmpty) return '';
    if (looksLikeSelfEcho(trimmed, activeSpoken) && stripped == trimmed) {
      return '';
    }
    if (looksLikeSelfEcho(stripped, activeSpoken)) return '';
    if (isEchoedDraftCommand(trimmed, activeSpoken)) return '';
    return stripped;
  }

  /// Blocks accidental draft submit/cancel commands echoed from assistant TTS.
  @visibleForTesting
  static bool isEchoedDraftCommand(String candidate, String activeSpoken) {
    final spoken = activeSpoken.trim();
    if (spoken.isEmpty) return false;
    final match = _draftCommandPhraseRe.firstMatch(candidate);
    if (match == null) return false;
    final normSpoken = spoken.toLowerCase().replaceAll(_echoNoiseRe, ' ');
    final normPhrase =
        match.group(0)!.toLowerCase().replaceAll(_echoNoiseRe, ' ').trim();
    return normSpoken.contains(normPhrase) ||
        looksLikeSelfEcho(candidate, spoken);
  }

  /// Returns true when a delayed async response belongs to a superseded turn.
  @visibleForTesting
  static bool isStaleResponseGeneration(int responseGenId, int currentGenId) =>
      responseGenId != currentGenId;

  static final RegExp _shortAckRe = RegExp(
    r'^(?:hmm+|hm+|uh[\s-]?huh|oh+|ah+|हं|हूं|ह्म्म)[.!\s।]*$',
    caseSensitive: false,
  );

  static final RegExp _stopSpeakingCmdRe = RegExp(
    r'^(?:stop\s+(?:speaking|talking)|be\s+quiet|shut\s+up|hold\s+on|wait\s+listen'
    r'|थांब|थांबा|शांत\s+राहा|माझं\s+आधी\s+ऐक|माझे\s+ऐक'
    r'|रुको|रुकिए|चुप|सुनो|मेरी\s+बात\s+सुनो)[.!\s।,]*'
    r'(?:(?:माझं\s+आधी\s+ऐक|मेरी\s+सुनो|listen\s+to\s+me)[.!\s।]*)?$',
    caseSensitive: false,
  );

  /// Passive backchannel fillers that should not discard active draft context.
  @visibleForTesting
  static bool isShortAcknowledgement(String candidate) =>
      _shortAckRe.hasMatch(candidate.trim());

  /// Explicit spoken command asking the assistant to stop speaking right now.
  @visibleForTesting
  static bool isStopSpeakingCommand(String candidate) =>
      _stopSpeakingCmdRe.hasMatch(candidate.trim());

  /// Detects explicit spoken response-language switches without overwriting UI locale.
  @visibleForTesting
  static String? detectExplicitResponseLanguageCommand(String candidate) {
    final text = candidate.trim();
    if (text.isEmpty) return null;
    if (RegExp(
      r'(?:मराठीत|मराठी\s+मध्ये|मराठी\s+में)\s*(?:answer|उत्तर|जवाब|बोला|बोल|सांगा|दो|दे|द्या|बात)'
      r'|\b(?:reply|respond|answer|speak|talk)\s+(?:to\s+me\s+)?in\s+marathi\b'
      r'|\bmarathi\s+(?:madhe|mein)\s+(?:bol|bola|uttar|jawab|reply|answer)\b',
      caseSensitive: false,
    ).hasMatch(text)) {
      return 'mr';
    }
    if (RegExp(
      r'(?:हिंदीत|हिंदी\s+मध्ये|हिंदी\s+में|हिन्दी\s+में)\s*(?:answer|उत्तर|जवाब|बोला|बोल|सांगा|दो|दे|द्या|बात)'
      r'|\b(?:reply|respond|answer|speak|talk)\s+(?:to\s+me\s+)?in\s+hindi\b'
      r'|\bhindi\s+(?:madhe|mein)\s+(?:bol|batao|uttar|jawab|reply|answer)\b',
      caseSensitive: false,
    ).hasMatch(text)) {
      return 'hi';
    }
    if (RegExp(
      r'(?:इंग्रजीत|इंग्रजी\s+मध्ये|अंग्रेजी\s+में|english\s+मध्ये|english\s+में|english\s+madhe|english\s+mein)\s*(?:answer|उत्तर|जवाब|बोला|बोल|सांगा|दो|दे|द्या|बात|करो)'
      r'|\b(?:reply|respond|answer|speak|talk)\s+(?:to\s+me\s+)?in\s+english\b',
      caseSensitive: false,
    ).hasMatch(text)) {
      return 'en';
    }
    return null;
  }

  /// Centralized barge-in interruption controller: halts TTS, clears queued
  /// audio, invalidates stale responses, and restarts live STT immediately.
  Future<void> interruptForBargeIn() async {
    if (!ref.mounted) return;
    final resumeAfter = _userWantsListening &&
        state.is3dAgentVisible &&
        state.liveTalkEnabled &&
        !_permissionDenied;
    await _liveSpeech.stopBargeInMonitor();
    if (state.isSending || _activeTurnCancel != null) {
      _cancelInFlightVoiceTurn('interrupted', false);
    } else {
      _responseGenId++;
    }
    await stopSpeaking(interrupted: true);
    if (!ref.mounted) return;
    if (resumeAfter && !state.isListening) {
      _scheduleResumeListeningIfAgentOpen(delayMs: 80);
    }
  }

  String get _currentEchoReference {
    if (_activeSpokenReply.isNotEmpty) return _activeSpokenReply;
    final until = _ttsEchoCooldownUntil;
    if (until != null && DateTime.now().isBefore(until)) {
      return _lastSpokenReply;
    }
    return '';
  }

  bool get _currentTurn => _duplex?.current(_liveSession, _liveTurn) == true;

  void _cancelInFlightVoiceTurn(
      [String reason = 'superseded', bool removeVoicePending = true]) {
    _responseGenId++;
    final token = _activeTurnCancel;
    _activeTurnCancel = null;
    if (token != null && !token.isCancelled) {
      token.cancel(reason);
    }
    final remaining = removeVoicePending
        ? state.messages
            .where((m) => !(m.isPending && m.isVoiceTurn))
            .map((m) => m.isPending ? m.copyWith(isPending: false) : m)
            .toList(growable: false)
        : state.messages
            .map((m) => m.isPending ? m.copyWith(isPending: false) : m)
            .toList(growable: false);
    if (remaining.length != state.messages.length ||
        state.messages.any((m) => m.isPending) ||
        state.isSending) {
      state = state.copyWith(
        messages: remaining,
        isSending: false,
        voicePhase: state.isListening
            ? (_utteranceBuffer.isNotEmpty
                ? VoiceConversationPhase.waitingForContinuation
                : VoiceConversationPhase.listening)
            : (state.isSpeaking
                ? VoiceConversationPhase.aiSpeaking
                : VoiceConversationPhase.idle),
        clearIntentTelemetry: true,
      );
    }
  }

  Future<({bool started, bool denied})> _startDuplex(int epoch) async {
    if (kIsWeb ||
        defaultTargetPlatform != TargetPlatform.android ||
        !_canTryHttpsDuplex() ||
        !_isCloudVoiceSttAvailable ||
        !state.is3dAgentVisible ||
        !state.liveTalkEnabled) {
      return (started: false, denied: false);
    }
    String base = '';
    try {
      base = _api.baseUrl;
    } catch (_) {
      return (started: false, denied: false);
    }
    final uri = Uri.tryParse(base);
    final isLoopback = uri != null &&
        uri.scheme == 'http' &&
        (uri.host == 'localhost' ||
            uri.host == '127.0.0.1' ||
            uri.host == '::1');
    if (uri == null || (uri.scheme != 'https' && !isLoopback)) {
      return (started: false, denied: false);
    }
    final storage = ref.read(sessionStorageProvider);
    String? token = storage.cachedToken;
    if ((token == null || token.isEmpty) && uri.scheme == 'https') {
      try {
        token = await storage
            .readToken()
            .timeout(const Duration(milliseconds: 250), onTimeout: () => null);
      } catch (_) {
        token = null;
      }
    }
    if (!ref.mounted || epoch != _listenEpoch || token == null || token.isEmpty) {
      return (started: false, denied: false);
    }
    if (!await LiveDuplex.permitted()) {
      return (started: false, denied: true);
    }
    if (!ref.mounted || epoch != _listenEpoch) {
      return (started: false, denied: false);
    }
    late final LiveDuplex stream;
    bool valid() => ref.mounted && _duplex == stream && epoch == _listenEpoch;
    stream = LiveDuplex(
      onPhase: (phase) {
        if (!valid()) return;
        if (phase == VoicePhase.speaking && _replyTimer != null) {
          VoiceMetrics.record('final_to_playback', engine: stream.provider,
              language: _liveLanguage, latency: _replyTimer!.elapsedMilliseconds);
          _replyTimer = null;
        }
        state = state.copyWith(
          isListening:
              phase == VoicePhase.listening || phase == VoicePhase.transcribing,
          isSpeaking: phase == VoicePhase.speaking,
          voicePhase: _mapDuplexPhase(phase),
          agentMood: phase == VoicePhase.error ? 'sad' : 'neutral',
          clearErrorBanner: phase == VoicePhase.connecting,
        );
      },
      onPartial: (text) {
        if (valid()) {
          final cleanedPartial = filterEchoTranscript(
            text,
            _currentEchoReference,
            isSpeaking: state.isSpeaking,
            allowInterruptions: state.allowInterruptions,
          );
          if (text.trim().isNotEmpty && cleanedPartial.isEmpty) return;
          if (cleanedPartial.trim().isNotEmpty && _utteranceBuffer.isNotEmpty) {
            _startOrResetUtteranceFlushTimer(_utteranceBuffer.toString());
          }
          if (cleanedPartial.trim().length >= 4 &&
              state.isSpeaking &&
              state.allowInterruptions) {
            unawaited(stopSpeaking(interrupted: true));
          }
          state = state.copyWith(
            livePartialTranscript: cleanedPartial,
            voicePhase: cleanedPartial.trim().isNotEmpty &&
                    (!state.isSpeaking || state.allowInterruptions)
                ? VoiceConversationPhase.userSpeaking
                : state.voicePhase,
          );
        }
      },
      onLevel: (level) {
        if (valid() && state.isListening) {
          micLevelNotifier.value = level.clamp(0.05, 1.0);
        }
      },
      onFinal: (verbatim, language, turn) async {
        if (!valid() || state.isConfirming || state.isModifying) {
          return;
        }
        final filtered = filterEchoTranscript(
          verbatim,
          _currentEchoReference,
          isSpeaking: state.isSpeaking,
          allowInterruptions: state.allowInterruptions,
        );
        if (filtered.isEmpty) {
          return;
        }
        if (state.isSpeaking) {
          await stopSpeaking(interrupted: true);
          if (!valid()) return;
        }
        if (state.isSending) {
          _cancelInFlightVoiceTurn('interrupted');
        }
        verbatim = filtered;
        _liveSession = stream.session;
        _liveTurn = turn;
        final detected = language.trim().toLowerCase().split('-').first;
        if (_validConcreteLangs.contains(detected)) {
          _liveLanguage = detected;
        }
        final explicitLang = state.speechLangCode != 'auto'
            ? state.speechLangCode
            : (_validConcreteLangs.contains(detected) ? detected : null);
        if (looksLikeSilenceHallucination(verbatim)) {
          return;
        }
        if (stream.lastNeedsClarification ||
            _unclearMarkerRe.hasMatch(verbatim)) {
          final question = _lowConfidencePrompt(explicitLang);
          state = state.copyWith(errorBanner: question);
          _speakTurn(question);
          return;
        }
        final verbatimText = stream.lastVerbatimTranscript ?? verbatim;
        if (looksSemanticallyIncompleteClause(verbatim) &&
            _utteranceBuffer.length < 320) {
          if (_utteranceBuffer.isNotEmpty) _utteranceBuffer.write(' ');
          _utteranceBuffer.write(verbatim.trim());
          if (_originalSegments.isNotEmpty) _originalSegments.write(' ');
          _originalSegments.write(verbatimText.trim());
          final combined = _utteranceBuffer.toString();
          state = state.copyWith(
            bufferedUtterance: combined,
            livePartialTranscript: combined,
            voicePhase: VoiceConversationPhase.waitingForContinuation,
          );
          _utteranceFlushTimer?.cancel();
          final waitMs = state.pauseSensitivity.silenceMs.clamp(1200, 2200);
          _utteranceFlushTimer = Timer(Duration(milliseconds: waitMs), () {
            unawaited(_flushBufferedUtterance());
          });
          return;
        }
        var dispatchText = verbatim;
        var dispatchVerbatim = verbatimText;
        if (_utteranceBuffer.isNotEmpty) {
          _utteranceFlushTimer?.cancel();
          _utteranceFlushTimer = null;
          final prefix = _utteranceBuffer.toString().trim();
          final original = _originalSegments.toString().trim();
          _clearUtteranceBuffer();
          dispatchText = '$prefix ${verbatim.trim()}'.trim();
          dispatchVerbatim = '${original.isEmpty ? prefix : original} ${verbatimText.trim()}'.trim();
        }
        await _finalizeLiveTranscriptSubmission(
          dispatchText,
          explicitLang,
          finalSpeech: true,
          realtime: true,
          verbatimTranscript: dispatchVerbatim,
        );
      },
      onAudioError: (code) {
        if (!valid() || code == 'unsafe_text') return;
        _markCloudVoiceTtsFailed(code);
        final text = _lastSpeakText;
        final lang = _lastSpeakLang;
        final keepAlive =
            _userWantsListening && state.is3dAgentVisible && !_permissionDenied;
        if (text == null ||
            text.isEmpty ||
            !state.autoSpeakReplies ||
            !state.is3dAgentVisible) {
          state = state.copyWith(errorBanner: _voiceFallbackMessage(code));
          return;
        }
        // Release DuplexAudio (MODE_IN_COMMUNICATION + AudioFocus) FIRST so
        // local Android flutter_tts plays audibly on the media speaker instead
        // of getting ducked/routed silently to the earpiece.
        unawaited(() async {
          await cancelListening(preserveUserIntent: keepAlive);
          if (!ref.mounted) return;
          state = state.copyWith(
            isSpeaking: true,
            voicePhase: VoiceConversationPhase.aiSpeaking,
            errorBanner: _voiceFallbackMessage(code),
          );
          try {
            final spoken = await _hardware.speakText(text, languageCode: lang);
            final notice = _hardware.lastVoiceFallbackNotice;
            if (!spoken || notice != null) {
              if (ref.mounted && notice != null) {
                state = state.copyWith(errorBanner: notice);
              }
            }
          } finally {
            if (ref.mounted) {
              _activeSpokenReply = '';
              _ttsEchoCooldownUntil =
                  DateTime.now().add(const Duration(milliseconds: 2200));
              state = state.copyWith(
                isSpeaking: false,
                voicePhase: state.isListening
                    ? VoiceConversationPhase.listening
                    : VoiceConversationPhase.idle,
              );
              if (keepAlive && !state.isListening) {
                _scheduleResumeListeningIfAgentOpen(delayMs: 320);
              }
            }
          }
        }());
      },
      onFailure: (reason) {
        if (!valid()) return;
        final keepAlive =
            _userWantsListening && state.is3dAgentVisible && !_permissionDenied;
        final isHardFailure = _hardCloudVoiceFailureCodes.contains(reason);
        unawaited(cancelListening(preserveUserIntent: keepAlive));
        if (!keepAlive) {
          _markCloudVoiceSttFailed(reason);
          state = state.copyWith(
              isSpeaking: false,
              isListening: false,
              voicePhase: VoiceConversationPhase.error,
              errorBanner:
                  'Live voice stopped. Tap the assistant to restart or type your message.');
          return;
        }
        // Fall back immediately to local device SpeechRecognizer on hard cloud
        // voice failures (quota, auth, disabled, rate limit, model, etc.) or
        // after one failed reconnect attempt instead of retrying forever.
        if (isHardFailure || _duplexRecoverAttempts >= 1) {
          _duplexRecoverAttempts = 0;
          _markCloudVoiceSttFailed(reason);
          state = state.copyWith(
            isSpeaking: false,
            isListening: false,
            voicePhase: VoiceConversationPhase.reconnecting,
            errorBanner: _voiceFallbackMessage(reason),
          );
          _duplexRetryTimer?.cancel();
          _duplexRetryTimer = Timer(const Duration(milliseconds: 120), () {
            if (!ref.mounted ||
                !_userWantsListening ||
                !state.is3dAgentVisible ||
                _permissionDenied ||
                !state.liveTalkEnabled) {
              return;
            }
            unawaited(startListening(resetSilenceRetries: false));
          });
          return;
        }
        state = state.copyWith(
          isSpeaking: false,
          isListening: false,
          voicePhase: VoiceConversationPhase.reconnecting,
        );
        _duplexRecoverAttempts++;
        _duplexRetryTimer?.cancel();
        _duplexRetryTimer = Timer(const Duration(milliseconds: 450), () {
          if (!ref.mounted ||
              !_userWantsListening ||
              !state.is3dAgentVisible ||
              _permissionDenied ||
              !state.liveTalkEnabled) {
            return;
          }
          unawaited(startListening(resetSilenceRetries: false));
        });
      },
    );
    _duplex = stream;
    _voiceAuth = ref.listen<AuthState>(authProvider, (_, next) {
      if (valid() && !next.isAuthenticated) _stopForegroundAudio();
    });
    if (await stream.open(
          base,
          token,
          state.sessionId,
          speechLanguage: state.speechLangCode,
          pauseMs: state.pauseSensitivity.serverSilenceMs,
          allowInterruptions: state.allowInterruptions,
        ) &&
        valid()) {
      _duplexRecoverAttempts = 0;
      return (started: true, denied: false);
    }
    final failure = stream.openFailure;
    if (valid() && failure != null && _hardCloudVoiceFailureCodes.contains(failure)) {
      _markCloudVoiceSttFailed(failure);
      state = state.copyWith(errorBanner: _voiceFallbackMessage(failure));
    }
    if (_duplex == stream) {
      _duplex = null;
      _voiceAuth?.close();
      _voiceAuth = null;
    }
    await stream.close();
    return (started: false, denied: false);
  }

  void _speakTurn(String text, {int? expectedGenId}) {
    if (!_currentTurn || !state.autoSpeakReplies || !state.is3dAgentVisible) {
      return;
    }
    if (expectedGenId != null &&
        isStaleResponseGeneration(expectedGenId, _responseGenId)) {
      return;
    }
    final language = _resolveResponseSpeechLang(
      detectedLang: state.latestAnalysis?.detectedLanguage,
      draftLang: state.activeDraft?.confirmedLanguage.isNotEmpty == true
          ? state.activeDraft!.confirmedLanguage
          : state.activeDraft?.language,
    );
    _lastSpeakText = text;
    _lastSpeakLang = language;
    // Speak locally with the best on-device female voice (MR/HI/EN).
    unawaited(readAloud(
      text,
      languageCode: language,
      expectedGenId: expectedGenId,
    ));
  }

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
    final prefs = ref.read(sharedPreferencesProvider);
    final rawSpeechLang = prefs?.getString(speechLangPrefKey);
    final speechLang =
        _validSpeechLangs.contains(rawSpeechLang) ? rawSpeechLang! : 'auto';
    final rawResponseLang = prefs?.getString(responseLangPrefKey);
    final responseLang = _validResponseLangs.contains(rawResponseLang)
        ? rawResponseLang!
        : 'same';
    final autoSpeak = prefs?.getBool(autoSpeakPrefKey) ?? true;
    final liveTalk = prefs?.getBool(liveTalkPrefKey) ?? true;
    final allowInterruptions = prefs?.getBool(allowInterruptionsPrefKey) ?? true;
    final pauseSensitivity =
        PauseSensitivity.fromPref(prefs?.getString(pauseSensitivityPrefKey));

    WidgetsBinding.instance.addObserver(this);
    ref.listen<AuthState>(authProvider, (prev, next) {
      final prevUserId = prev?.user?.id;
      final nextUserId = next.user?.id;
      final loggedOut = prev?.status == AuthStatus.authenticated &&
          next.status == AuthStatus.unauthenticated;
      if (loggedOut ||
          (prevUserId != null &&
              prevUserId.isNotEmpty &&
              prevUserId != nextUserId)) {
        _stopForegroundAudio();
        _activeTurnCancel?.cancel('auth_changed');
        _cancelTranscription();
        _clearUtteranceBuffer();
        _responseGenId++;
        if (ref.mounted) {
          state = ChatState(
            sessionId: _newSessionId(),
            categories: state.categories,
            speechLangCode: state.speechLangCode,
            responseLangMode: state.responseLangMode,
            autoSpeakReplies: state.autoSpeakReplies,
            liveTalkEnabled: state.liveTalkEnabled,
            allowInterruptions: state.allowInterruptions,
            pauseSensitivity: state.pauseSensitivity,
          );
        }
      }
    });
    ref.onDispose(() {
      WidgetsBinding.instance.removeObserver(this);
      _listenEpoch++;
      _cancelTranscription();
      _activeTurnCancel?.cancel('disposed');
      _clearUtteranceBuffer();
      unawaited(_duplex?.close());
      unawaited(_reader?.close());
      unawaited(_stopUtteranceMic());
      unawaited(_webVoice.stopWav());
      _speakRequestToken++;
      _completePendingSpeech();
      _retryListenTimer?.cancel();
      _duplexRetryTimer?.cancel();
      _bargeInTimer?.cancel();
      _bargeInTimer = null;
      _streamBubbleThrottleTimer?.cancel();
      _streamBubbleThrottleTimer = null;
      micLevelNotifier.dispose();
      unawaited(_speechSub?.cancel());
      unawaited(_liveSpeech.cancelListening());
      unawaited(hardware.stopSpeaking());
    });
    if (prefs == null) {
      unawaited(_restoreVoicePrefsAsync());
    }
    return ChatState(
      sessionId: _newSessionId(),
      categories: const <CategoryOption>[],
      speechLangCode: speechLang,
      responseLangMode: responseLang,
      autoSpeakReplies: autoSpeak,
      liveTalkEnabled: liveTalk,
      allowInterruptions: allowInterruptions,
      pauseSensitivity: pauseSensitivity,
    );
  }

  Future<void> _restoreVoicePrefsAsync() async {
    final eSpeech = _speechLangEpoch;
    final eResp = _responseLangEpoch;
    final eAuto = _autoSpeakEpoch;
    final eLive = _liveTalkEpoch;
    final eInt = _allowInterruptionsEpoch;
    final ePause = _pauseSensitivityEpoch;
    try {
      final prefs = await SharedPreferences.getInstance();
      if (!ref.mounted) return;
      String? nextSpeech;
      String? nextResp;
      bool? nextAuto;
      bool? nextLive;
      bool? nextInt;
      PauseSensitivity? nextPause;

      if (_speechLangEpoch == eSpeech) {
        final v = prefs.getString(speechLangPrefKey);
        if (_validSpeechLangs.contains(v)) nextSpeech = v;
      }
      if (_responseLangEpoch == eResp) {
        final v = prefs.getString(responseLangPrefKey);
        if (_validResponseLangs.contains(v)) nextResp = v;
      }
      if (_autoSpeakEpoch == eAuto) {
        nextAuto = prefs.getBool(autoSpeakPrefKey);
      }
      if (_liveTalkEpoch == eLive) {
        nextLive = prefs.getBool(liveTalkPrefKey);
      }
      if (_allowInterruptionsEpoch == eInt) {
        nextInt = prefs.getBool(allowInterruptionsPrefKey);
      }
      if (_pauseSensitivityEpoch == ePause) {
        final v = prefs.getString(pauseSensitivityPrefKey);
        if (v != null && v.isNotEmpty) {
          nextPause = PauseSensitivity.fromPref(v);
        }
      }
      if (nextSpeech != null ||
          nextResp != null ||
          nextAuto != null ||
          nextLive != null ||
          nextInt != null ||
          nextPause != null) {
        state = state.copyWith(
          speechLangCode: nextSpeech,
          responseLangMode: nextResp,
          autoSpeakReplies: nextAuto,
          liveTalkEnabled: nextLive,
          allowInterruptions: nextInt,
          pauseSensitivity: nextPause,
        );
      }
    } catch (_) {
      // Safe fallback to defaults when storage is unavailable in isolated tests.
    }
  }

  void _persistPref(Future<bool> Function(SharedPreferences prefs) write) {
    final syncPrefs = ref.read(sharedPreferencesProvider);
    if (syncPrefs != null) {
      unawaited(write(syncPrefs).catchError((_) => false));
      return;
    }
    unawaited(() async {
      try {
        final prefs = await SharedPreferences.getInstance();
        await write(prefs);
      } catch (_) {
        // Non-fatal persistence error.
      }
    }());
  }

  ApiClient get _api => ref.read(apiClientProvider);
  VoiceHardwareService get _hardware => ref.read(voiceHardwareServiceProvider);
  String get _langCode => ref.read(localeProvider).code;

  String _resolveResponseSpeechLang({
    String? detectedLang,
    String? draftLang,
    String? fallbackLang,
  }) {
    if (state.responseLangMode != 'same') {
      return state.responseLangMode;
    }
    for (final candidate in <String?>[
      detectedLang,
      draftLang,
      fallbackLang,
      _liveLanguage,
    ]) {
      final norm = (candidate ?? '').trim().toLowerCase().split('-').first;
      if (_validConcreteLangs.contains(norm)) {
        return norm;
      }
    }
    return 'en';
  }

  void setSpeechLanguage(String code) {
    if (!_validSpeechLangs.contains(code)) return;
    _speechLangEpoch++;
    final changed = state.speechLangCode != code;
    state = state.copyWith(speechLangCode: code);
    _persistPref((prefs) => prefs.setString(speechLangPrefKey, code));
    if (!changed) return;
    if (_wsStt?.isConnected == true) {
      _wsStt!.updateConfig(language: code);
    } else if (_duplex?.active == true) {
      // Preserve 'auto' for cloud voice WS duplex; never substitute UI language.
      _duplex!.setLanguage(code);
      // Reconnect duplex cleanly when the user switches explicit STT locale so
      // cloud STT binds the new language_code on the stream handshake.
      if (_userWantsListening && state.is3dAgentVisible) {
        unawaited(cancelListening(preserveUserIntent: true).then((_) {
          if (ref.mounted &&
              _userWantsListening &&
              state.is3dAgentVisible &&
              !_permissionDenied) {
            _scheduleResumeListeningIfAgentOpen(delayMs: 120);
          }
        }));
      }
    } else if (state.isListening && !_utteranceMicActive) {
      // Restart non-duplex SpeechRecognizer immediately so the new language
      // applies on the very next spoken phrase instead of staying on old locale.
      unawaited(cancelListening(preserveUserIntent: true).then((_) {
        if (ref.mounted &&
            _userWantsListening &&
            state.is3dAgentVisible &&
            !_permissionDenied &&
            !state.isSending) {
          _scheduleResumeListeningIfAgentOpen(delayMs: 120);
        }
      }));
    }
  }

  void setResponseLanguageMode(String mode) {
    if (!_validResponseLangs.contains(mode)) return;
    _responseLangEpoch++;
    state = state.copyWith(responseLangMode: mode);
    _persistPref((prefs) => prefs.setString(responseLangPrefKey, mode));
  }

  void toggleAutoSpeak() {
    _autoSpeakEpoch++;
    final next = !state.autoSpeakReplies;
    if (!next) {
      unawaited(stopSpeaking());
    }
    state = state.copyWith(autoSpeakReplies: next);
    _persistPref((prefs) => prefs.setBool(autoSpeakPrefKey, next));
  }

  void toggleAllowInterruptions() {
    _allowInterruptionsEpoch++;
    final next = !state.allowInterruptions;
    state = state.copyWith(allowInterruptions: next);
    _persistPref((prefs) => prefs.setBool(allowInterruptionsPrefKey, next));
    _duplex?.updateSettings(allowInterruptions: next);
    if (_utteranceMicActive) {
      _suppressUtteranceMic(state.isSpeaking && (!kIsWeb || !next));
    }
    if (!next) {
      _bargeInTimer?.cancel();
      _bargeInTimer = null;
      unawaited(_liveSpeech.stopBargeInMonitor());
    }
  }

  void setPauseSensitivity(PauseSensitivity value) {
    _pauseSensitivityEpoch++;
    state = state.copyWith(pauseSensitivity: value);
    _persistPref(
        (prefs) => prefs.setString(pauseSensitivityPrefKey, value.prefValue));
    _webVoice.setPauseMs(value.silenceMs);
    _liveSpeech.setCapturePause(value.serverSilenceMs);
    _wsStt?.updateConfig(pauseMs: value.serverSilenceMs);
    _duplex?.updateSettings(pauseMs: value.serverSilenceMs);
  }

  void _completePendingSpeech() {
    final pending = _speakCompleter;
    if (pending != null && !pending.isCompleted) {
      pending.complete();
    }
    _speakCompleter = null;
  }

  Future<void> stopSpeaking({bool interrupted = false}) async {
    final hardware = ref.mounted ? _hardware : null;
    if (interrupted) {
      _cancelInFlightVoiceTurn('interrupted', false);
    }
    if (_activeSpokenReply.isNotEmpty) {
      _lastSpokenReply = _activeSpokenReply;
      _ttsEchoCooldownUntil =
          DateTime.now().add(const Duration(milliseconds: 2200));
    }
    _activeSpokenReply = '';
    _duplex?.interrupt();
    _speakRequestToken++;
    _bargeInTimer?.cancel();
    _bargeInTimer = null;
    await _liveSpeech.stopBargeInMonitor();
    await _stopReader();
    await _webVoice.stopWav();
    if (_utteranceMicActive) {
      _suppressUtteranceMic(false);
    }
    _completePendingSpeech();
    if (hardware != null) {
      await hardware.stopSpeaking();
    }
    if (ref.mounted) {
      state = state.copyWith(
        isSpeaking: false,
        voicePhase: interrupted
            ? VoiceConversationPhase.interrupted
            : (state.isListening
                ? (_utteranceBuffer.isNotEmpty
                    ? VoiceConversationPhase.waitingForContinuation
                    : (state.livePartialTranscript.trim().isNotEmpty
                        ? VoiceConversationPhase.userSpeaking
                        : VoiceConversationPhase.listening))
                : (state.isSending
                    ? VoiceConversationPhase.processing
                    : VoiceConversationPhase.idle)),
      );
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
    _clearUtteranceBuffer();
    _silentRetryCount = 0;
    final keepOpen =
        _userWantsListening && state.is3dAgentVisible && !_permissionDenied;
    if (state.isListening || _utteranceMicActive || _duplex != null || _listenStartInFlight) {
      unawaited(cancelListening(preserveUserIntent: keepOpen));
    }
    unawaited(stopSpeaking());
    state = ChatState(
      sessionId: _newSessionId(),
      categories: state.categories,
      recentSessions: state.recentSessions,
      speechLangCode: state.speechLangCode,
      responseLangMode: state.responseLangMode,
      autoSpeakReplies: state.autoSpeakReplies,
      liveTalkEnabled: state.liveTalkEnabled,
      allowInterruptions: state.allowInterruptions,
      pauseSensitivity: state.pauseSensitivity,
      is3dAgentVisible: keepOpen,
    );
    if (keepOpen) {
      _scheduleResumeListeningIfAgentOpen(delayMs: 200);
    }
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
    final keepOpen =
        _userWantsListening && state.is3dAgentVisible && !_permissionDenied;
    if (_duplex != null || _listenStartInFlight || state.isListening) {
      await cancelListening(preserveUserIntent: keepOpen);
    }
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
        _autoSaveActiveDraft(activeDraft);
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
      _clearUtteranceBuffer();
      state = ChatState(
        sessionId: sessionId,
        messages: messages,
        activeDraft: activeDraft,
        categories: state.categories,
        recentSessions: state.recentSessions,
        latestAnalysis: lastAssistant.analysis,
        speechLangCode: state.speechLangCode,
        responseLangMode: state.responseLangMode,
        autoSpeakReplies: state.autoSpeakReplies,
        liveTalkEnabled: state.liveTalkEnabled,
        allowInterruptions: state.allowInterruptions,
        pauseSensitivity: state.pauseSensitivity,
        is3dAgentVisible: keepOpen,
      );
      if (keepOpen) {
        _scheduleResumeListeningIfAgentOpen(delayMs: 200);
      }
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
    if (state.isLoadingCategories) return;
    state = state.copyWith(
      isLoadingCategories: true,
      clearCategoriesError: true,
    );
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
      state = state.copyWith(
        categories: parsed,
        isLoadingCategories: false,
        clearCategoriesError: true,
      );
    } on ApiException catch (e) {
      if (ref.mounted) {
        state = state.copyWith(
          isLoadingCategories: false,
          categoriesError: e.message,
          errorBanner: e.message,
        );
      }
    } catch (_) {
      // Keep the authoritative list empty when the API is unavailable.
      // The screen can retry; never show invented category master records.
      const msg = 'Could not load categories. Check your connection and retry.';
      if (ref.mounted) {
        state = state.copyWith(
          isLoadingCategories: false,
          categoriesError: msg,
          errorBanner: msg,
        );
      }
    }
  }

  Future<void> sendTextMessage(
    String rawText, {
    String? intentHint,
    bool? speakReplyOverride,
  }) async {
    final text = rawText.trim();
    if (text.isEmpty) return;
    _clearUtteranceBuffer();
    if (isStopSpeakingCommand(text)) {
      await interruptForBargeIn();
      return;
    }
    final explicitLangCmd = detectExplicitResponseLanguageCommand(text);
    if (explicitLangCmd != null) {
      setResponseLanguageMode(explicitLangCmd);
    }
    // Allow interrupting/superseding an active turn or spoken reply cleanly
    // instead of silently dropping the user's next command.
    if (state.isSending || _activeTurnCancel != null) {
      _cancelInFlightVoiceTurn('superseded', false);
    } else {
      _responseGenId++;
    }
    if (state.isSpeaking) {
      await stopSpeaking(interrupted: true);
      if (!ref.mounted) return;
    }
    final keepAgentListening =
        _userWantsListening && state.is3dAgentVisible && state.liveTalkEnabled;
    if (state.isListening || _utteranceMicActive || _duplex != null || _listenStartInFlight) {
      await cancelListening(preserveUserIntent: keepAgentListening);
      if (!ref.mounted) return;
    }
    if (keepAgentListening) {
      _resumeAllowed = true;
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
      bufferedUtterance: '',
      voicePhase: VoiceConversationPhase.processing,
      agentMood: 'neutral',
      clearErrorBanner: true,
    );

    await _dispatchTextToBackend(
      userMsg,
      speakReply: speakReplyOverride ?? state.is3dAgentVisible,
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
    final sourceMsg = state.messages.where((m) => m.id == messageId).firstOrNull;
    final voice = sourceMsg?.isVoiceTurn == true;
    final echoRef = _currentEchoReference.isNotEmpty
        ? _currentEchoReference
        : _lastSpokenReply;
    if (voice &&
        sourceMsg != null &&
        (action == 'submit' || action == 'cancel') &&
        isEchoedDraftCommand(sourceMsg.text, echoRef)) {
      state = state.copyWith(
        isSending: false,
        clearIntentTelemetry: true,
        messages: state.messages
            .map((m) => m.id == messageId ? m.copyWith(isPending: false) : m)
            .toList(),
      );
      return true;
    }
    state = state.copyWith(
      clearIntentTelemetry: true,
      messages: state.messages
          .map((m) => m.id == messageId
              ? m.copyWith(
                  isPending: false,
                  transcript: m.transcript ?? data['transcript']?.toString())
              : m)
          .toList(),
    );
    if (action == 'new_grievance' && !voice && finalSpeech &&
        !state.isConfirming && !state.isModifying) {
      state = state.copyWith(isSending: false);
      startNewSession();
      return true;
    }
    if (!finalSpeech ||
        (voice && (action == 'submit' || action == 'cancel' || action == 'new_grievance')) ||
        (data['action_draft_version'] != null && data['action_draft_version'] != draft?.version) ||
        (messageId.startsWith('MSG-RT-') && !_currentTurn) ||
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
    final feedbackLang = _resolveResponseSpeechLang(
      detectedLang: state.latestAnalysis?.detectedLanguage,
      draftLang: draft.confirmedLanguage.isNotEmpty
          ? draft.confirmedLanguage
          : draft.language,
    );
    if (action == 'submit') {
      final ticket = await confirmDraft(draft.draftId);
      if (ticket != null) {
        feedback = switch (feedbackLang) {
          'hi' => 'शिकायत दर्ज हो गई। टिकट $ticket',
          'mr' => 'तक्रार नोंदवली आहे. तिकीट $ticket',
          _ => 'Grievance submitted. Ticket $ticket',
        };
      }
    } else if (action == 'cancel' && await cancelDraft(draft.draftId)) {
      feedback = switch (feedbackLang) {
        'hi' => 'ड्राफ्ट रद्द हो गया।',
        'mr' => 'मसुदा रद्द केला आहे.',
        _ => 'Draft cancelled.',
      };
    }
    if (ref.mounted) {
      state = state.copyWith(
        isSending: false,
        voicePhase: VoiceConversationPhase.idle,
      );
      if (voice && feedback != null && state.is3dAgentVisible) {
        if (messageId.startsWith('MSG-RT-')) {
          _speakTurn(feedback);
        } else {
          unawaited(readAloud(feedback, languageCode: feedbackLang));
        }
      } else {
        _scheduleResumeListeningIfAgentOpen();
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
    final String? effectiveLangHint = explicitLanguage ??
        (state.speechLangCode == 'auto' ? null : state.speechLangCode);
    final turnCancel = CancelToken();
    _activeTurnCancel = turnCancel;
    final turnGenId = _responseGenId;

    bool pending() =>
        ref.mounted &&
        !turnCancel.isCancelled &&
        !isStaleResponseGeneration(turnGenId, _responseGenId) &&
        state.messages.any((m) => m.id == userMsg.id && m.isPending);

    try {
      // Skip the redundant /api/chat/intent preflight on live VOICE turns so
      // /api/chat/message classifies and replies in a single round-trip and LLM call.
      if (sourceMode != 'VOICE' &&
          _openDraft == null &&
          (resolvedIntent == null || resolvedIntent.isEmpty)) {
        state = state.copyWith(isCheckingIntent: true);
        final sw = Stopwatch()..start();
        try {
          final intentResp = await _api.post<dynamic>(
            '/api/chat/intent',
            data: <String, dynamic>{
              'session_id': state.sessionId,
              'text': userMsg.text,
              if (effectiveLangHint != null) 'language': effectiveLangHint,
              'response_language': state.responseLangMode,
              'source_mode': sourceMode,
              if (_openDraft != null) 'draft_id': state.activeDraft!.draftId,
            },
            options: Options(
              sendTimeout: const Duration(seconds: 6),
              receiveTimeout: const Duration(seconds: 12),
            ),
            cancelToken: turnCancel,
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
          if (e.isCancelled || turnCancel.isCancelled) return;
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
          if (turnCancel.isCancelled) return;
          if (pending()) {
            state = state.copyWith(isCheckingIntent: false);
          }
        }
      }

      if (!pending()) return;
      // Use real-time NDJSON streaming for conversational AI turns ONLY (grievance
      // draft generation / open drafts return a single `final` frame from the
      // existing 6-agent pipeline and never stream prose).
      if (_openDraft == null &&
          (resolvedIntent == null || resolvedIntent != 'grievance') &&
          await _tryStreamConversationalTurn(
            userMsg: userMsg,
            sourceMode: sourceMode,
            effectiveLangHint: effectiveLangHint,
            resolvedIntent: resolvedIntent,
            resolvedIntentMs: resolvedIntentMs,
            resolvedIntentReason: resolvedIntentReason,
            finalSpeech: finalSpeech,
            speakReply: speakReply,
            turnCancel: turnCancel,
            turnGenId: turnGenId,
            pending: pending,
          )) {
        return;
      }
      if (!pending()) return;
      try {
        final response = await _api.post<dynamic>(
          '/api/chat/message',
          data: <String, dynamic>{
            'session_id': state.sessionId,
            'progress_id': userMsg.id,
            if (sourceMode == 'VOICE') ...{
              'utterance_id': userMsg.id,
              'is_final': finalSpeech,
              'generation_id': turnGenId,
              if (_openDraft != null) 'expected_version': _openDraft!.version,
            },
            'message': userMsg.text,
            'text': userMsg.text,
            if (effectiveLangHint != null) 'language': effectiveLangHint,
            'response_language': state.responseLangMode,
            if (sourceMode == 'VOICE' || userMsg.isVoiceTurn)
              'verbatim_transcript': userMsg.transcript ?? userMsg.text,
            'source_mode': sourceMode,
            if (resolvedIntent != null && resolvedIntent.isNotEmpty)
              'intent': resolvedIntent,
            if (resolvedIntentMs != null) 'intent_ms': resolvedIntentMs,
            if (resolvedIntentReason != null && resolvedIntentReason.isNotEmpty)
              'intent_reason': resolvedIntentReason,
            if (_openDraft != null) 'draft_id': state.activeDraft!.draftId,
          },
          cancelToken: turnCancel,
        );
        if (identical(_activeTurnCancel, turnCancel)) {
          _activeTurnCancel = null;
        }
        if (!pending()) return;
        if (await _handleDraftAction(userMsg.id, response.data,
            finalSpeech: finalSpeech)) {
          return;
        }
        if (pending()) {
          _applyChatResponse(
            userMsg.id,
            response.data,
            speakReply: speakReply,
            expectedGenId: turnGenId,
          );
        }
      } on ApiException catch (e) {
        if (identical(_activeTurnCancel, turnCancel)) {
          _activeTurnCancel = null;
        }
        if (e.isCancelled || turnCancel.isCancelled || !pending()) return;
        _markMessageFailed(userMsg.id, e.message,
            isOffline: e.isNetworkError || e.isTimeout);
      } catch (_) {
        if (identical(_activeTurnCancel, turnCancel)) {
          _activeTurnCancel = null;
        }
        if (turnCancel.isCancelled || !pending()) return;
        _markMessageFailed(
          userMsg.id,
          'Unable to reach assistant. Check your connection and retry.',
          isOffline: true,
        );
      }
    } finally {
      if (identical(_activeTurnCancel, turnCancel)) {
        _activeTurnCancel = null;
      }
      if (ref.mounted &&
          !turnCancel.isCancelled &&
          state.isSending &&
          !state.messages.any((m) => m.isPending)) {
        state = state.copyWith(
          isSending: false,
          voicePhase: state.isSpeaking
              ? VoiceConversationPhase.aiSpeaking
              : VoiceConversationPhase.idle,
          clearIntentTelemetry: true,
        );
        _scheduleResumeListeningIfAgentOpen(delayMs: 120);
      }
    }
  }

  /// Streams conversational AI text progressively and plays completed phrases
  /// via cloud voice TTS concurrently (ordered, zero duplicate calls, cancellable).
  /// Returns `false` only when `/api/chat/stream` is unavailable/unstubbed so
  /// callers fall back cleanly to `/api/chat/message`.
  Future<bool> _tryStreamConversationalTurn({
    required ChatMessage userMsg,
    required String sourceMode,
    required String? effectiveLangHint,
    required String? resolvedIntent,
    required int? resolvedIntentMs,
    required String? resolvedIntentReason,
    required bool finalSpeech,
    required bool speakReply,
    required CancelToken turnCancel,
    required int turnGenId,
    required bool Function() pending,
  }) async {
    Response<dynamic>? resp;
    try {
      resp = await _api.post<dynamic>(
        '/api/chat/stream',
        data: <String, dynamic>{
          'session_id': state.sessionId,
          'progress_id': userMsg.id,
          if (sourceMode == 'VOICE') ...{
            'utterance_id': userMsg.id,
            'is_final': finalSpeech,
            'generation_id': turnGenId,
            if (_openDraft != null) 'expected_version': _openDraft!.version,
          },
          'message': userMsg.text,
          'text': userMsg.text,
          if (effectiveLangHint != null) 'language': effectiveLangHint,
          'response_language': state.responseLangMode,
          if (sourceMode == 'VOICE' || userMsg.isVoiceTurn)
            'verbatim_transcript': userMsg.transcript ?? userMsg.text,
          'source_mode': sourceMode,
          if (_openDraft != null) 'draft_id': state.activeDraft!.draftId,
          if (resolvedIntent != null && resolvedIntent.isNotEmpty)
            'intent': resolvedIntent,
          if (resolvedIntentMs != null) 'intent_ms': resolvedIntentMs,
          if (resolvedIntentReason != null && resolvedIntentReason.isNotEmpty)
            'intent_reason': resolvedIntentReason,
        },
        options: Options(
          responseType: ResponseType.stream,
          sendTimeout: const Duration(seconds: 8),
          receiveTimeout: const Duration(seconds: 45),
        ),
        cancelToken: turnCancel,
      );
    } on ApiException catch (e) {
      if (e.isCancelled || turnCancel.isCancelled) return true;
      if (e.statusCode == 404 || e.statusCode == 405 || e.statusCode == 501) {
        return false;
      }
      _markMessageFailed(userMsg.id, e.message,
          isOffline: e.isNetworkError || e.isTimeout);
      return true;
    } on TypeError {
      // Older transports without a stream adapter.
      return false;
    } catch (_) {
      if (pending()) _markMessageFailed(userMsg.id, 'Unable to start the reply. Please retry.');
      return true;
    }

    final body = resp.data;
    if (body is! ResponseBody) {
      if (pending()) _markMessageFailed(userMsg.id, 'Invalid reply. Please retry.');
      return true;
    }

    final botMsgId = 'MSG-STR-${DateTime.now().microsecondsSinceEpoch}';
    final buf = StringBuffer();
    final lineBuf = StringBuffer();
    var botAdded = false;
    var handledFinal = false;
    var spokenCount = 0;
    var streamLang = 'en';
    final speakToken = ++_speakRequestToken;
    final wantsSpeech = speakReply &&
        (sourceMode == 'VOICE' || state.autoSpeakReplies) &&
        state.is3dAgentVisible;
    // Use local on-device female TTS for progressive sentence playback.

    // Bound unplayed speech separately from the text transcript.
    var nextSentence = 1;
    var nextDelta = 1;
    var speechOverflow = false;
    bool currentStream() => ref.mounted && !turnCancel.isCancelled &&
        identical(_activeTurnCancel, turnCancel) && turnGenId == _responseGenId;
    final pendingTexts = <int, ({String text, String lang})>{};
    var nextPlayIdx = 1;
    var streamClosed = false;
    var draining = false;
    Completer<void>? queueSignal;

    void notifyQueue() {
      final sig = queueSignal;
      if (sig != null && !sig.isCompleted) sig.complete();
      queueSignal = null;
    }

    bool canSpeakNow() =>
        ref.mounted &&
        !turnCancel.isCancelled &&
        !isStaleResponseGeneration(turnGenId, _responseGenId) &&
        speakToken == _speakRequestToken;

    Future<void> drainPlaybackQueue() async {
      if (draining) return;
      draining = true;
      final resumeAfter = _userWantsListening &&
          state.is3dAgentVisible &&
          state.liveTalkEnabled &&
          !_permissionDenied;
      if (canSpeakNow()) {
        _ttsEchoCooldownUntil = DateTime.now().add(const Duration(seconds: 60));
        if (_utteranceMicActive) {
          _suppressUtteranceMic(!kIsWeb || !state.allowInterruptions);
        }
        // Stop non-duplex Android SpeechRecognizer during streaming TTS so
        // speaker output cannot feed back into the citizen's microphone buffer.
        if (state.isListening && !_utteranceMicActive && !kIsWeb && _duplex == null) {
          await cancelListening(preserveUserIntent: resumeAfter);
        }
        if (!canSpeakNow()) {
          draining = false;
          if (_utteranceMicActive) _suppressUtteranceMic(false);
          return;
        }
        if (state.allowInterruptions && !_utteranceMicActive && !kIsWeb && _duplex == null && resumeAfter) {
          unawaited(_liveSpeech.startBargeInMonitor(
            onBargeIn: () {
              if (ref.mounted && state.isSpeaking && state.allowInterruptions) {
                unawaited(interruptForBargeIn());
              }
            },
            onLevel: (level) {
              if (ref.mounted && state.isSpeaking) {
                micLevelNotifier.value = level;
              }
            },
          ));
        }
        state = state.copyWith(
          isSpeaking: true,
          voicePhase: VoiceConversationPhase.aiSpeaking,
        );
      }
      try {
        while (canSpeakNow()) {
          final entry = pendingTexts.remove(nextPlayIdx);
          if (entry == null) {
            if (streamClosed) break;
            // Adaptive brief wait for the next phrase while LLM is still generating.
            final wait = queueSignal = Completer<void>();
            await wait.future.timeout(
              const Duration(seconds: 6),
              onTimeout: () {},
            );
            continue;
          }
          nextPlayIdx++;
          _activeSpokenReply = entry.text;
          _lastSpokenReply = entry.text;
          _ttsEchoCooldownUntil = DateTime.now().add(const Duration(seconds: 60));
          if (canSpeakNow()) {
            final spoken = await _hardware.speakText(
              entry.text,
              languageCode: entry.lang,
            );
            final notice = _hardware.lastVoiceFallbackNotice;
            if ((!spoken || notice != null) && canSpeakNow() && notice != null) {
              state = state.copyWith(errorBanner: notice);
            }
          }
        }
      } finally {
        draining = false;
        if (canSpeakNow()) {
          unawaited(_liveSpeech.stopBargeInMonitor());
          if (_utteranceMicActive) _suppressUtteranceMic(false);
          _activeSpokenReply = '';
          _ttsEchoCooldownUntil =
              DateTime.now().add(const Duration(milliseconds: 2200));
          state = state.copyWith(
            isSpeaking: false,
            voicePhase: state.isListening
                ? VoiceConversationPhase.listening
                : VoiceConversationPhase.idle,
          );
          if (resumeAfter && !state.isListening && !state.isSending) {
            _scheduleResumeListeningIfAgentOpen(delayMs: 320);
          }
        }
      }
    }

    void enqueueSentence(int seq, String text, String lang) {
      if (!wantsSpeech || speechOverflow || !canSpeakNow()) return;
      if (pendingTexts.length >= 16) {
        speechOverflow = true;
        VoiceMetrics.record('playback_failure', failure: 'queue_full');
        state = state.copyWith(errorBanner: 'Speech paused. The full reply is available in chat.');
        return;
      }
      if (spokenCount == 0 && userMsg.isVoiceTurn) {
        final warning = emergencyGuidance(userMsg.text, lang);
        if (warning.isNotEmpty) text = '$warning $text';
      }
      spokenCount++;
      pendingTexts[seq] = (text: text, lang: lang);
      notifyQueue();
      unawaited(drainPlaybackQueue());
    }

    void updateProgressiveBubble(String full, {bool done = false, Map<String, dynamic>? analysis}) {
      if (!currentStream() || (!done && handledFinal)) return;
      if (!done) {
        final now = DateTime.now();
        final elapsedMs = now.difference(_lastStreamBubbleAt).inMilliseconds;
        if (botAdded && elapsedMs < 80) {
          _streamBubbleThrottleTimer?.cancel();
          _streamBubbleThrottleTimer = Timer(
            Duration(milliseconds: 80 - elapsedMs),
            () => updateProgressiveBubble(buf.toString(), done: false),
          );
          return;
        }
        _streamBubbleThrottleTimer?.cancel();
        _streamBubbleThrottleTimer = null;
        _lastStreamBubbleAt = now;
      } else {
        _streamBubbleThrottleTimer?.cancel();
        _streamBubbleThrottleTimer = null;
      }
      final parsedAnalysis =
          analysis != null ? LiveVoiceAnalysis.fromJson(analysis) : null;
      final msgs = state.messages.map((m) {
        if (m.id == userMsg.id && m.isPending) {
          return m.copyWith(isPending: false, intent: 'query');
        }
        return m;
      }).toList();
      if (!botAdded) {
        botAdded = true;
        msgs.add(ChatMessage(
          id: botMsgId,
          sender: ChatSender.bot,
          kind: ChatMessageKind.text,
          timestamp: DateTime.now(),
          text: full,
          speakText: full,
          intent: 'query',
          analysis: parsedAnalysis,
          isPending: !done,
        ));
      } else {
        for (var i = 0; i < msgs.length; i++) {
          if (msgs[i].id == botMsgId) {
            msgs[i] = msgs[i].copyWith(
              text: full,
              speakText: full,
              analysis: parsedAnalysis ?? msgs[i].analysis,
              isPending: !done,
            );
            break;
          }
        }
      }
      state = state.copyWith(
        messages: msgs,
        isSending: !done,
        voicePhase: done
            ? (state.isSpeaking
                ? VoiceConversationPhase.aiSpeaking
                : (state.isListening
                    ? VoiceConversationPhase.listening
                    : VoiceConversationPhase.idle))
            : VoiceConversationPhase.processing,
      );
    }

    Future<void> handleEventLine(String line) async {
      final trimmed = line.trim();
      if (trimmed.isEmpty || !currentStream() || handledFinal) return;
      final ev = jsonDecode(trimmed);
      if (ev is! Map<String, dynamic> || ev['incomplete'] == true) {
        throw const FormatException('Incomplete stream');
      }
      final type = (ev['type'] ?? '').toString();
      switch (type) {
        case 'error':
          throw const FormatException('Assistant stream failed');
        case 'final':
          final data = ev['data'];
          if (!pending() || botAdded || data is! Map<String, dynamic> ||
              data.isEmpty || data['incomplete'] == true) {
            throw const FormatException('Invalid final response');
          }
          handledFinal = true;
          if (await _handleDraftAction(userMsg.id, data, finalSpeech: finalSpeech)) {
            return;
          }
          if (pending()) {
            _applyChatResponse(
              userMsg.id,
              data,
              speakReply: speakReply,
              expectedGenId: turnGenId,
            );
          }
          break;
        case 'start':
          streamLang = (ev['language'] ?? 'en').toString();
          final detStart = (ev['detected_language'] ?? '')
              .toString()
              .trim()
              .toLowerCase()
              .split('-')
              .first;
          if (_validConcreteLangs.contains(detStart)) {
            _liveLanguage = detStart;
          }
          break;
        case 'delta':
          final seq = ev['seq'] ?? nextDelta;
          if (seq is! int || seq <= 0 || seq > nextDelta || ev['text'] is! String) {
            throw const FormatException('Invalid delta');
          }
          if (seq < nextDelta) return;
          nextDelta++;
          final d = ev['text'] as String;
          if (buf.length + d.length > 65536) throw const FormatException('Oversized reply');
          if (d.isNotEmpty) {
            buf.write(d);
            updateProgressiveBubble(buf.toString(), done: false);
          }
          break;
        case 'sentence':
          final seq = ev['seq'];
          final seg = ev['text'];
          if (seq is! int || seq <= 0 || seq > nextSentence ||
              seg is! String || seg.trim().isEmpty || seg.length > 4096) {
            throw const FormatException('Invalid speech sequence');
          }
          if (seq < nextSentence) return;
          nextSentence++;
          enqueueSentence(seq, seg.trim(), (ev['language'] ?? streamLang).toString());
          break;
        case 'done':
          final data = ev['data'];
          if (data is! Map<String, dynamic> || data['incomplete'] == true ||
              (data['sentence_count'] != null && data['sentence_count'] != nextSentence - 1)) {
            throw const FormatException('Incomplete response');
          }
          final finalReply =
              (data['reply'] ?? data['bot_message'] ?? buf.toString())
                  .toString()
                  .trim();
          final analysis = data['analysis'] is Map<String, dynamic>
              ? data['analysis'] as Map<String, dynamic>
              : null;
          final detDone = (analysis?['detected_speech_language'] ??
                  analysis?['detected_language'] ??
                  '')
              .toString()
              .trim()
              .toLowerCase()
              .split('-')
              .first;
          if (_validConcreteLangs.contains(detDone)) {
            _liveLanguage = detDone;
          }
          if (finalReply.isEmpty) throw const FormatException('Empty response');
          handledFinal = true;
          updateProgressiveBubble(finalReply, done: true, analysis: analysis);
          final mood = (data['agent_emotion'] ?? 'neutral').toString().trim().toLowerCase();
          state = state.copyWith(agentMood: mood);
          if (!draining && !state.isSpeaking && !state.isListening) {
            _scheduleResumeListeningIfAgentOpen(delayMs: 120);
          }
          break;
      }
    }

    try {
      await for (final chunk in body.stream.cast<List<int>>().transform(utf8.decoder)) {
        if (!currentStream() || handledFinal) break;
        if (lineBuf.length + chunk.length > 1048576) throw const FormatException('Oversized frame');
        lineBuf.write(chunk);
        final raw = lineBuf.toString();
        final lines = raw.split('\n');
        lineBuf
          ..clear()
          ..write(lines.removeLast());
        for (final line in lines) {
          await handleEventLine(line);
          if (handledFinal || !currentStream()) break;
        }
        if (handledFinal || !currentStream()) break;
      }
      if (!turnCancel.isCancelled && lineBuf.isNotEmpty) {
        await handleEventLine(lineBuf.toString());
      }
    } catch (_) {
      // Protocol, transport and decoding failures share the same retry path as EOF.
    } finally {
      streamClosed = true;
      notifyQueue();
      if (currentStream() && !handledFinal) {
        _streamBubbleThrottleTimer?.cancel();
        pendingTexts.clear();
        if (botAdded) {
          state = state.copyWith(messages: state.messages.map((m) =>
              m.id == botMsgId ? m.copyWith(isPending: false, isFailed: true) : m
          ).toList(growable: false));
        }
        if (draining && canSpeakNow()) unawaited(stopSpeaking());
        _markMessageFailed(userMsg.id, 'The reply was interrupted. Please retry.');
      }
      if (identical(_activeTurnCancel, turnCancel)) _activeTurnCancel = null;
    }
    return true;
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
      voicePhase: VoiceConversationPhase.error,
      agentMood: 'sad',
      clearIntentTelemetry: true,
      errorBanner: reason,
    );
    _scheduleResumeListeningIfAgentOpen(delayMs: 350);
  }

  /// Select one capture route. Utterance STT uploads an in-memory WAV over HTTPS.
  Future<bool> startListening({
    bool resetSilenceRetries = true,
    bool allowWhileSpeaking = false,
  }) async {
    if (_utteranceMicActive) return true;
    if (_duplex != null) return _duplex!.active;
    if (state.isListening ||
        _listenStartInFlight ||
        state.isConfirming ||
        state.isModifying) {
      return false;
    }
    _listenStartInFlight = true;
    final epoch = ++_listenEpoch;
    _resumeAllowed = true;
    _retryListenTimer?.cancel();
    _duplexRetryTimer?.cancel();
    if (resetSilenceRetries) {
      _silentRetryCount = 0;
    }
    if (!allowWhileSpeaking && _utteranceBuffer.isEmpty) {
      state = state.copyWith(voicePhase: VoiceConversationPhase.connecting);
    }
    try {
      _liveSpeech.unlockAudioGesture();
      if (!allowWhileSpeaking) {
        await stopSpeaking();
        if (!ref.mounted || epoch != _listenEpoch) return false;
        if (state.is3dAgentVisible && state.liveTalkEnabled) {
          await _refreshVoiceCapabilities(epoch);
          if (!ref.mounted || epoch != _listenEpoch) return false;
        }
        if (_isCloudVoiceSttAvailable &&
            _canUseWsStt &&
            state.is3dAgentVisible &&
            state.liveTalkEnabled) {
          final started = await _startWsSttMic(epoch);
          if (started) return true;
          if (_permissionDenied) return false;
          if (!ref.mounted || epoch != _listenEpoch) return false;
        }
        if (_isCloudVoiceSttAvailable &&
            _canCaptureUtterance &&
            state.is3dAgentVisible &&
            state.liveTalkEnabled) {
          final started = await _startUtteranceMic(epoch);
          if (started) return true;
          if (_permissionDenied) return false;
          if (!ref.mounted || epoch != _listenEpoch) return false;
        }
        var duplex = await _startDuplex(epoch);
        if (!duplex.started &&
            !duplex.denied &&
            _isCloudVoiceSttAvailable &&
            ref.mounted &&
            epoch == _listenEpoch &&
            !kIsWeb &&
            defaultTargetPlatform == TargetPlatform.android &&
            state.is3dAgentVisible &&
            state.liveTalkEnabled &&
            (ref.read(sessionStorageProvider).cachedToken ?? '').isNotEmpty &&
            _canTryHttpsDuplex()) {
          await Future<void>.delayed(const Duration(milliseconds: 250));
          if (ref.mounted && epoch == _listenEpoch) {
            duplex = await _startDuplex(epoch);
          }
          if (!duplex.started && !duplex.denied && ref.mounted) {
            _markCloudVoiceSttFailed('unavailable');
            state = state.copyWith(
              errorBanner: _voiceFallbackMessage('unavailable'),
            );
          }
        }
        if (duplex.started) return true;
        if (!ref.mounted || epoch != _listenEpoch) return false;
        if (duplex.denied) {
          _permissionDenied = true;
          _userWantsListening = false;
          state = state.copyWith(
            isListening: false,
            livePartialTranscript: '',
            voicePhase: VoiceConversationPhase.error,
            agentMood: 'sad',
            errorBanner:
                'Microphone permission is required for live voice input. Please allow it or type your message.',
          );
          return false;
        }
      }
      final liveSupported = await _liveSpeech.isAvailable();
      if (!ref.mounted || epoch != _listenEpoch) return false;
      if (!liveSupported) {
        state = state.copyWith(
          isListening: false,
          livePartialTranscript: '',
          voicePhase: VoiceConversationPhase.error,
          agentMood: 'sad',
          errorBanner:
              'Live speech recognition is unavailable on this device. Please type your message.',
        );
        return false;
      }

      return await _startLiveSpeechRecognizer(epoch);
    } finally {
      _listenStartInFlight = false;
    }
  }

  Future<bool> _startWsSttMic(int epoch) async {
    final storage = ref.read(sessionStorageProvider);
    final token = storage.cachedToken ?? await storage.readToken();
    if (!ref.mounted || epoch != _listenEpoch || token == null || token.isEmpty) {
      return false;
    }
    if (!kIsWeb && !await LiveDuplex.permitted()) {
      if (ref.mounted && epoch == _listenEpoch) {
        _permissionDenied = true;
        _userWantsListening = false;
        state = state.copyWith(
          isListening: false,
          voicePhase: VoiceConversationPhase.error,
          errorBanner: 'Microphone permission is required for live voice input.',
        );
      }
      return false;
    }
    if (!ref.mounted || epoch != _listenEpoch) return false;

    final wsClient = WsSttClient();
    final endpoint = _serverVoiceCaps?.wsSttEndpoint ?? '/api/voice/stt/ws';
    final connected = await wsClient.connect(
      baseUrl: _api.baseUrl,
      token: token,
      language: state.speechLangCode,
      pauseMs: state.pauseSensitivity.serverSilenceMs,
      endpoint: endpoint,
      chatSessionId: state.sessionId,
      onEvent: (ev) {
        if (!ref.mounted || epoch != _listenEpoch || !identical(_wsStt, wsClient)) {
          return;
        }
        switch (ev.type) {
          case 'vad.state':
            if (ev.state == 'speech_start') {
              if (state.isSpeaking && !state.allowInterruptions) {
                wsClient.cancel();
                return;
              }
              if (_activeTurnCancel != null) {
                _cancelInFlightVoiceTurn('interrupted', false);
              }
              if (state.isSpeaking) {
                unawaited(stopSpeaking(interrupted: true));
              }
              state = state.copyWith(
                voicePhase: VoiceConversationPhase.userSpeaking,
                livePartialTranscript: '',
              );
            } else if (ev.state == 'speech_end') {
              state = state.copyWith(
                voicePhase: VoiceConversationPhase.finalizingTranscript,
              );
            } else if (ev.state == 'idle' && _utteranceMicActive && !state.isSpeaking) {
              state = state.copyWith(
                isListening: true,
                voicePhase: VoiceConversationPhase.listening,
              );
            }
            break;
          case 'stt.partial':
            if (ev.text.trim().isNotEmpty && (!state.isSpeaking || state.allowInterruptions)) {
              state = state.copyWith(
                livePartialTranscript: ev.text.trim(),
                voicePhase: VoiceConversationPhase.userSpeaking,
              );
            }
            break;
          case 'stt.final':
            if (state.isConfirming || state.isModifying) return;
            if (state.isSpeaking && !state.allowInterruptions) return;
            final seq = _webTranscribeSeq;
            unawaited(_handleTranscribedPayload(
              rawText: ev.text,
              verbatimText: ev.verbatimTranscript,
              detectedLang: ev.language,
              confidence: ev.confidence,
              needsClarification: ev.needsClarification,
              noSpeech: ev.noSpeech,
              hasError: ev.errorCode != null,
              epoch: epoch,
              seq: seq,
            ));
            break;
          case 'error':
            if (ev.errorCode == 'timeout' || ev.errorCode == 'unavailable') {
              _markCloudVoiceSttFailed(ev.errorCode!);
              _utteranceMicActive = false;
              unawaited(_stopUtteranceMic());
              state = state.copyWith(
                isListening: false,
                voicePhase: VoiceConversationPhase.reconnecting,
                errorBanner: _voiceFallbackMessage(ev.errorCode!),
              );
              if (_userWantsListening && state.is3dAgentVisible) {
                _scheduleResumeListeningIfAgentOpen(delayMs: 120);
              }
            }
            break;
          default:
            break;
        }
      },
      onClosed: (code) {
        if (!ref.mounted || epoch != _listenEpoch || !identical(_wsStt, wsClient)) {
          return;
        }
        _utteranceMicActive = false;
        _wsStt = null;
        unawaited(kIsWeb ? _webVoice.stopMic() : _liveSpeech.stopUtteranceCapture());
        if (_userWantsListening && state.is3dAgentVisible) {
          state = state.copyWith(
            isListening: false,
            voicePhase: VoiceConversationPhase.reconnecting,
          );
          _scheduleResumeListeningIfAgentOpen(delayMs: 250);
        }
      },
    );
    if (!connected || !ref.mounted || epoch != _listenEpoch) {
      await wsClient.close();
      return false;
    }

    _wsStt = wsClient;
    final start = kIsWeb ? _webVoice.startMic : _liveSpeech.startUtteranceCapture;
    final ok = await start(
      pauseMs: state.pauseSensitivity.serverSilenceMs,
      onLevel: (level) {
        if (!ref.mounted || epoch != _listenEpoch || !_utteranceMicActive) return;
        if (state.isListening) {
          micLevelNotifier.value = level.clamp(0.05, 1.0);
        }
      },
      onSpeechStart: () {},
      onUtterance: (_) {},
      onRawPcm: (pcmBytes) {
        if (!ref.mounted || epoch != _listenEpoch || !identical(_wsStt, wsClient)) return;
        if (state.isSpeaking && !state.allowInterruptions) return;
        wsClient.sendPcm16(pcmBytes);
      },
      onError: (code) {
        if (!ref.mounted || epoch != _listenEpoch) return;
        _utteranceMicActive = false;
        unawaited(_stopUtteranceMic());
        if (code == 'not-allowed') {
          _permissionDenied = true;
          _userWantsListening = false;
          state = state.copyWith(
            isListening: false,
            livePartialTranscript: '',
            voicePhase: VoiceConversationPhase.error,
            agentMood: 'sad',
            errorBanner:
                'Microphone permission is required for live voice input. Please allow it or type your message.',
          );
          return;
        }
        _markCloudVoiceSttFailed('unavailable');
        state = state.copyWith(
          isListening: false,
          errorBanner: _voiceFallbackMessage('unavailable'),
        );
        if (_userWantsListening && state.is3dAgentVisible) {
          _scheduleResumeListeningIfAgentOpen(delayMs: 120);
        }
      },
    );
    if (!ref.mounted || epoch != _listenEpoch || !ok) {
      await _stopUtteranceMic();
      return false;
    }
    _utteranceMicActive = true;
    _suppressUtteranceMic(state.isSpeaking && !state.allowInterruptions);
    state = state.copyWith(
      isListening: true,
      livePartialTranscript: '',
      voicePhase: state.isSpeaking
          ? VoiceConversationPhase.aiSpeaking
          : VoiceConversationPhase.listening,
      agentMood: 'neutral',
      clearErrorBanner: true,
    );
    return true;
  }

  Future<void> _handleTranscribedPayload({
    required String rawText,
    required String verbatimText,
    required String detectedLang,
    required double? confidence,
    required bool needsClarification,
    required bool noSpeech,
    required bool hasError,
    required int epoch,
    required int seq,
  }) async {
    if (!ref.mounted || epoch != _listenEpoch || seq != _webTranscribeSeq || hasError) {
      return;
    }
    final reqLang = state.speechLangCode;
    final explicitLang = reqLang == 'auto' ? null : reqLang;
    var transcript = rawText.trim();
    final verbatim = verbatimText.trim();
    final lowConf = needsClarification || (confidence != null && confidence < 0.5);
    final detected = detectedLang.trim().toLowerCase();
    if (_validConcreteLangs.contains(detected)) {
      _liveLanguage = detected;
    }
    if (noSpeech || transcript.isEmpty) {
      if (ref.mounted && _utteranceMicActive) {
        state = state.copyWith(
          isListening: true,
          livePartialTranscript: '',
          voicePhase: VoiceConversationPhase.listening,
        );
      }
      return;
    }
    if (lowConf || _unclearMarkerRe.hasMatch(transcript)) {
      final question = _lowConfidencePrompt(
        explicitLang ?? (_validConcreteLangs.contains(detected) ? detected : null),
      );
      state = state.copyWith(
        isListening: true,
        livePartialTranscript: '',
        errorBanner: question,
        voicePhase: VoiceConversationPhase.listening,
      );
      if (_currentTurn) {
        _speakTurn(question);
      } else if (state.autoSpeakReplies && state.is3dAgentVisible) {
        unawaited(
          readAloud(question, languageCode: explicitLang ?? _liveLanguage),
        );
      }
      return;
    }
    final echoRef = _currentEchoReference;
    final filtered = filterEchoTranscript(
      transcript,
      echoRef,
      isSpeaking: state.isSpeaking,
      allowInterruptions: state.allowInterruptions,
    );
    if (filtered.isEmpty) {
      if (ref.mounted && _utteranceMicActive && !state.isSpeaking) {
        state = state.copyWith(
          isListening: true,
          livePartialTranscript: '',
          voicePhase: VoiceConversationPhase.listening,
        );
      }
      return;
    }
    transcript = filtered;
    if (state.isSpeaking) {
      await stopSpeaking(interrupted: true);
      if (!ref.mounted || epoch != _listenEpoch || seq != _webTranscribeSeq) return;
    }
    final targetLang = explicitLang ??
        (_validConcreteLangs.contains(detected) ? detected : null);
    if (looksSemanticallyIncompleteClause(transcript) &&
        _utteranceBuffer.length < 320) {
      if (_utteranceBuffer.isNotEmpty) _utteranceBuffer.write(' ');
      _utteranceBuffer.write(transcript);
      final combined = _utteranceBuffer.toString();
      state = state.copyWith(
        isListening: true,
        bufferedUtterance: combined,
        livePartialTranscript: combined,
        voicePhase: VoiceConversationPhase.waitingForContinuation,
      );
      _utteranceFlushTimer?.cancel();
      final waitMs = state.pauseSensitivity.silenceMs.clamp(1200, 2200);
      _utteranceFlushTimer = Timer(Duration(milliseconds: waitMs), () {
        unawaited(_flushBufferedUtterance());
      });
      return;
    }
    var dispatchText = transcript;
    var dispatchVerbatim = verbatim;
    if (_utteranceBuffer.isNotEmpty) {
      _utteranceFlushTimer?.cancel();
      _utteranceFlushTimer = null;
      final prefix = _utteranceBuffer.toString().trim();
      _utteranceBuffer.clear();
      dispatchText = '$prefix $transcript'.trim();
      dispatchVerbatim = '$prefix $verbatim'.trim();
    }
    await _finalizeLiveTranscriptSubmission(
      dispatchText,
      targetLang,
      finalSpeech: true,
      realtime: true,
      verbatimTranscript: dispatchVerbatim,
    );
    if (ref.mounted &&
        epoch == _listenEpoch &&
        seq == _webTranscribeSeq &&
        _utteranceMicActive &&
        _userWantsListening &&
        state.is3dAgentVisible &&
        !state.isSending) {
      state = state.copyWith(
        isListening: true,
        livePartialTranscript: '',
        voicePhase: state.isSpeaking
            ? VoiceConversationPhase.aiSpeaking
            : VoiceConversationPhase.listening,
      );
    }
  }

  Future<bool> _startUtteranceMic(int epoch) async {
    final storage = ref.read(sessionStorageProvider);
    final token = storage.cachedToken ?? await storage.readToken();
    if (!ref.mounted || epoch != _listenEpoch || token == null || token.isEmpty) {
      return false;
    }
    if (!kIsWeb && !await LiveDuplex.permitted()) {
      if (ref.mounted && epoch == _listenEpoch) {
        _permissionDenied = true;
        _userWantsListening = false;
        state = state.copyWith(isListening: false, voicePhase: VoiceConversationPhase.error,
          errorBanner: 'Microphone permission is required for live voice input.');
      }
      return false;
    }
    if (!ref.mounted || epoch != _listenEpoch) return false;
    final start = kIsWeb ? _webVoice.startMic : _liveSpeech.startUtteranceCapture;
    final ok = await start(
      pauseMs: state.pauseSensitivity.serverSilenceMs,
      onLevel: (level) {
        if (!ref.mounted || epoch != _listenEpoch || !_utteranceMicActive) return;
        if (state.isListening) {
          micLevelNotifier.value = level.clamp(0.05, 1.0);
        }
      },
      onSpeechStart: () {
        if (!ref.mounted || epoch != _listenEpoch || !_utteranceMicActive) return;
        if (state.isSpeaking && !state.allowInterruptions) return;
        _cancelTranscription();
        if (_activeTurnCancel != null) _cancelInFlightVoiceTurn('interrupted', false);
        if (state.isSpeaking) unawaited(stopSpeaking(interrupted: true));
        state = state.copyWith(
          voicePhase: VoiceConversationPhase.userSpeaking,
          livePartialTranscript: '',
        );
      },
      onUtterance: (wavBytes) {
        if (!ref.mounted || epoch != _listenEpoch || !_utteranceMicActive) return;
        if (state.isConfirming || state.isModifying) return;
        if (state.isSpeaking && !state.allowInterruptions) return;
        if (!_isCloudVoiceSttAvailable) {
          unawaited(_stopUtteranceMic());
          _utteranceMicActive = false;
          _scheduleResumeListeningIfAgentOpen(delayMs: 120);
          return;
        }
        unawaited(_transcribeUtterance(wavBytes, epoch));
      },
      onError: (code) {
        if (!ref.mounted || epoch != _listenEpoch) return;
        _cancelTranscription();
        _utteranceMicActive = false;
        if (code == 'not-allowed') {
          _permissionDenied = true;
          _userWantsListening = false;
          state = state.copyWith(
            isListening: false,
            livePartialTranscript: '',
            voicePhase: VoiceConversationPhase.error,
            agentMood: 'sad',
            errorBanner:
                'Microphone permission is required for live voice input. Please allow it or type your message.',
          );
          return;
        }
        _markCloudVoiceSttFailed('unavailable');
        unawaited(_stopUtteranceMic());
        state = state.copyWith(
          isListening: false,
          errorBanner: _voiceFallbackMessage('unavailable'),
        );
        if (_userWantsListening && state.is3dAgentVisible) {
          _scheduleResumeListeningIfAgentOpen(delayMs: 120);
        }
      },
    );
    if (!ref.mounted || epoch != _listenEpoch) {
      await _stopUtteranceMic();
      return false;
    }
    if (!ok) return false;
    _utteranceMicActive = true;
    _suppressUtteranceMic(state.isSpeaking && !state.allowInterruptions);
    state = state.copyWith(
      isListening: true,
      livePartialTranscript: '',
      voicePhase: state.isSpeaking
          ? VoiceConversationPhase.aiSpeaking
          : VoiceConversationPhase.listening,
      agentMood: 'neutral',
      clearErrorBanner: true,
    );
    return true;
  }

  Future<void> _transcribeUtterance(Uint8List wavBytes, int epoch) async {
    _cancelTranscription();
    final seq = _webTranscribeSeq;
    final token = _transcription = CancelToken();
    final reqLang = state.speechLangCode;
    final explicitLang = reqLang == 'auto' ? null : reqLang;
    state = state.copyWith(
      voicePhase: VoiceConversationPhase.finalizingTranscript,
    );
    try {
      final form = FormData.fromMap(<String, dynamic>{
        'file': MultipartFile.fromBytes(
          wavBytes,
          filename: 'utterance.wav',
          contentType: DioMediaType('audio', 'wav'),
        ),
        'language': reqLang,
      });
      final resp = await _api.post<dynamic>(
        '/api/stt/transcribe',
        cancelToken: token,
        data: form,
        options: Options(contentType: 'multipart/form-data'),
      );
      if (!ref.mounted || epoch != _listenEpoch || seq != _webTranscribeSeq) {
        return;
      }
      final data = resp.data;
      if (data is! Map<String, dynamic> || data['error'] != null) {
        throw const FormatException('Invalid transcription');
      }
      final raw = data['text'] ?? data['transcript'];
      if (raw is! String) throw const FormatException('Missing transcript');
      var transcript = raw.trim();
      final verbatim = (data['verbatim_transcript'] ?? raw).toString().trim();
      final confidence = data['confidence'];
      final needsClarification = data['needs_clarification'] == true ||
          (confidence is num && confidence < 0.5);
      final hallucinationFiltered = data['hallucination_filtered'] == true ||
          data['no_speech'] == true || data['is_final'] != true;
      final detected = (data['language'] ?? '').toString().trim().toLowerCase();
      if (_validConcreteLangs.contains(detected)) {
        _liveLanguage = detected;
      }
      if (hallucinationFiltered || transcript.isEmpty) {
        if (ref.mounted && _utteranceMicActive) {
          state = state.copyWith(
            isListening: true,
            voicePhase: VoiceConversationPhase.listening,
          );
        }
        return;
      }
      if (needsClarification || _unclearMarkerRe.hasMatch(transcript)) {
        final question = _lowConfidencePrompt(
          explicitLang ?? (_validConcreteLangs.contains(detected) ? detected : null),
        );
        state = state.copyWith(
          isListening: true,
          errorBanner: question,
          voicePhase: VoiceConversationPhase.listening,
        );
        if (_currentTurn) {
          _speakTurn(question);
        } else if (state.autoSpeakReplies && state.is3dAgentVisible) {
          unawaited(
            readAloud(question, languageCode: explicitLang ?? _liveLanguage),
          );
        }
        return;
      }
      final echoRef = _currentEchoReference;
      final filteredWeb = filterEchoTranscript(
        transcript,
        echoRef,
        isSpeaking: state.isSpeaking,
        allowInterruptions: state.allowInterruptions,
      );
      if (filteredWeb.isEmpty) {
        if (ref.mounted && _utteranceMicActive && !state.isSpeaking) {
          state = state.copyWith(
            isListening: true,
            voicePhase: VoiceConversationPhase.listening,
          );
        }
        return;
      }
      transcript = filteredWeb;
      if (state.isSpeaking) {
        await stopSpeaking(interrupted: true);
        if (!ref.mounted || epoch != _listenEpoch || seq != _webTranscribeSeq) return;
      }
      final targetLang = explicitLang ??
          (_validConcreteLangs.contains(detected) ? detected : null);
      if (looksSemanticallyIncompleteClause(transcript) &&
          _utteranceBuffer.length < 320) {
        if (_utteranceBuffer.isNotEmpty) _utteranceBuffer.write(' ');
        _utteranceBuffer.write(transcript);
        final combined = _utteranceBuffer.toString();
        state = state.copyWith(
          isListening: true,
          bufferedUtterance: combined,
          livePartialTranscript: combined,
          voicePhase: VoiceConversationPhase.waitingForContinuation,
        );
        _utteranceFlushTimer?.cancel();
        final waitMs = state.pauseSensitivity.silenceMs.clamp(1200, 2200);
        _utteranceFlushTimer = Timer(Duration(milliseconds: waitMs), () {
          unawaited(_flushBufferedUtterance());
        });
        return;
      }
      var dispatchText = transcript;
      var dispatchVerbatim = verbatim;
      if (_utteranceBuffer.isNotEmpty) {
        _utteranceFlushTimer?.cancel();
        _utteranceFlushTimer = null;
        final prefix = _utteranceBuffer.toString().trim();
        _utteranceBuffer.clear();
        dispatchText = '$prefix $transcript'.trim();
        dispatchVerbatim = '$prefix $verbatim'.trim();
      }
      await _finalizeLiveTranscriptSubmission(
        dispatchText,
        targetLang,
        finalSpeech: true,
        realtime: true,
        verbatimTranscript: dispatchVerbatim,
      );
      // A completed turn may have been superseded while its response was streaming.
      if (ref.mounted && epoch == _listenEpoch && seq == _webTranscribeSeq &&
          _utteranceMicActive &&
          _userWantsListening &&
          state.is3dAgentVisible &&
          !state.isSending) {
        state = state.copyWith(
          isListening: true,
          voicePhase: state.isSpeaking
              ? VoiceConversationPhase.aiSpeaking
              : VoiceConversationPhase.listening,
        );
      }
    } on ApiException catch (e) {
      if (!ref.mounted || epoch != _listenEpoch || seq != _webTranscribeSeq) return;
      final code = switch (e.statusCode) {
        402 => 'quota',
        429 => 'rate_limit',
        401 => 'unauthorized',
        403 => 'forbidden',
        503 => 'disabled',
        504 => 'timeout',
        _ => 'unavailable',
      };
      // Empty/invalid short audio clip (400) just resumes listening; any cloud
      // voice, quota, auth, rate-limit, timeout, network, or server error
      // switches to local browser SpeechRecognition automatically.
      if (e.statusCode == 400) {
        if (ref.mounted && _utteranceMicActive) {
          state = state.copyWith(
            isListening: true,
            voicePhase: VoiceConversationPhase.listening,
          );
        }
        return;
      }
      _markCloudVoiceSttFailed(code);
      _utteranceMicActive = false;
      await _stopUtteranceMic();
      if (!ref.mounted || epoch != _listenEpoch) return;
      state = state.copyWith(
        isListening: false,
        voicePhase: VoiceConversationPhase.reconnecting,
        errorBanner: _voiceFallbackMessage(code),
      );
      if (_userWantsListening && state.is3dAgentVisible) {
        _scheduleResumeListeningIfAgentOpen(delayMs: 120);
      }
    } catch (_) {
      if (!ref.mounted || epoch != _listenEpoch || seq != _webTranscribeSeq) return;
      _markCloudVoiceSttFailed('unavailable');
      _utteranceMicActive = false;
      await _stopUtteranceMic();
      if (!ref.mounted || epoch != _listenEpoch) return;
      state = state.copyWith(
        isListening: false,
        voicePhase: VoiceConversationPhase.reconnecting,
        errorBanner: _voiceFallbackMessage('unavailable'),
      );
      if (_userWantsListening && state.is3dAgentVisible) {
        _scheduleResumeListeningIfAgentOpen(delayMs: 120);
      }
    }
  }

  Future<bool> _startLiveSpeechRecognizer(int epoch) async {
    await _speechSub?.cancel();
    _speechSub = null;
    if (!ref.mounted || epoch != _listenEpoch) return false;
    // Pass raw speechLangCode ('auto' | 'en' | 'hi' | 'mr') — never override
    // 'auto' with ui_language. Concrete BCP-47 fallback stays inside the channel.
    final recognizerLang = state.speechLangCode;
    final explicitLang =
        state.speechLangCode == 'auto' ? null : state.speechLangCode;

    _speechSub = _liveSpeech.events().listen((event) async {
      if (!ref.mounted || epoch != _listenEpoch) return;
      switch (event.type) {
        case 'rms':
          if (state.isListening) {
            micLevelNotifier.value = event.rmsLevel.clamp(0.05, 1.0);
          }
          break;
        case 'speech_start':
          if (state.isSpeaking && !state.allowInterruptions) break;
          _utteranceFlushTimer?.cancel();
          _utteranceFlushTimer = null;
          _silentRetryCount = 0;
          state = state.copyWith(
            voicePhase: VoiceConversationPhase.userSpeaking,
          );
          break;
        case 'partial':
          if (event.text.isNotEmpty) {
            final cleanedPartial = filterEchoTranscript(
              event.text,
              _currentEchoReference,
              isSpeaking: state.isSpeaking,
              allowInterruptions: state.allowInterruptions,
            );
            if (cleanedPartial.isEmpty) break;
            if (state.isSpeaking &&
                state.allowInterruptions &&
                cleanedPartial.trim().length >= 4) {
              unawaited(stopSpeaking(interrupted: true));
            }
            _utteranceFlushTimer?.cancel();
            _utteranceFlushTimer = null;
            _silentRetryCount = 0;
            state = state.copyWith(
              livePartialTranscript: cleanedPartial,
              voicePhase: VoiceConversationPhase.userSpeaking,
            );
          }
          break;
        case 'final':
          var txt = event.text;
          if (!state.isListening) return;
          final language = explicitLang ?? event.localeTag?.split('-').first ?? _langCode;
          if (_validConcreteLangs.contains(language)) _liveLanguage = language;
          if (txt.isNotEmpty && (event.confidence ?? -1) >= 0 && event.confidence! < 0.5) {
            final question = clarifySpeech(_liveLanguage, txt, event.alternatives);
            _numberClarification = disputedNumber(txt, event.alternatives) ? txt : null;
            state = state.copyWith(errorBanner: question, livePartialTranscript: '');
            VoiceMetrics.record('clarification', engine: 'android', language: _liveLanguage);
            await _handleSilentRecognizerStop();
            break;
          }
          if (txt.isNotEmpty) {
            final previous = _numberClarification;
            _numberClarification = null;
            if (previous != null && RegExp(r'^[0-9०-९]{1,6}$').hasMatch(txt)) {
              txt = previous.replaceFirst(RegExp(r'[0-9०-९]+'), txt);
            }
            final cleanedFinal = filterEchoTranscript(
              txt,
              _currentEchoReference,
              isSpeaking: state.isSpeaking,
              allowInterruptions: state.allowInterruptions,
            );
            if (cleanedFinal.isEmpty) {
              await _handleSilentRecognizerStop();
              break;
            }
            txt = cleanedFinal;
            if (state.isSpeaking) {
              await stopSpeaking(interrupted: true);
              if (!ref.mounted) return;
            }
            _silentRetryCount = 0;
            if (_userWantsListening && state.is3dAgentVisible) {
              if (_utteranceBuffer.isNotEmpty) {
                _utteranceBuffer.write(' ');
              }
              _utteranceBuffer.write(txt.trim());
              if (_originalSegments.isNotEmpty) _originalSegments.write(' ');
              _originalSegments.write(event.text.trim());
              final buffered = _utteranceBuffer.toString().trim();
              _startOrResetUtteranceFlushTimer(buffered);
              state = state.copyWith(
                livePartialTranscript: '',
                bufferedUtterance: buffered,
                voicePhase: VoiceConversationPhase.waitingForContinuation,
              );
              await _handleSilentRecognizerStop();
              break;
            }
            await _finalizeLiveTranscriptSubmission(
              txt,
              explicitLang,
              finalSpeech: true,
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
          final code = event.errorCode;
          if (code == 9) {
            _permissionDenied = true;
            _userWantsListening = false;
            _clearUtteranceBuffer();
            await _speechSub?.cancel();
            _speechSub = null;
            await _liveSpeech.cancelListening();
            if (!ref.mounted) return;
            state = state.copyWith(
              isListening: false,
              livePartialTranscript: '',
              bufferedUtterance: '',
              voicePhase: VoiceConversationPhase.error,
              agentMood: 'sad',
              errorBanner:
                  'Microphone permission is required for live voice input. Please allow it or type your message.',
            );
            break;
          }
          // Continuous ChatGPT-style listening: only explicit dock/mic/cancel
          // buttons stop listening. Re-arm cleanly on timeouts, busy, partial,
          // or transient recognizer errors.
          if (_userWantsListening &&
              state.is3dAgentVisible &&
              state.liveTalkEnabled) {
            await _handleSilentRecognizerStop(busyDelay: code == 8);
            return;
          }
          if (partial.isNotEmpty) {
            await cancelListening();
            if (ref.mounted) {
              state = state.copyWith(
                  voicePhase: VoiceConversationPhase.error,
                  errorBanner:
                      'Speech was incomplete. Please repeat or type your message.');
            }
            return;
          }
          if (code == 6 || code == 7 || code == 8) {
            await _handleSilentRecognizerStop(busyDelay: code == 8);
            return;
          }
          _clearUtteranceBuffer();
          await _speechSub?.cancel();
          _speechSub = null;
          await _liveSpeech.cancelListening();
          if (!ref.mounted) return;
          state = state.copyWith(
            isListening: false,
            livePartialTranscript: '',
            bufferedUtterance: '',
            voicePhase: VoiceConversationPhase.error,
            agentMood: 'sad',
            errorBanner: event.errorMessage?.trim().isNotEmpty == true
                ? '${event.errorMessage}. Tap the assistant to retry or type your message.'
                : 'Speech recognition unavailable right now. Please type your message.',
          );
          break;
        case 'ended':
          await _handleSilentRecognizerStop();
          break;
        default:
          break;
      }
    });

    final ok = await _liveSpeech.startListening(
      languageCode: recognizerLang,
      displayLanguage: _validConcreteLangs.contains(_liveLanguage)
          ? _liveLanguage
          : _langCode,
      pauseMs: state.pauseSensitivity.serverSilenceMs,
      terms: <String>{
        state.activeDraft?.broadLocationLocality ?? '',
        state.activeDraft?.broadLocationTaluka ?? '',
        ...state.categories.map((option) => option.category),
      }.where((term) => term.isNotEmpty && term.length <= 50).take(35).toList(),
    );
    if (!ref.mounted || epoch != _listenEpoch) {
      await _liveSpeech.cancelListening();
      return false;
    }
    if (!ok) {
      await _speechSub?.cancel();
      _speechSub = null;
      state = state.copyWith(
        isListening: false,
        livePartialTranscript: '',
        voicePhase: VoiceConversationPhase.error,
        agentMood: 'sad',
        errorBanner:
            'Could not start live speech recognition. Check microphone permission or type your message.',
      );
      return false;
    }

    state = state.copyWith(
      isListening: true,
      livePartialTranscript: '',
      voicePhase: _utteranceBuffer.isNotEmpty
          ? VoiceConversationPhase.waitingForContinuation
          : (state.isSpeaking
              ? VoiceConversationPhase.aiSpeaking
              : VoiceConversationPhase.listening),
      agentMood: 'neutral',
      clearErrorBanner: true,
    );
    return true;
  }

  void _scheduleResumeListeningIfAgentOpen({int delayMs = 160}) {
    if (!ref.mounted ||
        !state.is3dAgentVisible ||
        !state.liveTalkEnabled ||
        (!_resumeAllowed && !_userWantsListening) ||
        _permissionDenied ||
        _duplex != null ||
        state.isListening ||
        state.isSending ||
        state.isSpeaking ||
        state.isConfirming ||
        state.isModifying) {
      return;
    }
    _retryListenTimer?.cancel();
    _retryListenTimer = Timer(Duration(milliseconds: delayMs), () {
      if (!ref.mounted) return;
      if (state.is3dAgentVisible &&
          state.liveTalkEnabled &&
          (_resumeAllowed || _userWantsListening) &&
          !_permissionDenied &&
          _duplex == null &&
          !state.isListening &&
          !state.isSending &&
          !state.isSpeaking &&
          !state.isConfirming &&
          !state.isModifying) {
        unawaited(startListening(resetSilenceRetries: false));
      }
    });
  }

  Future<void> _handleSilentRecognizerStop({bool busyDelay = false}) async {
    final sub = _speechSub;
    _speechSub = null;
    if (sub != null) {
      unawaited(sub.cancel());
    }
    if (!ref.mounted) return;
    if (_utteranceBuffer.isNotEmpty && _utteranceFlushTimer == null) {
      _startOrResetUtteranceFlushTimer(_utteranceBuffer.toString().trim());
    }
    final willRetry = state.is3dAgentVisible &&
        state.liveTalkEnabled &&
        (_resumeAllowed || _userWantsListening) &&
        !_permissionDenied &&
        !state.isSending;
    final nextPhase = _utteranceBuffer.isNotEmpty
        ? VoiceConversationPhase.waitingForContinuation
        : (state.isSpeaking
            ? VoiceConversationPhase.aiSpeaking
            : (state.isSending
                ? VoiceConversationPhase.processing
                : (willRetry && busyDelay
                    ? VoiceConversationPhase.reconnecting
                    : (willRetry
                        ? VoiceConversationPhase.listening
                        : VoiceConversationPhase.idle))));
    state = state.copyWith(
      isListening: false,
      livePartialTranscript: '',
      voicePhase: nextPhase,
    );
    if (willRetry) {
      _silentRetryCount++;
      final waitMs =
          busyDelay ? 600 : (_silentRetryCount <= 3 ? 250 : 500);
      _retryListenTimer?.cancel();
      _retryListenTimer = Timer(Duration(milliseconds: waitMs), () {
        if (!ref.mounted) return;
        if (state.is3dAgentVisible &&
            state.liveTalkEnabled &&
            (_resumeAllowed || _userWantsListening) &&
            !_permissionDenied &&
            !state.isSending &&
            !state.isListening) {
          unawaited(startListening(
            resetSilenceRetries: false,
            allowWhileSpeaking: state.isSpeaking,
          ));
        }
      });
    }
  }

  Future<void> _finalizeLiveTranscriptSubmission(
    String spokenText,
    String? targetLang, {
    bool finalSpeech = false,
    bool realtime = false,
    bool fromBufferedFlush = false,
    String? verbatimTranscript,
  }) async {
    if (!finalSpeech ||
        (!state.isListening && !realtime && !fromBufferedFlush)) {
      return;
    }
    final clean = spokenText.trim();
    _retryListenTimer?.cancel();
    if (isStopSpeakingCommand(clean)) {
      await interruptForBargeIn();
      return;
    }
    if (isShortAcknowledgement(clean) && _openDraft == null) {
      state = state.copyWith(
        livePartialTranscript: '',
        bufferedUtterance: '',
      );
      _scheduleResumeListeningIfAgentOpen(delayMs: 120);
      return;
    }
    final explicitLangCmd = detectExplicitResponseLanguageCommand(clean);
    if (explicitLangCmd != null) {
      setResponseLanguageMode(explicitLangCmd);
      targetLang = explicitLangCmd;
    }
    final sub = _speechSub;
    _speechSub = null;
    state = state.copyWith(
      isListening: false,
      livePartialTranscript: '',
      bufferedUtterance: '',
      voicePhase: VoiceConversationPhase.finalizingTranscript,
    );
    unawaited(sub?.cancel());
    if (!ref.mounted || clean.isEmpty) {
      if (ref.mounted) {
        state = state.copyWith(voicePhase: VoiceConversationPhase.idle);
      }
      return;
    }

    state = state.copyWith(
      voicePhase: VoiceConversationPhase.validatingLanguage,
    );

    // Preempt any earlier in-flight turn or spoken answer so the next voice
    // command is always accepted immediately.
    if (state.isSending || _activeTurnCancel != null) {
      _cancelInFlightVoiceTurn('interrupted', false);
    } else {
      _responseGenId++;
    }
    if (state.isSpeaking && state.allowInterruptions) {
      unawaited(stopSpeaking(interrupted: true));
    }

    _replyTimer = realtime ? (Stopwatch()..start()) : null;
    VoiceMetrics.record('turn', engine: realtime ? _duplex?.provider : (kIsWeb ? 'web' : 'android'),
        language: _liveLanguage, interruptions: state.allowInterruptions);
    final warning = emergencyGuidance(clean, _liveLanguage);
    final userMsg = ChatMessage(
      id: realtime && _currentTurn
          ? 'MSG-RT-$_liveSession-$_liveTurn'
          : 'MSG-LV-${DateTime.now().microsecondsSinceEpoch}',
      sender: ChatSender.user,
      kind: ChatMessageKind.text,
      timestamp: DateTime.now(),
      text: clean,
      transcript: verbatimTranscript ?? spokenText,
      isPending: true,
      isVoiceTurn: true,
    );
    state = state.copyWith(
      messages: <ChatMessage>[...state.messages, userMsg],
      isSending: true,
      // VOICE turns skip /api/chat/intent preflight for immediate response.
      isCheckingIntent: false,
      isGrievancePipelineActive: false,
      pendingQueryText: clean,
      voicePhase: VoiceConversationPhase.processing,
      agentMood: 'neutral',
      clearErrorBanner: warning.isEmpty,
      errorBanner: warning.isEmpty ? null : warning,
    );
    await _dispatchTextToBackend(
      userMsg,
      speakReply: true,
      explicitLanguage: targetLang,
      finalSpeech: finalSpeech,
      sourceMode: 'VOICE',
    );
  }

  Future<void> cancelListening({bool preserveUserIntent = false}) async {
    if (!preserveUserIntent) {
      _userWantsListening = false;
      _clearUtteranceBuffer();
    }
    _resumeAllowed = preserveUserIntent;
    _cancelTranscription();
    _listenEpoch++;
    final duplex = _duplex;
    _duplex = null;
    _voiceAuth?.close();
    _voiceAuth = null;
    _duplexRetryTimer?.cancel();
    if (duplex != null) await duplex.close();
    _retryListenTimer?.cancel();
    _utteranceMicActive = false;
    await _stopUtteranceMic();
    await _speechSub?.cancel();
    _speechSub = null;
    await _liveSpeech.cancelListening();
    if (!ref.mounted) return;
    final nextSpeaking = duplex != null ? false : state.isSpeaking;
    state = state.copyWith(
      isListening: false,
      isSpeaking: nextSpeaking,
      livePartialTranscript: '',
      bufferedUtterance:
          preserveUserIntent ? state.bufferedUtterance : '',
      voicePhase: nextSpeaking
          ? VoiceConversationPhase.aiSpeaking
          : (state.isSending
              ? VoiceConversationPhase.processing
              : (preserveUserIntent && _utteranceBuffer.isNotEmpty
                  ? VoiceConversationPhase.waitingForContinuation
                  : VoiceConversationPhase.idle)),
    );
  }

  void _applyChatResponse(
    String userMsgId,
    dynamic data, {
    bool speakReply = false,
    int? expectedGenId,
  }) {
    if (expectedGenId != null &&
        isStaleResponseGeneration(expectedGenId, _responseGenId)) {
      return;
    }
    String? returnedSession;
    String? botReply;
    String? speakText;
    String? transcript;
    String? returnedIntent;
    String? returnedMood;
    List<AgentTraceStep> parsedSteps = const <AgentTraceStep>[];
    LiveVoiceAnalysis? parsedAnalysis;
    GrievanceDraft? parsedDraft;
    String? securityNotice;
    List<String> blockedActions = const <String>[];
    String? securityEventId;
    var promptInjectionDetected = false;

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

      final rawTopNotice = data['security_notice']?.toString().trim();
      if (rawTopNotice != null && rawTopNotice.isNotEmpty) {
        securityNotice = rawTopNotice;
      }
      final rawTopEventId = data['security_event_id']?.toString().trim();
      if (rawTopEventId != null && rawTopEventId.isNotEmpty) {
        securityEventId = rawTopEventId;
      }
      promptInjectionDetected = data['prompt_injection_detected'] == true;
      final rawTopBlocked = data['blocked_actions'];
      if (rawTopBlocked is List) {
        blockedActions = rawTopBlocked
            .map((e) => e.toString().trim())
            .where((e) => e.isNotEmpty)
            .toList(growable: false);
      }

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
          fallbackSecurityEventId: securityEventId,
          fallbackPromptInjectionDetected: promptInjectionDetected,
          fallbackSecurityNotice: securityNotice,
          fallbackBlockedActions: blockedActions,
        );
        securityNotice ??= parsedAnalysis.securityNotice;
        if (blockedActions.isEmpty && parsedAnalysis.blockedActions.isNotEmpty) {
          blockedActions = parsedAnalysis.blockedActions;
        }
      } else if (securityNotice != null ||
          blockedActions.isNotEmpty ||
          promptInjectionDetected) {
        parsedAnalysis = LiveVoiceAnalysis(
          detectedLanguage: state.speechLangCode == 'auto'
              ? _liveLanguage
              : state.speechLangCode,
          intent: returnedIntent ?? 'security_blocked',
          agentSteps: parsedSteps,
          securityEventId: securityEventId,
          promptInjectionDetected: promptInjectionDetected,
          securityNotice: securityNotice,
          blockedActions: blockedActions,
        );
      }

      final rawDraft = data['draft'];
      if (rawDraft is Map<String, dynamic>) {
        parsedDraft = GrievanceDraft.fromJson(
          rawDraft,
          previous: state.activeDraft,
          analysis: rawAnalysis is Map<String, dynamic> ? rawAnalysis : null,
          catalog: state.categories,
        );
      } else if (data['draft_id'] != null) {
        parsedDraft = GrievanceDraft.fromJson(
          data,
          previous: state.activeDraft,
          analysis: rawAnalysis is Map<String, dynamic> ? rawAnalysis : null,
          catalog: state.categories,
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
          transcript: m.transcript ?? transcript,
          intent: effIntent,
        );
      }
      return m;
    }).toList();

    final responseText = (botReply ?? '').trim().isNotEmpty
        ? botReply!.trim()
        : ((speakText ?? '').trim().isNotEmpty
            ? speakText!.trim()
            : (securityNotice ?? '').trim());
    if (responseText.isNotEmpty || blockedActions.isNotEmpty) {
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
          securityNotice: securityNotice,
          blockedActions: blockedActions,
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
      _autoSaveActiveDraft(parsedDraft);
    }

    final resolvedMood = (returnedMood == 'happy' ||
            returnedMood == 'sad' ||
            returnedMood == 'neutral')
        ? returnedMood!
        : (parsedDraft != null ? 'happy' : 'neutral');

    final confirmedLang = (parsedAnalysis?.detectedLanguage ??
            parsedDraft?.confirmedLanguage ??
            parsedDraft?.language ??
            '')
        .trim()
        .toLowerCase()
        .split('-')
        .first;
    if (_validConcreteLangs.contains(confirmedLang)) {
      _liveLanguage = confirmedLang;
    }

    state = state.copyWith(
      sessionId: returnedSession ?? state.sessionId,
      messages: nextMessages,
      activeDraft: parsedDraft ?? state.activeDraft,
      latestAnalysis: parsedAnalysis ?? state.latestAnalysis,
      isSending: false,
      voicePhase: state.isSpeaking
          ? VoiceConversationPhase.aiSpeaking
          : VoiceConversationPhase.idle,
      agentMood: resolvedMood,
      clearIntentTelemetry: true,
      clearConfirmedTicket: parsedDraft != null,
    );

    var toSpeak = (speakText != null && speakText.trim().isNotEmpty)
        ? speakText.trim()
        : (botReply ?? '').trim();
    var spokeOrQueued = false;
    if ((isVoiceTurn || (speakReply && state.autoSpeakReplies)) &&
        toSpeak.isNotEmpty) {
      final ttsLang = _resolveResponseSpeechLang(
        detectedLang: parsedAnalysis?.detectedLanguage,
        draftLang: parsedDraft?.confirmedLanguage.isNotEmpty == true
            ? parsedDraft!.confirmedLanguage
            : parsedDraft?.language,
      );
      if (isVoiceTurn) {
        final source = state.messages.where((m) => m.id == userMsgId).firstOrNull;
        final warning = emergencyGuidance(source?.text ?? '', ttsLang);
        final facts = parsedDraft == null ? '' : draftReadback(parsedDraft, ttsLang, toSpeak);
        toSpeak = [warning, facts, toSpeak].where((s) => s.isNotEmpty).join(' ');
      }
      if (userMsgId.startsWith('MSG-RT-') && _currentTurn) {
        _speakTurn(toSpeak, expectedGenId: expectedGenId);
        spokeOrQueued = true;
      } else if (state.autoSpeakReplies &&
          (!isVoiceTurn || _resumeAllowed || _userWantsListening)) {
        unawaited(readAloud(
          toSpeak,
          languageCode: ttsLang,
          expectedGenId: expectedGenId,
        ));
        spokeOrQueued = true;
      }
    }
    if (!spokeOrQueued) {
      _scheduleResumeListeningIfAgentOpen();
    }
  }

  String _detectImageMimeType(Uint8List bytes, String filename) {
    if (bytes.length >= 8 &&
        bytes[0] == 0x89 &&
        bytes[1] == 0x50 &&
        bytes[2] == 0x4E &&
        bytes[3] == 0x47) {
      return 'image/png';
    }
    if (bytes.length >= 12 &&
        bytes[0] == 0x52 &&
        bytes[1] == 0x49 &&
        bytes[2] == 0x46 &&
        bytes[3] == 0x46 &&
        bytes[8] == 0x57 &&
        bytes[9] == 0x45 &&
        bytes[10] == 0x42 &&
        bytes[11] == 0x50) {
      return 'image/webp';
    }
    final lower = filename.trim().toLowerCase();
    if (lower.endsWith('.png')) return 'image/png';
    if (lower.endsWith('.webp')) return 'image/webp';
    return 'image/jpeg';
  }

  Future<void> _saveOfflineManualSnapshot({
    required String draftId,
    required String categoryId,
    required String category,
    required String subcategory,
    required String location,
    DraftLocation? selectedLocation,
    String? ward,
    String? affectedScope,
    required DraftUrgency urgency,
    required String description,
    GrievanceDraft? baseDraft,
  }) async {
    final userId = ref.read(authProvider).user?.id ?? '';
    if (userId.isEmpty || draftId.trim().isEmpty) return;
    final hasMatchingLoc = selectedLocation?.label == location.trim();
    final taluka = hasMatchingLoc
        ? selectedLocation!.taluka.trim()
        : (baseDraft?.broadLocationTaluka ?? '');
    final locality = hasMatchingLoc
        ? selectedLocation!.locality.trim()
        : (baseDraft?.broadLocationLocality ?? '');
    final lat = hasMatchingLoc ? selectedLocation!.latitude : null;
    final lng = hasMatchingLoc ? selectedLocation!.longitude : null;
    final snapshot = <String, dynamic>{
      'draft_id': draftId,
      'session_id': baseDraft?.sessionId ?? state.sessionId,
      'version': baseDraft?.version ?? 1,
      'status': baseDraft?.status ?? 'DRAFT',
      'language': baseDraft?.language ?? _langCode,
      if (categoryId.isNotEmpty) 'category_id': categoryId,
      'category': category.trim(),
      'subcategory': subcategory.trim(),
      'department': baseDraft?.department ?? '',
      'description': description.trim(),
      'location': location.trim(),
      if (taluka.isNotEmpty) 'broad_location_taluka': taluka,
      if (locality.isNotEmpty) 'broad_location_locality': locality,
      if (lat != null && lng != null && lat.isFinite && lng.isFinite) ...{
        'latitude': lat,
        'longitude': lng,
      },
      'ward': (ward ?? '').trim(),
      'urgency': urgency.apiValue,
      if (affectedScope != null && affectedScope.trim().isNotEmpty)
        'affected_scope': affectedScope.trim(),
      'missing_details': baseDraft?.missingDetails ?? const <String>[],
      'attachments': (baseDraft?.attachments ?? const <DraftAttachment>[])
          .map((a) => <String, dynamic>{
                'att_id': a.attId,
                'filename': a.filename,
                'file_uri': a.fileUri,
                'thumbnail_uri': a.thumbnailUri,
                'size_bytes': a.sizeBytes,
                'exif_stripped': a.exifStripped,
                'contains_faces': a.containsFaces,
              })
          .toList(growable: false),
    };
    final record = OfflineDraftRecord(
      draftId: draftId,
      userId: userId,
      category: category.trim(),
      subcategory: subcategory.trim(),
      description: description.trim(),
      location: location.trim(),
      requiredFields: <String, dynamic>{
        if (categoryId.isNotEmpty) 'category_id': categoryId,
        'category': category.trim(),
        'subcategory': subcategory.trim(),
        'location': location.trim(),
        'ward': (ward ?? '').trim(),
        'urgency': urgency.apiValue,
        'description': description.trim(),
        if (affectedScope != null && affectedScope.trim().isNotEmpty)
          'affected_scope': affectedScope.trim(),
        if (lat != null && lng != null && lat.isFinite && lng.isFinite) ...{
          'latitude': lat,
          'longitude': lng,
        },
      },
      attachments: (snapshot['attachments'] as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .toList(growable: false),
      conversationProgress: <String, dynamic>{
        'session_id': baseDraft?.sessionId ?? state.sessionId,
        'source': 'manual_form',
        'version': baseDraft?.version ?? 1,
      },
      updatedAt: DateTime.now().toUtc(),
      submissionStatus: GrievanceReliabilityStatus.offline,
      missingDetails: baseDraft?.missingDetails ?? const <String>[],
      draftSnapshot: snapshot,
    );
    try {
      await ref.read(offlineReliabilityProvider.notifier).saveDraft(record);
    } catch (_) {
      // Best-effort local persistence; caller still shows the network error.
    }
  }

  /// Patches an open draft using natural language (`POST /api/drafts/{id}/patch`).
  Future<({bool ok, String? reply, String? error})> patchDraftViaChat(
    String draftId,
    String instruction,
  ) async {
    final trimmed = instruction.trim();
    if (trimmed.isEmpty || state.isModifying || state.isConfirming) {
      return (ok: false, reply: null, error: null);
    }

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
            catalog: state.categories,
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
            catalog: state.categories,
          );
        }
      }

      if (updatedDraft != null) {
        if (state.messages.any((m) => m.isVoiceTurn)) {
          VoiceMetrics.record('draft_edited', language: _liveLanguage);
        }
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
    String? affectedScope,
    required DraftUrgency urgency,
    required String description,
    PickedEvidenceImage? pendingPhoto,
    List<PickedEvidenceImage> pendingPhotos = const <PickedEvidenceImage>[],
  }) async {
    if (state.isModifying || state.isSending || state.isConfirming) {
      return (ok: false, draft: null, polish: null, error: null);
    }
    final photosToUpload = <PickedEvidenceImage>[
      if (pendingPhoto != null) pendingPhoto,
      ...pendingPhotos,
    ].take(3).toList(growable: false);
    final previousDraftId = state.activeDraft?.draftId;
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
          if (subcategory != null && subcategory.trim().isNotEmpty)
            'subcategory': subcategory.trim(),
          'location': location.trim(),
          if (selectedLocation?.label == location.trim())
            ...selectedLocation!.fields,
          if (ward != null && ward.trim().isNotEmpty) 'ward': ward.trim(),
          if (affectedScope != null && affectedScope.trim().isNotEmpty)
            'affected_scope': affectedScope.trim(),
          'urgency': urgency.apiValue,
          'description': description.trim(),
          'session_id': state.sessionId,
          'language': _langCode,
        },
      );
      if (!ref.mounted) {
        return (ok: false, draft: null, polish: null, error: null);
      }

      final data = response.data;
      final hasDraftPayload = data is Map<String, dynamic> &&
          (data['draft'] is Map<String, dynamic> || data['draft_id'] != null);
      if (!hasDraftPayload) {
        const msg = 'Could not create your draft right now. Please try again.';
        _markMessageFailed(userMsgId, msg);
        state = state.copyWith(
          isModifying: false,
          isSending: false,
          errorBanner: msg,
        );
        return (ok: false, draft: null, polish: null, error: msg);
      }

      _applyChatResponse(userMsgId, data, speakReply: state.autoSpeakReplies);

      final created = state.activeDraft;
      if (created == null ||
          created.draftId.isEmpty ||
          (previousDraftId != null &&
              previousDraftId.isNotEmpty &&
              created.draftId == previousDraftId)) {
        const msg = 'Could not confirm your created draft right now. Please try again.';
        _markMessageFailed(userMsgId, msg);
        state = state.copyWith(
          isModifying: false,
          isSending: false,
          errorBanner: msg,
        );
        return (ok: false, draft: null, polish: null, error: msg);
      }

      PolishSuggestionResult? polish;
      final rawPolish = data['polish'] ?? data['polish_suggestion'];
      if (rawPolish is Map<String, dynamic> && rawPolish['improved'] != null) {
        final rawChanges = rawPolish['changes'];
        polish = PolishSuggestionResult(
          improved: rawPolish['improved'].toString(),
          improvedEn: rawPolish['improved_en']?.toString(),
          changes: rawChanges is List
              ? rawChanges.map((e) => e.toString()).toList(growable: false)
              : const <String>[],
        );
      }

      String? photoWarning;
      var failedUploads = 0;
      String? lastUploadError;
      for (final photo in photosToUpload) {
        final ok = await attachEvidenceImage(created.draftId, photo);
        if (!ok) {
          failedUploads++;
          lastUploadError = state.errorBanner;
        }
      }
      if (failedUploads > 0) {
        photoWarning = failedUploads == 1
            ? (lastUploadError ??
                'Draft created, but 1 photo failed to upload. You can attach it from the draft card.')
            : 'Draft created, but $failedUploads photos failed to upload. You can attach them from the draft card.';
      }

      if (ref.mounted) {
        state = state.copyWith(
          isModifying: false,
          isSending: false,
          errorBanner: photoWarning,
        );
      }
      return (
        ok: true,
        draft: state.activeDraft,
        polish: polish,
        error: photoWarning,
      );
    } on ApiException catch (e) {
      if (!ref.mounted) {
        return (ok: false, draft: null, polish: null, error: e.message);
      }
      final isOffline = e.isNetworkError || e.isTimeout;
      if (isOffline) {
        await _saveOfflineManualSnapshot(
          draftId: 'LOCAL-$userMsgId',
          categoryId: categoryId ?? '',
          category: category,
          subcategory: subcategory ?? '',
          location: location,
          selectedLocation: selectedLocation,
          ward: ward,
          affectedScope: affectedScope,
          urgency: urgency,
          description: description,
        );
      }
      if (!ref.mounted) {
        return (ok: false, draft: null, polish: null, error: e.message);
      }
      final banner = isOffline
          ? '${e.message} Your draft was saved locally on this device.'
          : e.message;
      _markMessageFailed(userMsgId, banner, isOffline: isOffline);
      state = state.copyWith(
          isModifying: false, isSending: false, errorBanner: banner);
      return (ok: false, draft: null, polish: null, error: banner);
    } catch (_) {
      const msg = 'Unable to submit manual report right now.';
      await _saveOfflineManualSnapshot(
        draftId: 'LOCAL-$userMsgId',
        categoryId: categoryId ?? '',
        category: category,
        subcategory: subcategory ?? '',
        location: location,
        selectedLocation: selectedLocation,
        ward: ward,
        affectedScope: affectedScope,
        urgency: urgency,
        description: description,
      );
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
      final data = response.data;
      final rawDraft = data is Map<String, dynamic> ? data['draft'] : null;
      if (rawDraft is! Map<String, dynamic>) {
        state = state.copyWith(
            errorBanner: 'Unable to save location. Please retry.');
        return;
      }
      final updated = GrievanceDraft.fromJson(
        rawDraft,
        previous: state.activeDraft,
        catalog: state.categories,
      );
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
    String? categoryId,
    required String category,
    String? subcategory,
    required String location,
    DraftLocation? selectedLocation,
    String? ward,
    String? affectedScope,
    required DraftUrgency urgency,
    required String description,
    List<String>? missingDetails,
  }) async {
    if (state.isModifying || state.isConfirming) {
      return (ok: false, polish: null, error: null);
    }
    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      final response = await _api.put<dynamic>(
        '/api/drafts/$draftId',
        data: <String, dynamic>{
          if (categoryId != null && categoryId.isNotEmpty)
            'category_id': categoryId,
          if (category.trim().isNotEmpty) 'category': category.trim(),
          if (subcategory != null && subcategory.trim().isNotEmpty)
            'subcategory': subcategory.trim(),
          'location': location.trim(),
          if (selectedLocation?.label == location.trim())
            ...selectedLocation!.fields,
          if (ward != null) 'ward': ward.trim(),
          if (affectedScope != null)
            'affected_scope': affectedScope.trim(),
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
            catalog: state.categories,
          );
        } else if (data['draft_id'] != null) {
          updatedDraft = GrievanceDraft.fromJson(
            data,
            previous: state.activeDraft,
            catalog: state.categories,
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

      if (updatedDraft == null) {
        const msg = 'Could not confirm your saved changes right now. Please try again.';
        state = state.copyWith(isModifying: false, errorBanner: msg);
        return (ok: false, polish: null, error: msg);
      }

      _syncDraftIntoMessages(updatedDraft);
      state = state.copyWith(isModifying: false);
      return (ok: true, polish: polish, error: null);
    } on ApiException catch (e) {
      if (!ref.mounted) return (ok: false, polish: null, error: e.message);
      final isOffline = e.isNetworkError || e.isTimeout;
      if (isOffline) {
        await _saveOfflineManualSnapshot(
          draftId: draftId,
          categoryId: categoryId ?? '',
          category: category,
          subcategory: subcategory ?? '',
          location: location,
          selectedLocation: selectedLocation,
          ward: ward,
          affectedScope: affectedScope,
          urgency: urgency,
          description: description,
          baseDraft:
              state.activeDraft?.draftId == draftId ? state.activeDraft : null,
        );
      }
      if (!ref.mounted) return (ok: false, polish: null, error: e.message);
      final banner = isOffline
          ? '${e.message} Your edits were saved locally on this device.'
          : e.message;
      state = state.copyWith(isModifying: false, errorBanner: banner);
      return (ok: false, polish: null, error: banner);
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
    bool apply = false,
  }) async {
    if (state.isModifying || state.isConfirming) {
      return (result: null, error: null);
    }
    state = state.copyWith(isModifying: true, clearErrorBanner: true);
    try {
      final response = await _api.post<dynamic>(
        '/api/drafts/$draftId/polish',
        data: <String, dynamic>{
          'text': text.trim(),
          'description': text.trim(),
          'language': language,
          if (apply) 'apply': true,
        },
      );
      if (!ref.mounted) return (result: null, error: null);

      final data = response.data;
      if (apply &&
          data is Map<String, dynamic> &&
          data['draft'] is Map<String, dynamic>) {
        final updated = GrievanceDraft.fromJson(
          data['draft'] as Map<String, dynamic>,
          previous: state.activeDraft,
          catalog: state.categories,
        );
        _syncDraftIntoMessages(updated);
      }
      state = state.copyWith(isModifying: false);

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
    if (draftId.trim().isEmpty || state.isUploadingPhoto || state.isConfirming) {
      return false;
    }
    final active = state.activeDraft;
    if (active != null &&
        active.draftId == draftId &&
        active.attachments.length >= 3) {
      state = state.copyWith(
        errorBanner: 'Maximum 3 photos per draft.',
      );
      return false;
    }
    final mime = _detectImageMimeType(picked.bytes, picked.filename);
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
              contentType: DioMediaType.parse(mime),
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
                contentType: DioMediaType.parse(mime),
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
              'This photo could not be saved. Please try attaching it again.',
        );
        return false;
      }

      if (resData['draft'] is Map<String, dynamic>) {
        final previousAttsById = <String, DraftAttachment>{
          for (final a in state.activeDraft?.draftId == draftId
              ? state.activeDraft!.attachments
              : const <DraftAttachment>[])
            a.attId: a,
        };
        final serverDraft = GrievanceDraft.fromJson(
          resData['draft'] as Map<String, dynamic>,
          previous: state.activeDraft,
          catalog: state.categories,
        );
        final updatedAtts = serverDraft.attachments.map((a) {
          if (a.attId == newAtt.attId) return newAtt;
          final prev = previousAttsById[a.attId];
          if (prev != null) {
            return a.copyWith(
              localBytes: prev.localBytes,
              assetPath: prev.assetPath,
              rotationDeg: prev.rotationDeg,
              cropped: prev.cropped,
              enhanced: prev.enhanced,
              sizeBytes: a.sizeBytes > 0 ? a.sizeBytes : prev.sizeBytes,
            );
          }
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

  Future<bool> removeAttachment(String draftId, String attId) async {
    if (state.isConfirming) return false;
    final current = state.activeDraft;
    final previous = (current != null && current.draftId == draftId)
        ? current
        : null;
    if (previous != null) {
      final filtered =
          previous.attachments.where((a) => a.attId != attId).toList();
      _syncDraftIntoMessages(previous.copyWith(attachments: filtered));
    }
    try {
      await _api.delete<dynamic>('/api/drafts/$draftId/attachments/$attId');
      return true;
    } on ApiException catch (e) {
      if (e.statusCode == 404) return true;
      if (ref.mounted) {
        if (previous != null && state.activeDraft?.draftId == draftId) {
          _syncDraftIntoMessages(previous);
        }
        state = state.copyWith(errorBanner: e.message);
      }
      return false;
    } catch (_) {
      if (ref.mounted) {
        if (previous != null && state.activeDraft?.draftId == draftId) {
          _syncDraftIntoMessages(previous);
        }
        state = state.copyWith(errorBanner: 'Unable to remove photo.');
      }
      return false;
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
    final openDraft = _openDraft;
    if (openDraft == null || !openDraft.canSubmit || openDraft.location.trim().isEmpty) {
      state = state.copyWith(
        errorBanner:
            'Please provide the incident location before submitting your grievance.',
      );
      return null;
    }
    final startedSession = state.sessionId;
    final userId = ref.read(authProvider).user?.id ?? '';
    if (userId.isEmpty) {
      state = state.copyWith(
        errorBanner: 'Please sign in again before submitting your grievance.',
      );
      return null;
    }
    final offlineStore = ref.read(offlineGrievanceStoreProvider);
    final syncService = ref.read(submissionSyncServiceProvider);
    final submissionPayload = <String, dynamic>{
      'draft_id': draftId,
      'expected_version': openDraft.version,
      'submit_anyway': false,
      'category_id': openDraft.categoryId,
      'category': openDraft.category,
      'subcategory': openDraft.subcategory,
      'department': openDraft.department,
      'description': openDraft.description,
      'location': openDraft.location,
      'ward': openDraft.ward,
      'urgency': openDraft.urgency.apiValue,
      'language': openDraft.language,
      'confirmed_by_citizen': true,
    };
    state = state.copyWith(
      isConfirming: true,
      clearErrorBanner: true,
      reliabilityStatus: GrievanceReliabilityStatus.syncing,
      clearReliabilityMessage: true,
    );
    _autoSaveActiveDraft(
      openDraft,
      status: GrievanceReliabilityStatus.syncing,
    );
    final pendingRecord = await offlineStore.enqueueOrGetPending(
      draftId: draftId,
      userId: userId,
      payload: submissionPayload,
      status: GrievanceReliabilityStatus.syncing,
    );
    if (!ref.mounted || state.sessionId != startedSession) {
      await offlineStore.savePending(
        pendingRecord.copyWith(
          status: GrievanceReliabilityStatus.pendingSync,
          clearNextRetryAt: true,
        ),
      );
      await offlineStore.updateDraftStatus(
        draftId,
        GrievanceReliabilityStatus.draftSaved,
      );
      return null;
    }
    try {
      final operationId = 'confirm:$draftId:${openDraft.version}';
      final api = _api;
      dynamic data;
      try {
        final response = await api.post<dynamic>(
          '/api/drafts/$draftId/confirm',
          data: <String, dynamic>{
            'submit_anyway': false,
            'expected_version': openDraft.version,
            'confirmed_by_citizen': true,
            'operation_id': operationId,
          },
        );
        data = response.data;
      } on ApiException catch (e) {
        if (!ref.mounted || state.sessionId != startedSession) {
          await offlineStore.updateDraftStatus(
            draftId,
            GrievanceReliabilityStatus.draftSaved,
          );
          return null;
        }
        if (!e.isTimeout && !e.isNetworkError && e.statusCode != 409) rethrow;
        // A timeout/409 can occur after commit. Only check the owner's receipt
        // and preserve the original error if receipt lookup fails or is absent.
        Map<String, dynamic>? committedReceipt;
        try {
          final receipt =
              await api.get<dynamic>('/api/voice/operations/$operationId');
          final result = receipt.data;
          if (result is Map<String, dynamic> &&
              result['operation_id'] == operationId &&
              result['status'] == 'COMMITTED' &&
              result['ticket_id'] is String &&
              (result['ticket_id'] as String).trim().isNotEmpty) {
            committedReceipt = result;
          }
        } catch (_) {
          committedReceipt = null;
        }
        if (committedReceipt == null) {
          rethrow;
        }
        data = <String, dynamic>{'ticket_id': committedReceipt['ticket_id']};
      }
      if (!ref.mounted || state.sessionId != startedSession) return null;
      if (_openDraft?.draftId != draftId || _openDraft?.version != openDraft.version) {
        state = state.copyWith(isConfirming: false);
        return null;
      }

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
          'priority_band': state.activeDraft?.displayPriority.apiValue ?? 'MEDIUM',
        });
      }

      if (createdTicket != null) {
        ref.read(dashboardProvider.notifier).upsertTicket(createdTicket);
      }

      if (ticketId.isEmpty) {
        final now = DateTime.now().toUtc();
        final nextAttempt = pendingRecord.attemptCount + 1;
        await offlineStore.savePending(
          pendingRecord.copyWith(
            attemptCount: nextAttempt,
            lastRetryAt: now,
            nextRetryAt:
                now.add(SubmissionSyncService.computeBackoff(nextAttempt)),
            status: GrievanceReliabilityStatus.pendingSync,
            lastError:
                'No ticket number returned. Saved safely for verification.',
          ),
        );
        await offlineStore.updateDraftStatus(
          draftId,
          GrievanceReliabilityStatus.pendingSync,
          updatedAt: now,
        );
        unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
        state = state.copyWith(
            isConfirming: false,
            agentMood: 'sad',
            reliabilityStatus: GrievanceReliabilityStatus.pendingSync,
            reliabilityMessage:
                'No ticket number returned. Your draft is saved safely — retry or check history.',
            errorBanner:
                'No ticket number returned. Check your history before retrying.');
        return null;
      }
      await offlineStore.removePending(pendingRecord.idempotencyKey);
      await offlineStore.updateDraftStatus(
        draftId,
        GrievanceReliabilityStatus.submitted,
      );
      syncService.markOnlineConfirmed(ticketId);
      unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
      final resolvedTicketId = ticketId;
      final rawServerDraft =
          data is Map<String, dynamic> ? data['draft'] : null;
      final confirmedDraft = rawServerDraft is Map<String, dynamic>
          ? GrievanceDraft.fromJson(
              rawServerDraft,
              previous: state.activeDraft,
              catalog: state.categories,
            ).copyWith(status: 'CONFIRMED')
          : state.activeDraft?.copyWith(status: 'CONFIRMED');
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
        reliabilityStatus: GrievanceReliabilityStatus.submitted,
        reliabilityMessage:
            ReliabilityMessages.submittedSuccessWithTicket(resolvedTicketId),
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
      if (!ref.mounted || state.sessionId != startedSession) return null;
      final retryable = e.isNetworkError ||
          e.isTimeout ||
          (e.statusCode != null &&
              (e.statusCode! >= 500 ||
                  e.statusCode == 408 ||
                  e.statusCode == 429));
      if (retryable) {
        final now = DateTime.now().toUtc();
        final nextAttempt = pendingRecord.attemptCount + 1;
        await offlineStore.savePending(
          pendingRecord.copyWith(
            attemptCount: nextAttempt,
            lastRetryAt: now,
            nextRetryAt:
                now.add(SubmissionSyncService.computeBackoff(nextAttempt)),
            status: GrievanceReliabilityStatus.pendingSync,
            lastError: e.message,
          ),
        );
        final draftState = (e.isNetworkError || e.isTimeout)
            ? GrievanceReliabilityStatus.offline
            : GrievanceReliabilityStatus.pendingSync;
        await offlineStore.updateDraftStatus(
          draftId,
          draftState,
          updatedAt: now,
        );
        if (e.isNetworkError || e.isTimeout) {
          syncService.markOfflineSaved();
        }
        unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
        state = state.copyWith(
          isConfirming: false,
          agentMood: 'neutral',
          clearErrorBanner: true,
          reliabilityStatus: GrievanceReliabilityStatus.pendingSync,
          reliabilityMessage: ReliabilityMessages.offlineSaved,
        );
        return null;
      }
      // Non-retryable client/auth errors (including 409 Conflict & 401) must never spin or auto-retry.
      if (e.statusCode == 401) {
        await offlineStore.savePending(
          pendingRecord.copyWith(
            status: GrievanceReliabilityStatus.pendingSync,
            clearNextRetryAt: true,
            lastError: e.message,
          ),
        );
        await offlineStore.updateDraftStatus(
          draftId,
          GrievanceReliabilityStatus.draftSaved,
        );
        unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
      } else {
        await offlineStore.removePending(pendingRecord.idempotencyKey);
        await offlineStore.updateDraftStatus(
          draftId,
          GrievanceReliabilityStatus.draftSaved,
        );
        unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
      }
      state = state.copyWith(
        isConfirming: false,
        agentMood: 'sad',
        reliabilityStatus: GrievanceReliabilityStatus.draftSaved,
        clearReliabilityMessage: true,
        errorBanner: e.message,
      );
      return null;
    } catch (_) {
      if (!ref.mounted || state.sessionId != startedSession) return null;
      final now = DateTime.now().toUtc();
      final nextAttempt = pendingRecord.attemptCount + 1;
      await offlineStore.savePending(
        pendingRecord.copyWith(
          attemptCount: nextAttempt,
          lastRetryAt: now,
          nextRetryAt:
              now.add(SubmissionSyncService.computeBackoff(nextAttempt)),
          status: GrievanceReliabilityStatus.pendingSync,
          lastError: ReliabilityMessages.offlineSaved,
        ),
      );
      await offlineStore.updateDraftStatus(
        draftId,
        GrievanceReliabilityStatus.offline,
        updatedAt: now,
      );
      syncService.markOfflineSaved();
      unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
      state = state.copyWith(
        isConfirming: false,
        agentMood: 'neutral',
        clearErrorBanner: true,
        reliabilityStatus: GrievanceReliabilityStatus.pendingSync,
        reliabilityMessage: ReliabilityMessages.offlineSaved,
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
        clearReliabilityStatus: true,
        clearReliabilityMessage: true,
      );
      await ref.read(offlineGrievanceStoreProvider).deleteDraft(draftId);
      await ref
          .read(offlineGrievanceStoreProvider)
          .removePendingByDraftId(draftId);
      unawaited(ref.read(offlineReliabilityProvider.notifier).refresh());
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
    _duplexRecoverAttempts = 0;
    _pausedForBackground = false;
    if (autoListen) {
      _userWantsListening = true;
      _permissionDenied = false;
    }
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
    _userWantsListening = false;
    _pausedForBackground = false;
    _retryListenTimer?.cancel();
    _duplexRetryTimer?.cancel();
    _bargeInTimer?.cancel();
    _bargeInTimer = null;
    _clearUtteranceBuffer();
    _cancelInFlightVoiceTurn('dock_closed');
    state = state.copyWith(
      is3dAgentVisible: false,
      bufferedUtterance: '',
      voicePhase: VoiceConversationPhase.idle,
    );
    await cancelListening();
    if (!ref.mounted) return;
    await stopSpeaking();
  }

  Future<void> toggle3dAgentDock({bool autoListen = true}) async {
    if (state.is3dAgentVisible) {
      await close3dAgentDock();
    } else {
      await open3dAgentDock(autoListen: autoListen);
    }
  }

  void toggleLiveTalk() {
    _liveTalkEpoch++;
    final next = !state.liveTalkEnabled;
    if (!next &&
        (state.isListening || _duplex != null || _listenStartInFlight)) {
      unawaited(cancelListening());
    }
    state = state.copyWith(liveTalkEnabled: next);
    _persistPref((prefs) => prefs.setBool(liveTalkPrefKey, next));
  }

  Future<void> _stopReader() async {
    final reader = _reader;
    _reader = null;
    await reader?.close();
  }

  Future<bool> _readWithCloudVoice(
      String text, String language, int request) async {
    // Primary voice output is always the best on-device local female voice
    // for Marathi (mr-IN), Hindi (hi-IN), and Indian English (en-IN).
    return false;
  }

  Future<void> readAloud(
    String text, {
    String? languageCode,
    int? expectedGenId,
  }) async {
    if (expectedGenId != null &&
        isStaleResponseGeneration(expectedGenId, _responseGenId)) {
      return;
    }
    final resumeAfter = _userWantsListening &&
        state.is3dAgentVisible &&
        state.liveTalkEnabled &&
        !_permissionDenied;
    if (_duplex != null) {
      await cancelListening(preserveUserIntent: resumeAfter);
    }
    final clean = text.trim();
    if (clean.isEmpty) {
      if (resumeAfter) _scheduleResumeListeningIfAgentOpen(delayMs: 120);
      return;
    }
    _liveSpeech.unlockAudioGesture();
    final targetLang = _resolveResponseSpeechLang(
      detectedLang: languageCode,
      fallbackLang: state.latestAnalysis?.detectedLanguage ??
          (state.activeDraft?.confirmedLanguage.isNotEmpty == true
              ? state.activeDraft!.confirmedLanguage
              : state.activeDraft?.language),
    );
    final requestToken = ++_speakRequestToken;
    await _stopReader();
    if (!ref.mounted ||
        requestToken != _speakRequestToken ||
        (expectedGenId != null &&
            isStaleResponseGeneration(expectedGenId, _responseGenId))) {
      return;
    }
    _completePendingSpeech();
    await _hardware.stopSpeaking();
    if (!ref.mounted ||
        requestToken != _speakRequestToken ||
        (expectedGenId != null &&
            isStaleResponseGeneration(expectedGenId, _responseGenId))) {
      return;
    }

    _activeSpokenReply = clean;
    _lastSpokenReply = clean;
    _ttsEchoCooldownUntil = DateTime.now().add(const Duration(seconds: 60));
    if (_utteranceMicActive) {
      _suppressUtteranceMic(!kIsWeb || !state.allowInterruptions);
    }
    state = state.copyWith(
      isSpeaking: true,
      voicePhase: VoiceConversationPhase.aiSpeaking,
    );
    // Keep non-duplex Web / Android SpeechRecognizer stopped during TTS to avoid
    // Android speaker audio feeding back into the citizen's microphone buffer.
    _bargeInTimer?.cancel();
    _bargeInTimer = null;
    if (state.isListening && !_utteranceMicActive && !kIsWeb && _duplex == null) {
      await cancelListening(preserveUserIntent: resumeAfter);
    }
    if (state.allowInterruptions && !_utteranceMicActive && !kIsWeb && _duplex == null && resumeAfter) {
      unawaited(_liveSpeech.startBargeInMonitor(
        onBargeIn: () {
          if (ref.mounted &&
              requestToken == _speakRequestToken &&
              state.isSpeaking &&
              state.allowInterruptions) {
            unawaited(interruptForBargeIn());
          }
        },
        onLevel: (level) {
          if (ref.mounted && requestToken == _speakRequestToken) {
            micLevelNotifier.value = level;
          }
        },
      ));
    }
    try {
      final played = await _readWithCloudVoice(clean, targetLang, requestToken);
      if (!played &&
          ref.mounted &&
          requestToken == _speakRequestToken &&
          (expectedGenId == null ||
              !isStaleResponseGeneration(expectedGenId, _responseGenId))) {
        final spoken = await _hardware.speakText(clean, languageCode: targetLang);
        final notice = _hardware.lastVoiceFallbackNotice;
        if ((!spoken || notice != null) &&
            ref.mounted &&
            requestToken == _speakRequestToken &&
            notice != null) {
          state = state.copyWith(errorBanner: notice);
        }
      }
    } finally {
      _bargeInTimer?.cancel();
      _bargeInTimer = null;
      unawaited(_liveSpeech.stopBargeInMonitor());
      if (_utteranceMicActive) {
        _suppressUtteranceMic(false);
      }
      if (ref.mounted && requestToken == _speakRequestToken) {
        _activeSpokenReply = '';
        _ttsEchoCooldownUntil =
            DateTime.now().add(const Duration(milliseconds: 2200));
        state = state.copyWith(
          isSpeaking: false,
          voicePhase: state.isListening
              ? (_utteranceBuffer.isNotEmpty
                  ? VoiceConversationPhase.waitingForContinuation
                  : VoiceConversationPhase.listening)
              : VoiceConversationPhase.idle,
        );
      }
      if (resumeAfter && !state.isListening) {
        _scheduleResumeListeningIfAgentOpen(delayMs: 320);
      }
    }
  }

  bool _canTryHttpsDuplex() =>
      _serverVoiceCaps?.transport == 'legacy_websocket' &&
      _serverVoiceCaps?.realtimeDuplexReady == true &&
      _serverVoiceCaps?.serverTtsAvailable == true &&
      _serverVoiceCaps?.aecSupported == true;

  void _autoSaveActiveDraft(
    GrievanceDraft draft, {
    GrievanceReliabilityStatus status = GrievanceReliabilityStatus.draftSaved,
  }) {
    if (draft.draftId.trim().isEmpty ||
        draft.isCancelled ||
        draft.isConfirmed ||
        draft.status.toUpperCase() == 'SUBMITTED') {
      return;
    }
    final userId = ref.read(authProvider).user?.id ?? '';
    if (userId.isEmpty) {
      return;
    }
    final record = OfflineDraftRecord.fromGrievanceDraft(
      draft,
      userId: userId,
      status: status,
    );
    unawaited(ref.read(offlineReliabilityProvider.notifier).saveDraft(record));
  }

  /// Removes the active draft from chat state when deleted via Saved Drafts.
  void clearActiveDraftIfMatches(String draftId) {
    if (state.activeDraft?.draftId != draftId) return;
    final cleaned =
        state.messages.where((m) => m.draftId != draftId).toList();
    state = state.copyWith(
      clearDraft: true,
      messages: cleaned,
      clearReliabilityStatus: true,
      clearReliabilityMessage: true,
    );
  }

  /// Restores a locally saved draft into chat without generating a new draft ID.
  void restoreOfflineDraft(OfflineDraftRecord record) {
    final activeUserId = ref.read(authProvider).user?.id ?? '';
    if (activeUserId.isNotEmpty &&
        record.userId.isNotEmpty &&
        record.userId != activeUserId) {
      return;
    }
    if (activeUserId.isNotEmpty && record.userId.isEmpty) {
      return;
    }
    final restored = record.toGrievanceDraft();
    final sessionId = restored.sessionId.trim().isNotEmpty
        ? restored.sessionId
        : state.sessionId;
    final sameSession = sessionId == state.sessionId;
    final cleaned = sameSession
        ? state.messages.where((m) => m.kind != ChatMessageKind.draft).toList()
        : <ChatMessage>[];
    cleaned.add(
      ChatMessage(
        id: 'MSG-DRF-${restored.draftId}-v${restored.version}',
        sender: ChatSender.bot,
        kind: ChatMessageKind.draft,
        timestamp: record.updatedAt.toLocal(),
        draftId: restored.draftId,
      ),
    );
    final restoredStatus =
        record.submissionStatus == GrievanceReliabilityStatus.syncing
            ? GrievanceReliabilityStatus.pendingSync
            : record.submissionStatus;
    final restoredMsg = switch (restoredStatus) {
      GrievanceReliabilityStatus.offline => ReliabilityMessages.offlineSaved,
      GrievanceReliabilityStatus.pendingSync =>
        'Saved safely on this device and waiting to sync.',
      _ => null,
    };
    state = state.copyWith(
      sessionId: sessionId,
      activeDraft: restored,
      messages: cleaned,
      clearErrorBanner: true,
      clearConfirmedTicket: true,
      isSending: false,
      isConfirming: false,
      isModifying: false,
      reliabilityStatus: restoredStatus,
      reliabilityMessage: restoredMsg,
      clearReliabilityMessage: restoredMsg == null,
    );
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
      reliabilityStatus: GrievanceReliabilityStatus.draftSaved,
    );
    _autoSaveActiveDraft(updatedDraft);
  }
}

final chatProvider =
    NotifierProvider<ChatNotifier, ChatState>(ChatNotifier.new);
