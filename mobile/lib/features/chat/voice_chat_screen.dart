import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/notifications_sheet.dart';
import '../auth/auth_provider.dart';
import '../dashboard/dashboard_provider.dart';
import 'ai_agent_planning_card.dart';
import 'ai_siri_voice_orb.dart';
import 'chat_models.dart';
import 'chat_provider.dart';
import 'draft_card_widget.dart';
import 'modify_draft_screen.dart';
import 'voice_hardware_service.dart';

/// Default centre tab (index 1): Voice-first conversational grievance intake,
/// AI Draft preview, Modify Draft launcher, and Citizen Confirmation Gate.
class VoiceChatScreen extends ConsumerStatefulWidget {
  const VoiceChatScreen({super.key});

  @override
  ConsumerState<VoiceChatScreen> createState() => _VoiceChatScreenState();
}

class _VoiceChatScreenState extends ConsumerState<VoiceChatScreen> {
  final TextEditingController _composerController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  final FocusNode _composerFocus = FocusNode();

  bool _hasTypedText = false;

  @override
  void initState() {
    super.initState();
    _composerController.addListener(() {
      final nonEmpty = _composerController.text.trim().isNotEmpty;
      if (nonEmpty != _hasTypedText) {
        setState(() => _hasTypedText = nonEmpty);
      }
    });
  }

  @override
  void dispose() {
    _composerController.dispose();
    _scrollController.dispose();
    _composerFocus.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: AppMotion.fast,
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _sendText() async {
    final text = _composerController.text.trim();
    if (text.isEmpty) return;
    _composerController.clear();
    await ref.read(chatProvider.notifier).sendTextMessage(text);
    _scrollToBottom();
  }

  Future<void> _openModifyDraft(
    GrievanceDraft draft, {
    ModifyDraftMode mode = ModifyDraftMode.chat,
  }) async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ModifyDraftScreen(
          draftId: draft.draftId,
          initialMode: mode,
          initialDraft: draft,
        ),
      ),
    );
  }

  Future<void> _confirmDraftGate(GrievanceDraft draft) async {
    final colors = context.appColors;
    final strings = ref.read(stringsProvider);

    final approved = await showModalBottomSheet<bool>(
      context: context,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) {
        final sheetColors = ctx.appColors;
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.s20,
              AppSpacing.s12,
              AppSpacing.s20,
              AppSpacing.s24,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Center(
                  child: Container(
                    width: 36,
                    height: 4,
                    decoration: BoxDecoration(
                      color: sheetColors.border,
                      borderRadius: BorderRadius.circular(AppRadius.full),
                    ),
                  ),
                ),
                const SizedBox(height: AppSpacing.s16),
                Text(strings.confirmDraftSheetTitle, style: ctx.appText.titleLarge),
                const SizedBox(height: AppSpacing.s8),
                Text(strings.confirmDraftSheetBody, style: ctx.appText.bodyMedium),
                const SizedBox(height: AppSpacing.s12),
                Container(
                  padding: const EdgeInsets.all(AppSpacing.s12),
                  decoration: BoxDecoration(
                    color: sheetColors.surfaceAlt,
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    border: Border.all(color: sheetColors.border),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${draft.draftId} · v${draft.version}',
                        style: ctx.appText.labelSmall?.copyWith(
                          color: sheetColors.primary,
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
                      ),
                      const SizedBox(height: AppSpacing.s4),
                      Text(
                        '${draft.categoryDisplay} · ${draft.location}',
                        style: ctx.appText.bodyLarge,
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.s16),
                PrimaryButton(
                  label: strings.confirmSubmitDraft,
                  leadingIcon: LucideIcons.circleCheck,
                  onPressed: () => Navigator.of(ctx).pop(true),
                ),
                const SizedBox(height: AppSpacing.s8),
                SecondaryButton(
                  label: strings.cancelLabel,
                  onPressed: () => Navigator.of(ctx).pop(false),
                ),
              ],
            ),
          ),
        );
      },
    );

    if (approved == true && mounted) {
      await ref.read(chatProvider.notifier).confirmDraft(draft.draftId);
      _scrollToBottom();
    }
  }

  Future<void> _confirmCancelDraft(GrievanceDraft draft) async {
    final colors = context.appColors;
    final strings = ref.read(stringsProvider);

    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: colors.surface,
        title: Text(strings.cancelDraftSheetTitle),
        content: Text(strings.cancelDraftSheetBody),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(strings.keepMine),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: Text(
              strings.cancelDraft,
              style: TextStyle(color: colors.danger),
            ),
          ),
        ],
      ),
    );

    if (confirm == true && mounted) {
      await ref.read(chatProvider.notifier).cancelDraft(draft.draftId);
    }
  }

  Future<void> _showQuickAttachSheet(GrievanceDraft? draft) async {
    if (draft == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ref.read(stringsProvider).chatGreeting)),
      );
      return;
    }
    final colors = context.appColors;
    final strings = ref.read(stringsProvider);

    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) {
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.s20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(strings.addEvidenceSection, style: ctx.appText.titleLarge),
                const SizedBox(height: AppSpacing.s12),
                ListTile(
                  leading: Icon(LucideIcons.camera, color: colors.primary),
                  title: Text(strings.cameraSource),
                  onTap: () async {
                    Navigator.of(ctx).pop();
                    final picked = await ref
                        .read(voiceHardwareServiceProvider)
                        .pickAndCompressImage(source: ImageSource.camera);
                    if (picked != null && mounted) {
                      await ref
                          .read(chatProvider.notifier)
                          .attachEvidenceImage(draft.draftId, picked);
                    }
                  },
                ),
                ListTile(
                  leading: Icon(LucideIcons.image, color: colors.primary),
                  title: Text(strings.gallerySource),
                  onTap: () async {
                    Navigator.of(ctx).pop();
                    final picked = await ref
                        .read(voiceHardwareServiceProvider)
                        .pickAndCompressImage(source: ImageSource.gallery);
                    if (picked != null && mounted) {
                      await ref
                          .read(chatProvider.notifier)
                          .attachEvidenceImage(draft.draftId, picked);
                    }
                  },
                ),
                ListTile(
                  leading: Icon(LucideIcons.layers, color: colors.primary),
                  title: Text(strings.sampleEvidenceSource),
                  onTap: () {
                    Navigator.of(ctx).pop();
                    unawaited(
                      _openModifyDraft(draft, mode: ModifyDraftMode.manual),
                    );
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  void _handleOrbTap(ChatState chatState) {
    final notifier = ref.read(chatProvider.notifier);
    if (chatState.isRecording) {
      unawaited(notifier.stopAndSendRecording());
    } else if (chatState.isSpeaking) {
      unawaited(notifier.stopSpeaking());
    } else if (!chatState.isSending) {
      HapticFeedback.mediumImpact();
      unawaited(notifier.startRecording());
    }
  }

  Widget _buildSiriOrb(
    ChatState chatState,
    AppStrings strings, {
    bool compact = false,
  }) {
    final notifier = ref.read(chatProvider.notifier);
    return AiSiriVoiceOrb(
      isListening: chatState.isRecording,
      isProcessing: chatState.isSending,
      isSpeaking: chatState.isSpeaking,
      recordingSeconds: chatState.recordingSeconds,
      waveformLevels: chatState.waveformLevels,
      partialTranscript: chatState.livePartialTranscript,
      strings: strings,
      compact: compact,
      onTapOrb: () => _handleOrbTap(chatState),
      onStopAndSend: () => unawaited(notifier.stopAndSendRecording()),
      onCancelListening: () => unawaited(notifier.cancelRecording()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final chatState = ref.watch(chatProvider);
    final unreadCount =
        ref.watch(dashboardProvider.select((s) => s.unreadCount));
    final user = ref.watch(authProvider.select((s) => s.user));

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(
        backgroundColor: colors.background,
        toolbarHeight: 64,
        titleSpacing: AppSpacing.s16,
        title: const Row(
          children: [
            Voice2FixLogoMark(size: 36, radius: AppRadius.md),
            SizedBox(width: AppSpacing.s8),
            Voice2FixWordmark(fontSize: 20),
          ],
        ),
        actions: [
          HeaderLanguagePill(
            onLanguageChanged: (lang) {
              if (user != null) {
                unawaited(
                  ref
                      .read(authProvider.notifier)
                      .updateProfile(preferredLanguage: lang.code),
                );
              }
            },
          ),
          NotificationBellButton(
            unreadCount: unreadCount,
            tooltip: strings.notificationsTitle,
            onPressed: () => showNotificationsSheet(context),
          ),
          const SizedBox(width: AppSpacing.s4),
        ],
      ),
      body: Column(
        children: [
          _LiveVoiceControlStrip(
            speechLangCode: chatState.speechLangCode,
            autoSpeakReplies: chatState.autoSpeakReplies,
            isSpeaking: chatState.isSpeaking,
            strings: strings,
            onSelectSpeechLang: (code) =>
                ref.read(chatProvider.notifier).setSpeechLanguage(code),
            onToggleAutoSpeak: () =>
                ref.read(chatProvider.notifier).toggleAutoSpeak(),
            onStopSpeaking: () =>
                unawaited(ref.read(chatProvider.notifier).stopSpeaking()),
          ),
          if (chatState.errorBanner != null)
            Padding(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.s16,
                AppSpacing.s4,
                AppSpacing.s16,
                AppSpacing.s4,
              ),
              child: FeedbackBanner(
                message: chatState.errorBanner!,
                type: FeedbackBannerType.error,
              ),
            ),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(
                  maxWidth: AppSpacing.maxTabletContentWidth,
                ),
                child: ListView(
                  controller: _scrollController,
                  padding: const EdgeInsets.fromLTRB(
                    AppSpacing.s16,
                    AppSpacing.s8,
                    AppSpacing.s16,
                    AppSpacing.s16,
                  ),
                  children: [
                    // Civic Assistant Intro & Welcoming Prompt
                    _BotWelcomeCard(
                      greeting: strings.chatGreeting,
                      subtitle: strings.chatSubtitle,
                      emptyPrompt: chatState.messages.isEmpty
                          ? strings.voiceEmptyPrompt
                          : null,
                      readAloudTooltip: strings.readAloudTooltip,
                      onReadAloud: () => ref
                          .read(chatProvider.notifier)
                          .readAloud(strings.chatGreeting),
                    ),
                    const SizedBox(height: AppSpacing.s12),

                    if (chatState.messages.isEmpty) ...[
                      _buildSiriOrb(chatState, strings),
                      const SizedBox(height: AppSpacing.s12),
                    ],

                    // Conversation items
                    ...chatState.messages.map((msg) {
                      if (msg.kind == ChatMessageKind.draft) {
                        final draft = chatState.activeDraft;
                        if (draft == null || draft.isCancelled) {
                          return const SizedBox.shrink();
                        }
                        return Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            if (!chatState.isSending) ...[
                              AiAgentPlanningCard(
                                isGenerating: false,
                                speechLangCode: chatState.speechLangCode,
                                strings: strings,
                                analysis: chatState.latestAnalysis,
                                draft: draft,
                                errorMessage: chatState.errorBanner,
                                initiallyExpanded: false,
                              ),
                              const SizedBox(height: AppSpacing.s12),
                            ],
                            Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.s16,
                              ),
                              child: DraftCardWidget(
                            draft: draft,
                            strings: strings,
                            isConfirming: chatState.isConfirming,
                            onConfirm: () => _confirmDraftGate(draft),
                            onModify: () => _openModifyDraft(draft),
                            onCancel: () => _confirmCancelDraft(draft),
                            onAddPhoto: () => _showQuickAttachSheet(draft),
                            onRemovePhoto: (attId) => ref
                                .read(chatProvider.notifier)
                                .removeAttachment(draft.draftId, attId),
                            onTapMissingDetail: (detail) {
                              _composerController.text = '$detail: ';
                              _composerFocus.requestFocus();
                            },
                              ),
                            ),
                          ],
                        );
                      }

                      if (msg.kind == ChatMessageKind.ticket) {
                        return Padding(
                          padding: const EdgeInsets.only(bottom: AppSpacing.s16),
                          child: _TicketConfirmedBannerCard(
                            ticketId: msg.ticketId ?? '',
                            department: msg.department ?? '',
                            strings: strings,
                            onViewDetails: () {
                              if (msg.ticketId != null &&
                                  msg.ticketId!.isNotEmpty) {
                                context.push('/complaint/${msg.ticketId}');
                              }
                            },
                            onStartNew: () =>
                                ref.read(chatProvider.notifier).startNewSession(),
                          ),
                        );
                      }

                      if (msg.kind == ChatMessageKind.voice) {
                        return Padding(
                          padding: const EdgeInsets.only(bottom: AppSpacing.s12),
                          child: _VoiceMessageBubble(
                            message: msg,
                            isPlaying: chatState.playingMessageId == msg.id,
                            strings: strings,
                            onTogglePlay: () => ref
                                .read(chatProvider.notifier)
                                .togglePlayVoice(msg),
                            onRetry: msg.isFailed
                                ? () => ref
                                    .read(chatProvider.notifier)
                                    .retryFailedMessage(msg)
                                : null,
                          ),
                        );
                      }

                      if (msg.sender == ChatSender.system) {
                        return Padding(
                          padding: const EdgeInsets.only(bottom: AppSpacing.s12),
                          child: FeedbackBanner(
                            message: strings.draftCancelledMessage,
                            type: FeedbackBannerType.info,
                          ),
                        );
                      }

                      final isUser = msg.sender == ChatSender.user;
                      return Padding(
                        padding: const EdgeInsets.only(bottom: AppSpacing.s12),
                        child: _TextMessageBubble(
                          message: msg,
                          isUser: isUser,
                          strings: strings,
                          onReadAloud: isUser
                              ? null
                              : () => ref.read(chatProvider.notifier).readAloud(
                                    msg.speakText ?? msg.text,
                                    languageCode: msg.analysis?.detectedLanguage,
                                  ),
                          onRetry: msg.isFailed
                              ? () => ref
                                  .read(chatProvider.notifier)
                                  .retryFailedMessage(msg)
                              : null,
                        ),
                      );
                    }),

                    if (chatState.isSending)
                      Padding(
                        padding: const EdgeInsets.only(bottom: AppSpacing.s16),
                        child: AiAgentPlanningCard(
                          isGenerating: true,
                          speechLangCode: chatState.speechLangCode,
                          strings: strings,
                          analysis: chatState.latestAnalysis,
                          draft: chatState.activeDraft,
                          errorMessage: chatState.errorBanner,
                          initiallyExpanded: true,
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ),

          if (chatState.messages.isNotEmpty &&
              (chatState.isRecording || chatState.isSpeaking))
            Padding(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.s16,
                0,
                AppSpacing.s16,
                AppSpacing.s8,
              ),
              child: ConstrainedBox(
                constraints: const BoxConstraints(
                  maxWidth: AppSpacing.maxTabletContentWidth,
                ),
                child: _buildSiriOrb(chatState, strings, compact: true),
              ),
            ),

          // Bottom composer bar (Idle or Recording)
          _ComposerBar(
            controller: _composerController,
            focusNode: _composerFocus,
            hasText: _hasTypedText,
            isRecording: chatState.isRecording,
            isSending: chatState.isSending,
            recordingSeconds: chatState.recordingSeconds,
            waveformLevels: chatState.waveformLevels,
            strings: strings,
            onAttach: () => _showQuickAttachSheet(chatState.activeDraft),
            onSendText: _sendText,
            onStartRecording: () {
              HapticFeedback.mediumImpact();
              unawaited(ref.read(chatProvider.notifier).startRecording());
            },
            onCancelRecording: () {
              unawaited(ref.read(chatProvider.notifier).cancelRecording());
            },
            onStopAndSendRecording: () {
              unawaited(ref.read(chatProvider.notifier).stopAndSendRecording());
            },
          ),
        ],
      ),
    );
  }
}

class _BotWelcomeCard extends StatelessWidget {
  const _BotWelcomeCard({
    required this.greeting,
    required this.subtitle,
    this.emptyPrompt,
    required this.readAloudTooltip,
    required this.onReadAloud,
  });

  final String greeting;
  final String subtitle;
  final String? emptyPrompt;
  final String readAloudTooltip;
  final VoidCallback onReadAloud;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: colors.border),
        boxShadow: AppShadows.card(colors),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: colors.primaryLight,
              borderRadius: BorderRadius.circular(AppRadius.md),
            ),
            child: Icon(LucideIcons.bot, size: 22, color: colors.primary),
          ),
          const SizedBox(width: AppSpacing.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  subtitle,
                  style: context.appText.labelSmall?.copyWith(
                    color: colors.primary,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: AppSpacing.s4),
                Text(
                  greeting,
                  style: context.appText.bodyLarge,
                ),
                if (emptyPrompt != null) ...[
                  const SizedBox(height: AppSpacing.s8),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.s12,
                      vertical: AppSpacing.s8,
                    ),
                    decoration: BoxDecoration(
                      color: colors.primaryLight,
                      borderRadius: BorderRadius.circular(AppRadius.md),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          LucideIcons.mic,
                          size: 14,
                          color: colors.primary,
                        ),
                        const SizedBox(width: AppSpacing.s8),
                        Flexible(
                          child: Text(
                            emptyPrompt!,
                            style: context.appText.bodySmall?.copyWith(
                              color: colors.primary,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
          IconButton(
            tooltip: readAloudTooltip,
            constraints: const BoxConstraints(
              minWidth: AppSpacing.minTouchTarget,
              minHeight: AppSpacing.minTouchTarget,
            ),
            onPressed: onReadAloud,
            icon: Icon(
              LucideIcons.volume2,
              size: 18,
              color: colors.textSecondary,
            ),
          ),
        ],
      ),
    );
  }
}

class _TextMessageBubble extends StatelessWidget {
  const _TextMessageBubble({
    required this.message,
    required this.isUser,
    required this.strings,
    this.onReadAloud,
    this.onRetry,
  });

  final ChatMessage message;
  final bool isUser;
  final AppStrings strings;
  final VoidCallback? onReadAloud;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final maxWidth = MediaQuery.sizeOf(context).width * 0.80;

    return Align(
      alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Column(
        crossAxisAlignment:
            isUser ? CrossAxisAlignment.end : CrossAxisAlignment.start,
        children: [
          ConstrainedBox(
            constraints: BoxConstraints(maxWidth: maxWidth),
            child: Container(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.s16,
                vertical: AppSpacing.s12,
              ),
              decoration: BoxDecoration(
                color: isUser ? colors.sentBubble : colors.receivedBubble,
                borderRadius: BorderRadius.only(
                  topLeft: const Radius.circular(AppRadius.lg),
                  topRight: const Radius.circular(AppRadius.lg),
                  bottomLeft: Radius.circular(isUser ? AppRadius.lg : 4),
                  bottomRight: Radius.circular(isUser ? 4 : AppRadius.lg),
                ),
                border: isUser ? null : Border.all(color: colors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Flexible(
                        child: isUser || message.analysis != null
                            ? Text(
                                message.text,
                                style: context.appText.bodyLarge?.copyWith(
                                  color: isUser
                                      ? colors.onPrimary
                                      : colors.textPrimary,
                                ),
                              )
                            : TranslatedText(
                                message.text,
                                style: context.appText.bodyLarge?.copyWith(
                                  color: colors.textPrimary,
                                ),
                              ),
                      ),
                      if (!isUser && onReadAloud != null) ...[
                        const SizedBox(width: AppSpacing.s4),
                        InkWell(
                          onTap: onReadAloud,
                          child: Padding(
                            padding: const EdgeInsets.all(4),
                            child: Icon(
                              LucideIcons.volume2,
                              size: 16,
                              color: colors.primary,
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                  if (!isUser && message.analysis != null) ...[
                    const SizedBox(height: AppSpacing.s8),
                    _LiveAnalysisSummaryPill(
                      analysis: message.analysis!,
                      strings: strings,
                    ),
                  ],
                ],
              ),
            ),
          ),
          if (message.isFailed && onRetry != null)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.s4),
              child: InkWell(
                onTap: onRetry,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(LucideIcons.circleAlert, size: 14, color: colors.danger),
                    const SizedBox(width: AppSpacing.s4),
                    Text(
                      message.queuedOffline
                          ? '${strings.queuedOfflineNote} · ${strings.retryLabel}'
                          : strings.retryLabel,
                      style: context.appText.bodySmall?.copyWith(
                        color: colors.danger,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _VoiceMessageBubble extends StatelessWidget {
  const _VoiceMessageBubble({
    required this.message,
    required this.isPlaying,
    required this.strings,
    required this.onTogglePlay,
    this.onRetry,
  });

  final ChatMessage message;
  final bool isPlaying;
  final AppStrings strings;
  final VoidCallback onTogglePlay;
  final VoidCallback? onRetry;

  String _fmtDuration(int seconds) {
    final m = seconds ~/ 60;
    final s = (seconds % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final maxWidth = MediaQuery.sizeOf(context).width * 0.80;

    return Align(
      alignment: Alignment.centerRight,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: maxWidth),
        child: Container(
          padding: const EdgeInsets.all(AppSpacing.s12),
          decoration: BoxDecoration(
            color: colors.sentBubble,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(AppRadius.lg),
              topRight: Radius.circular(AppRadius.lg),
              bottomLeft: Radius.circular(AppRadius.lg),
              bottomRight: Radius.circular(4),
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  InkWell(
                    onTap: onTogglePlay,
                    child: Container(
                      width: 36,
                      height: 36,
                      decoration: BoxDecoration(
                        color: colors.onPrimary.withValues(alpha: 0.2),
                        shape: BoxShape.circle,
                      ),
                      child: Icon(
                        isPlaying ? LucideIcons.pause : LucideIcons.play,
                        size: 16,
                        color: colors.onPrimary,
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.s12),
                  Row(
                    children: message.waveformBars.map((level) {
                      return Container(
                        width: 3,
                        height: (level.clamp(0.15, 1.0) * 26).toDouble(),
                        margin: const EdgeInsets.only(right: 3),
                        decoration: BoxDecoration(
                          color: colors.onPrimary.withValues(alpha: 0.85),
                          borderRadius: BorderRadius.circular(2),
                        ),
                      );
                    }).toList(growable: false),
                  ),
                  const SizedBox(width: AppSpacing.s8),
                  Text(
                    _fmtDuration(message.voiceDurationSeconds),
                    style: context.appText.bodySmall?.copyWith(
                      color: colors.onPrimary,
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                  ),
                ],
              ),
              if (message.transcript != null &&
                  message.transcript!.trim().isNotEmpty) ...[
                const SizedBox(height: AppSpacing.s8),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.s8,
                    vertical: AppSpacing.s4,
                  ),
                  decoration: BoxDecoration(
                    color: colors.onPrimary.withValues(alpha: 0.14),
                    borderRadius: BorderRadius.circular(AppRadius.sm),
                  ),
                  child: Text(
                    message.transcript!,
                    style: context.appText.bodySmall?.copyWith(
                      color: colors.onPrimary,
                    ),
                  ),
                ),
              ],
              if (message.isFailed && onRetry != null)
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.s4),
                  child: TextButton(
                    onPressed: onRetry,
                    child: Text(
                      strings.retryLabel,
                      style: TextStyle(color: colors.onPrimary),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TicketConfirmedBannerCard extends StatelessWidget {
  const _TicketConfirmedBannerCard({
    required this.ticketId,
    required this.department,
    required this.strings,
    required this.onViewDetails,
    required this.onStartNew,
  });

  final String ticketId;
  final String department;
  final AppStrings strings;
  final VoidCallback onViewDetails;
  final VoidCallback onStartNew;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: colors.success.withValues(alpha: 0.5)),
        boxShadow: AppShadows.card(colors),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                width: 36,
                height: 36,
                decoration: BoxDecoration(
                  color: colors.successBg,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  LucideIcons.circleCheck,
                  size: 18,
                  color: colors.success,
                ),
              ),
              const SizedBox(width: AppSpacing.s12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      strings.ticketCreatedTitle,
                      style: context.appText.titleMedium,
                    ),
                    Text(
                      ticketId,
                      style: context.appText.titleLarge?.copyWith(
                        color: colors.primary,
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                  ],
                ),
              ),
              StatusChip(
                label: strings.statusReceived,
                variant: StatusChipVariant.pending,
              ),
            ],
          ),
          if (department.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            Text(
              '${strings.departmentLabel}: $department',
              style: context.appText.bodyMedium,
            ),
          ],
          const SizedBox(height: AppSpacing.s16),
          PrimaryButton(
            label: strings.viewComplaintDetails,
            leadingIcon: LucideIcons.eye,
            onPressed: onViewDetails,
          ),
          const SizedBox(height: AppSpacing.s8),
          SecondaryButton(
            label: strings.startNewComplaint,
            leadingIcon: LucideIcons.plus,
            onPressed: onStartNew,
          ),
        ],
      ),
    );
  }
}

class _ComposerBar extends StatelessWidget {
  const _ComposerBar({
    required this.controller,
    required this.focusNode,
    required this.hasText,
    required this.isRecording,
    required this.isSending,
    required this.recordingSeconds,
    required this.waveformLevels,
    required this.strings,
    required this.onAttach,
    required this.onSendText,
    required this.onStartRecording,
    required this.onCancelRecording,
    required this.onStopAndSendRecording,
  });

  final TextEditingController controller;
  final FocusNode focusNode;
  final bool hasText;
  final bool isRecording;
  final bool isSending;
  final int recordingSeconds;
  final List<double> waveformLevels;
  final AppStrings strings;
  final VoidCallback onAttach;
  final VoidCallback onSendText;
  final VoidCallback onStartRecording;
  final VoidCallback onCancelRecording;
  final VoidCallback onStopAndSendRecording;

  String _fmtTimer(int secs) {
    final m = secs ~/ 60;
    final s = (secs % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.s16,
        AppSpacing.s8,
        AppSpacing.s16,
        AppSpacing.s12,
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            maxWidth: AppSpacing.maxTabletContentWidth,
            minHeight: 56,
          ),
          child: Container(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.s8,
              vertical: AppSpacing.s4,
            ),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(28),
              border: Border.all(
                color: isRecording ? colors.danger : colors.border,
              ),
              boxShadow: AppShadows.card(colors),
            ),
            child: isRecording
                ? Row(
                    children: [
                      IconButton(
                        tooltip: strings.cancelRecordingTooltip,
                        constraints: const BoxConstraints(
                          minWidth: AppSpacing.minTouchTarget,
                          minHeight: AppSpacing.minTouchTarget,
                        ),
                        onPressed: onCancelRecording,
                        icon: Icon(LucideIcons.x, color: colors.danger),
                      ),
                      Expanded(
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            ...waveformLevels.map((lvl) {
                              return Container(
                                width: 3,
                                height: (lvl.clamp(0.15, 1.0) * 24).toDouble(),
                                margin: const EdgeInsets.only(right: 3),
                                decoration: BoxDecoration(
                                  color: colors.primaryStrong,
                                  borderRadius: BorderRadius.circular(2),
                                ),
                              );
                            }),
                            const SizedBox(width: AppSpacing.s8),
                            Text(
                              _fmtTimer(recordingSeconds),
                              style: context.appText.titleMedium?.copyWith(
                                color: colors.danger,
                                fontFeatures: const [
                                  FontFeature.tabularFigures(),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                      SizedBox(
                        width: 44,
                        height: 44,
                        child: FilledButton(
                          style: FilledButton.styleFrom(
                            backgroundColor: colors.primaryStrong,
                            padding: EdgeInsets.zero,
                            shape: const CircleBorder(),
                          ),
                          onPressed: onStopAndSendRecording,
                          child: Icon(
                            LucideIcons.send,
                            size: 18,
                            color: colors.onPrimary,
                          ),
                        ),
                      ),
                    ],
                  )
                : Row(
                    children: [
                      IconButton(
                        tooltip: strings.attachPhotoTooltip,
                        constraints: const BoxConstraints(
                          minWidth: AppSpacing.minTouchTarget,
                          minHeight: AppSpacing.minTouchTarget,
                        ),
                        onPressed: onAttach,
                        icon: Icon(
                          LucideIcons.paperclip,
                          size: 20,
                          color: colors.textSecondary,
                        ),
                      ),
                      Expanded(
                        child: TextField(
                          controller: controller,
                          focusNode: focusNode,
                          textInputAction: TextInputAction.send,
                          onSubmitted: (_) => onSendText(),
                          style: context.appText.bodyLarge,
                          decoration: InputDecoration(
                            hintText: strings.chatHint,
                            hintStyle: context.appText.bodyMedium?.copyWith(
                              color: colors.textDisabled,
                            ),
                            border: InputBorder.none,
                            isDense: true,
                          ),
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s4),
                      SizedBox(
                        width: 44,
                        height: 44,
                        child: Semantics(
                          button: true,
                          label: hasText
                              ? strings.sendMessageTooltip
                              : strings.startRecordingTooltip,
                          child: FilledButton(
                            style: FilledButton.styleFrom(
                              backgroundColor: colors.primaryStrong,
                              padding: EdgeInsets.zero,
                              shape: const CircleBorder(),
                            ),
                            onPressed: isSending
                                ? null
                                : (hasText ? onSendText : onStartRecording),
                            child: Icon(
                              hasText ? LucideIcons.send : LucideIcons.mic,
                              size: 18,
                              color: colors.onPrimary,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
          ),
        ),
      ),
    );
  }
}

class _LiveVoiceControlStrip extends StatelessWidget {
  const _LiveVoiceControlStrip({
    required this.speechLangCode,
    required this.autoSpeakReplies,
    required this.isSpeaking,
    required this.strings,
    required this.onSelectSpeechLang,
    required this.onToggleAutoSpeak,
    required this.onStopSpeaking,
  });

  final String speechLangCode;
  final bool autoSpeakReplies;
  final bool isSpeaking;
  final AppStrings strings;
  final ValueChanged<String> onSelectSpeechLang;
  final VoidCallback onToggleAutoSpeak;
  final VoidCallback onStopSpeaking;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final langs = <(String, String)>[
      ('auto', strings.speechLangAuto),
      ('en', strings.speechLangEn),
      ('hi', strings.speechLangHi),
      ('mr', strings.speechLangMr),
    ];

    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.s16,
        AppSpacing.s4,
        AppSpacing.s16,
        AppSpacing.s4,
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            maxWidth: AppSpacing.maxTabletContentWidth,
          ),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                Icon(
                  LucideIcons.mic,
                  size: 14,
                  color: colors.primary,
                ),
                const SizedBox(width: AppSpacing.s4),
                ...langs.map((item) {
                  final selected = speechLangCode == item.$1;
                  return Padding(
                    padding: const EdgeInsets.only(right: AppSpacing.s4),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.full),
                      onTap: () => onSelectSpeechLang(item.$1),
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 5,
                        ),
                        decoration: BoxDecoration(
                          color: selected
                              ? colors.primaryLight
                              : colors.surface,
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          border: Border.all(
                            color: selected ? colors.primary : colors.border,
                          ),
                        ),
                        child: Text(
                          item.$2,
                          style: context.appText.bodySmall?.copyWith(
                            color: selected
                                ? colors.primaryStrong
                                : colors.textSecondary,
                            fontWeight:
                                selected ? FontWeight.w700 : FontWeight.w500,
                          ),
                        ),
                      ),
                    ),
                  );
                }),
                const SizedBox(width: AppSpacing.s4),
                InkWell(
                  borderRadius: BorderRadius.circular(AppRadius.full),
                  onTap: isSpeaking ? onStopSpeaking : onToggleAutoSpeak,
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: isSpeaking
                          ? colors.secondarySoft
                          : (autoSpeakReplies
                              ? colors.primaryLight
                              : colors.surface),
                      borderRadius: BorderRadius.circular(AppRadius.full),
                      border: Border.all(
                        color: isSpeaking
                            ? colors.secondary
                            : (autoSpeakReplies
                                ? colors.primary
                                : colors.border),
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          isSpeaking
                              ? LucideIcons.square
                              : (autoSpeakReplies
                                  ? LucideIcons.volume2
                                  : LucideIcons.volumeX),
                          size: 13,
                          color: isSpeaking
                              ? colors.secondary
                              : (autoSpeakReplies
                                  ? colors.primaryStrong
                                  : colors.textSecondary),
                        ),
                        const SizedBox(width: 4),
                        Text(
                          isSpeaking
                              ? strings.stopSpeakingLabel
                              : (autoSpeakReplies
                                  ? strings.speakAloudOn
                                  : strings.speakAloudMuted),
                          style: context.appText.bodySmall?.copyWith(
                            color: isSpeaking
                                ? colors.secondary
                                : (autoSpeakReplies
                                    ? colors.primaryStrong
                                    : colors.textSecondary),
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _LiveAnalysisSummaryPill extends StatelessWidget {
  const _LiveAnalysisSummaryPill({
    required this.analysis,
    required this.strings,
  });

  final LiveVoiceAnalysis analysis;
  final AppStrings strings;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final confPct = (analysis.confidence * 100).round();
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s8),
      decoration: BoxDecoration(
        color: colors.primaryLight.withValues(alpha: 0.6),
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: colors.primary.withValues(alpha: 0.25)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Icon(LucideIcons.sparkles, size: 13, color: colors.primaryStrong),
              const SizedBox(width: AppSpacing.s4),
              Expanded(
                child: Text(
                  strings.liveAnalysisTitle,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.bodySmall?.copyWith(
                    color: colors.primaryStrong,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              Text(
                '${strings.languageDisplayName(analysis.detectedLanguage)} · $confPct%',
                style: context.appText.bodySmall?.copyWith(
                  color: colors.primaryStrong,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          if (analysis.department.isNotEmpty) ...[
            const SizedBox(height: 2),
            Text(
              '${strings.departmentLabel}: ${analysis.department}',
              style: context.appText.bodySmall?.copyWith(
                color: colors.textSecondary,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
