import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/config/api_config.dart';
import '../../core/network/api_client.dart';
import '../../core/network/submission_sync_service.dart';
import '../../core/storage/offline_grievance_store.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/notifications_sheet.dart';
import '../auth/auth_provider.dart';
import '../dashboard/dashboard_models.dart';
import '../dashboard/dashboard_provider.dart';
import '../shell/main_shell_screen.dart';
import 'ai_agent_planning_card.dart';
import 'chat_models.dart';
import 'chat_provider.dart';
import 'draft_card_widget.dart';
import 'modify_draft_screen.dart';
import 'offline_status_chip.dart';
import 'voice_3d_assistant_sheet.dart';
import 'voice_hardware_service.dart';
import 'draft_location.dart';
import 'classification_screen.dart';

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
  Offset? _floatingAgentOffset;
  Offset? _dragStartOffset;
  bool _isDraggingAgent = false;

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

  void _startNewChat() {
    _composerController.clear();
    ref.read(chatProvider.notifier).startNewSession();
    _scrollToBottom();
  }

  Future<void> _showRecentChats() async {
    unawaited(ref.read(chatProvider.notifier).loadRecentSessions());
    final strings = ref.read(stringsProvider);
    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: context.appColors.surface,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (sheetContext) => SafeArea(
        child: Consumer(
          builder: (context, historyRef, _) {
            final history = historyRef.watch(chatProvider);
            return Padding(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.s16,
                AppSpacing.s12,
                AppSpacing.s16,
                AppSpacing.s16,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(children: [
                    Expanded(
                        child: Text(strings.recentChatsTitle,
                            style: context.appText.titleLarge)),
                    IconButton(
                      tooltip: strings.newChatLabel,
                      onPressed: () {
                        Navigator.of(sheetContext).pop();
                        _startNewChat();
                      },
                      icon: const Icon(LucideIcons.plus),
                    ),
                  ]),
                  if (history.isLoadingRecentSessions)
                    const Padding(
                      padding: EdgeInsets.all(AppSpacing.s24),
                      child: CircularProgressIndicator(),
                    )
                  else if (history.recentSessions.isEmpty)
                    Padding(
                      padding: const EdgeInsets.all(AppSpacing.s24),
                      child: Text(strings.noRecentChats,
                          style: context.appText.bodyMedium),
                    )
                  else
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 420),
                      child: ListView.separated(
                        shrinkWrap: true,
                        itemCount: history.recentSessions.length,
                        separatorBuilder: (_, __) => const Divider(height: 1),
                        itemBuilder: (context, index) {
                          final item = history.recentSessions[index];
                          return ListTile(
                            leading: const Icon(LucideIcons.messageCircle),
                            title: Text(item.title,
                                maxLines: 2, overflow: TextOverflow.ellipsis),
                            subtitle: Text(strings
                                .recentChatMessageCount(item.messageCount)),
                            onTap: () async {
                              Navigator.of(sheetContext).pop();
                              final opened = await ref
                                  .read(chatProvider.notifier)
                                  .openRecentSession(item.sessionId);
                              if (opened) _scrollToBottom();
                            },
                          );
                        },
                      ),
                    ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }

  Future<void> _showVoiceSettings() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (sheetContext) => ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(sheetContext).height * 0.9,
        ),
        child: Consumer(
          builder: (context, settingsRef, _) {
            final strings = settingsRef.watch(stringsProvider);
            final appLanguage = settingsRef.watch(localeProvider);
            final settings = settingsRef.watch(chatProvider);
            final notifier = settingsRef.read(chatProvider.notifier);

            final speakingLanguages = <(String, String)>[
              ('auto', strings.speechLangAuto),
              ('en', strings.languageDisplayName('en')),
              ('hi', strings.languageDisplayName('hi')),
              ('mr', strings.languageDisplayName('mr')),
            ];
            final responseLanguages = <(String, String)>[
              ('same', strings.sameAsSpeakingLabel),
              ('en', strings.languageDisplayName('en')),
              ('hi', strings.languageDisplayName('hi')),
              ('mr', strings.languageDisplayName('mr')),
            ];
            final pauseOptions = <(PauseSensitivity, String)>[
              (PauseSensitivity.fast, strings.pauseFastLabel),
              (PauseSensitivity.adaptive, strings.pauseAdaptiveLabel),
              (PauseSensitivity.relaxed, strings.pauseRelaxedLabel),
            ];

            final recognitionSummary = settings.speechLangCode == 'auto'
                ? strings.speechLangAuto
                : strings.languageDisplayName(settings.speechLangCode);
            final responseSummary = settings.responseLangMode == 'same'
                ? strings.sameAsSpeakingLabel
                : strings.languageDisplayName(settings.responseLangMode);
            final pauseSummary = switch (settings.pauseSensitivity) {
              PauseSensitivity.fast => strings.pauseFastLabel,
              PauseSensitivity.adaptive => strings.pauseAdaptiveLabel,
              PauseSensitivity.relaxed => strings.pauseRelaxedLabel,
            };

            return HealthOsBottomSheetFrame(
              accent: AppScreenAccent.lavender,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                strings.aiSettingsTitle,
                                style: context.appText.titleLarge?.copyWith(
                                  color: HealthOsTokens.plum900,
                                ),
                              ),
                              const SizedBox(height: AppSpacing.s4),
                              Text(
                                strings.aiSettingsSubtitle,
                                style: context.appText.bodyMedium?.copyWith(
                                  color: HealthOsTokens.ink600,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: AppSpacing.s8),
                        HealthOsCircleIconButton(
                          icon: LucideIcons.x,
                          tooltip: strings.closeLabel,
                          onPressed: () => Navigator.of(context).pop(),
                        ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.s16),
                    Text(
                      strings.speakingLanguageTitle,
                      style: context.appText.titleSmall,
                    ),
                    const SizedBox(height: AppSpacing.s8),
                    Wrap(
                      spacing: AppSpacing.s8,
                      runSpacing: AppSpacing.s8,
                      children: speakingLanguages.map((lang) {
                        final active = settings.speechLangCode == lang.$1;
                        return HealthOsChip(
                          label: lang.$2,
                          variant: active
                              ? HealthOsChipVariant.dark
                              : HealthOsChipVariant.outline,
                          onTap: () => notifier.setSpeechLanguage(lang.$1),
                        );
                      }).toList(growable: false),
                    ),
                    const SizedBox(height: AppSpacing.s4),
                    Text(
                      strings.speakingLanguageHelp,
                      style: context.appText.bodySmall?.copyWith(
                        color: HealthOsTokens.ink500,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.s16),
                    Text(
                      strings.responseLanguageTitle,
                      style: context.appText.titleSmall,
                    ),
                    const SizedBox(height: AppSpacing.s8),
                    Wrap(
                      spacing: AppSpacing.s8,
                      runSpacing: AppSpacing.s8,
                      children: responseLanguages.map((lang) {
                        final active = settings.responseLangMode == lang.$1;
                        return HealthOsChip(
                          label: lang.$2,
                          variant: active
                              ? HealthOsChipVariant.dark
                              : HealthOsChipVariant.outline,
                          onTap: () =>
                              notifier.setResponseLanguageMode(lang.$1),
                        );
                      }).toList(growable: false),
                    ),
                    const SizedBox(height: AppSpacing.s4),
                    Text(
                      strings.responseLanguageHelp,
                      style: context.appText.bodySmall?.copyWith(
                        color: HealthOsTokens.ink500,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.s16),
                    HealthOsCard(
                      radius: AppRadius.md,
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.s16,
                        vertical: AppSpacing.s4,
                      ),
                      child: Column(
                        children: [
                          SwitchListTile.adaptive(
                            contentPadding: EdgeInsets.zero,
                            activeTrackColor: HealthOsTokens.lav400,
                            title: Text(
                              strings.voiceRepliesTitle,
                              style: context.appText.titleMedium,
                            ),
                            subtitle: Text(
                              strings.autoSpeakRepliesDescription,
                              style: context.appText.bodySmall?.copyWith(
                                color: HealthOsTokens.ink600,
                              ),
                            ),
                            value: settings.autoSpeakReplies,
                            onChanged: (_) => notifier.toggleAutoSpeak(),
                          ),
                          const Divider(
                            height: 1,
                            color: HealthOsTokens.borderHairline,
                          ),
                          SwitchListTile.adaptive(
                            contentPadding: EdgeInsets.zero,
                            activeTrackColor: HealthOsTokens.lav400,
                            title: Text(
                              strings.continuousConversationLabel,
                              style: context.appText.titleMedium,
                            ),
                            subtitle: Text(
                              strings.continuousConversationHelp,
                              style: context.appText.bodySmall?.copyWith(
                                color: HealthOsTokens.ink600,
                              ),
                            ),
                            value: settings.liveTalkEnabled,
                            onChanged: (_) => notifier.toggleLiveTalk(),
                          ),
                          const Divider(
                            height: 1,
                            color: HealthOsTokens.borderHairline,
                          ),
                          SwitchListTile.adaptive(
                            contentPadding: EdgeInsets.zero,
                            activeTrackColor: HealthOsTokens.lav400,
                            title: Text(
                              strings.allowInterruptionsLabel,
                              style: context.appText.titleMedium,
                            ),
                            subtitle: Text(
                              strings.allowInterruptionsHelp,
                              style: context.appText.bodySmall?.copyWith(
                                color: HealthOsTokens.ink600,
                              ),
                            ),
                            value: settings.allowInterruptions,
                            onChanged: (_) =>
                                notifier.toggleAllowInterruptions(),
                          ),
                        ],
                      ),
                    ),
                    if (settings.isSpeaking) ...[
                      const SizedBox(height: AppSpacing.s12),
                      SecondaryButton(
                        label: strings.stopSpeakingLabel,
                        leadingIcon: LucideIcons.square,
                        onPressed: () => unawaited(notifier.stopSpeaking()),
                      ),
                    ],
                    const SizedBox(height: AppSpacing.s16),
                    Text(
                      strings.pauseSensitivityTitle,
                      style: context.appText.titleSmall,
                    ),
                    const SizedBox(height: AppSpacing.s8),
                    Wrap(
                      spacing: AppSpacing.s8,
                      runSpacing: AppSpacing.s8,
                      children: pauseOptions.map((option) {
                        final active = settings.pauseSensitivity == option.$1;
                        return HealthOsChip(
                          label: option.$2,
                          variant: active
                              ? HealthOsChipVariant.dark
                              : HealthOsChipVariant.outline,
                          onTap: () => notifier.setPauseSensitivity(option.$1),
                        );
                      }).toList(growable: false),
                    ),
                    const SizedBox(height: AppSpacing.s4),
                    Text(
                      strings.pauseRecommendedNote,
                      style: context.appText.bodySmall?.copyWith(
                        color: HealthOsTokens.ink500,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.s16),
                    Text(
                      strings.applicationLanguageTitle,
                      style: context.appText.titleSmall,
                    ),
                    const SizedBox(height: AppSpacing.s4),
                    Text(
                      strings.applicationLanguageHelp,
                      style: context.appText.bodySmall?.copyWith(
                        color: HealthOsTokens.ink500,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.s8),
                    LanguageSegmentedSwitch(
                      selected: appLanguage,
                      onSelected: (next) {
                        unawaited(settingsRef
                            .read(localeProvider.notifier)
                            .setLanguage(next));
                        if (settingsRef.read(authProvider).isAuthenticated) {
                          unawaited(settingsRef
                              .read(authProvider.notifier)
                              .updateProfile(preferredLanguage: next.code));
                        }
                      },
                    ),
                    const SizedBox(height: AppSpacing.s16),
                    Container(
                      padding: const EdgeInsets.all(AppSpacing.s12),
                      decoration: BoxDecoration(
                        color: HealthOsTokens.bgSurfaceMuted,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(
                          color: HealthOsTokens.borderHairline,
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            strings.currentConfigTitle,
                            style: context.appText.labelMedium?.copyWith(
                              color: HealthOsTokens.ink600,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          const SizedBox(height: AppSpacing.s4),
                          Text(
                            '${strings.configRecognitionLabel}: $recognitionSummary · '
                            '${strings.configAiResponseLabel}: $responseSummary · '
                            '${strings.configInterfaceLabel}: ${appLanguage.nativeName} · '
                            '${strings.configPauseDetectionLabel}: $pauseSummary',
                            style: context.appText.bodySmall?.copyWith(
                              color: HealthOsTokens.ink600,
                              height: 1.45,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            );
          },
        ),
      ),
    );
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

  Future<void> _openManualReportForm() async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => const ModifyDraftScreen(
          draftId: null,
          initialMode: ModifyDraftMode.manual,
        ),
      ),
    );
    _scrollToBottom();
  }

  Future<void> _open3dVoiceModal({bool autoListen = true}) async {
    HapticFeedback.mediumImpact();
    await ref
        .read(chatProvider.notifier)
        .toggle3dAgentDock(autoListen: autoListen);
    _scrollToBottom();
  }

  Offset _clampAgentOffset(Offset raw, BoxConstraints constraints) {
    final maxX = math.max(
      8.0,
      constraints.maxWidth - Voice3dFloatingAgent.cardWidth - 8.0,
    );
    final maxY = math.max(
      8.0,
      constraints.maxHeight - Voice3dFloatingAgent.cardHeight - 78.0,
    );
    return Offset(
      raw.dx.clamp(8.0, maxX),
      raw.dy.clamp(8.0, maxY),
    );
  }

  Future<void> _confirmDraftGate(GrievanceDraft draft) async {
    final colors = context.appColors;
    final strings = ref.read(stringsProvider);

    final approved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) {
        final sheetColors = ctx.appColors;
        return SafeArea(
          child: SingleChildScrollView(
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
                Text(strings.confirmDraftSheetTitle,
                    style: ctx.appText.titleLarge),
                const SizedBox(height: AppSpacing.s8),
                Text(strings.confirmDraftSheetBody,
                    style: ctx.appText.bodyMedium),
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
                      DraftRoutingDetails(draft: draft, strings: strings),
                      if (draft.location.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.s8),
                        Text(strings.locationField, style: ctx.appText.bodySmall),
                        Text(draft.location, style: ctx.appText.bodyLarge),
                      ],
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

  bool _choosingLocation = false;

  Future<void> _fillDraftLocation(GrievanceDraft draft, {bool gps = true}) async {
    if (_choosingLocation) return;
    final chatState = ref.read(chatProvider);
    if (chatState.isModifying || chatState.isConfirming) return;
    _choosingLocation = true;
    try {
      final selected = await chooseDraftLocation(context, ref.read(stringsProvider),
          ref.read(voiceHardwareServiceProvider), gps: gps,
          taluka: draft.broadLocationTaluka,
          locality: draft.broadLocationLocality.isEmpty ? draft.location : draft.broadLocationLocality);
      if (mounted && selected != null) {
        await ref.read(chatProvider.notifier).saveDraftLocation(draft, selected);
      }
    } finally {
      _choosingLocation = false;
    }
  }

  Future<void> _showQuickAttachSheet(GrievanceDraft? draft) async {
    if (draft == null) {
      await _openManualReportForm();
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
                    await _pickEvidenceForDraft(draft, ImageSource.camera);
                  },
                ),
                ListTile(
                  leading: Icon(LucideIcons.image, color: colors.primary),
                  title: Text(strings.gallerySource),
                  onTap: () async {
                    Navigator.of(ctx).pop();
                    await _pickEvidenceForDraft(draft, ImageSource.gallery);
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Future<void> _pickEvidenceForDraft(
    GrievanceDraft draft,
    ImageSource source,
  ) async {
    if (draft.attachments.length >= 3) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('Maximum 3 photos per draft.'),
      ));
      return;
    }
    final hardware = ref.read(voiceHardwareServiceProvider);
    try {
      final picked = await hardware.pickAndCompressImage(source: source);
      if (picked != null && mounted) {
        final ok = await ref
            .read(chatProvider.notifier)
            .attachEvidenceImage(draft.draftId, picked);
        if (!ok && mounted) {
          final err = ref.read(chatProvider).errorBanner ??
              'Unable to upload evidence photo.';
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(err)));
        }
      }
    } on EvidencePermissionException {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: const Text(
            'Allow camera or photo access in app settings to attach evidence.'),
        action: SnackBarAction(
          label: 'Settings',
          onPressed: () => unawaited(hardware.openAppSettings()),
        ),
      ));
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('Unable to read the selected image. Please try another.'),
      ));
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.listen<int>(chatProvider.select((s) => s.locationRequest), (previous, next) {
      final draft = ref.read(chatProvider).activeDraft;
      if (next > 0 && draft != null) unawaited(_fillDraftLocation(draft));
    });
    ref.listen<int>(
      chatProvider.select((s) => s.messages.length),
      (prev, next) {
        if (prev != null && next > prev) {
          _scrollToBottom();
        }
      },
    );
    ref.listen<bool>(
      chatProvider.select((s) => s.isSending),
      (prev, next) {
        if (next && prev != true) {
          _scrollToBottom();
        }
      },
    );

    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final chatState = ref.watch(chatProvider);
    final reliability = ref.watch(offlineReliabilityProvider);
    final activeReliabilityStatus = chatState.reliabilityStatus ??
        (reliability.isOffline
            ? GrievanceReliabilityStatus.offline
            : (reliability.pendingSubmissions.isNotEmpty
                ? GrievanceReliabilityStatus.pendingSync
                : null));
    final activeReliabilityMessage =
        chatState.reliabilityMessage ?? reliability.statusMessage;
    final pending = chatState.messages.where((m) => m.isPending).lastOrNull;
    final currentDraft = chatState.activeDraft;
    final creatingDraft = chatState.isSending &&
        chatState.isGrievancePipelineActive &&
        pending != null &&
        (currentDraft == null ||
            currentDraft.isCancelled ||
            currentDraft.isConfirmed ||
            currentDraft.status.toUpperCase() == 'SUBMITTED');
    final unreadCount =
        ref.watch(dashboardProvider.select((s) => s.unreadCount));
    final inShell = MainShellHostScope.maybeOf(context) != null;
    final safeBottom = MediaQuery.paddingOf(context).bottom;
    final keyboardInset = MediaQuery.viewInsetsOf(context).bottom;
    final baseDockBottom = inShell
        ? AppSpacing.dockHeight +
            AppSpacing.dockBottomMargin +
            AppSpacing.s12 +
            safeBottom
        : AppSpacing.s12 + safeBottom;
    final bottomComposerSpace =
        math.max(baseDockBottom, keyboardInset + AppSpacing.s12);

    return HealthOsScreenBackground(
      accent: AppScreenAccent.green,
      child: Scaffold(
        backgroundColor: Colors.transparent,
        resizeToAvoidBottomInset: false,
        body: SafeArea(
          bottom: false,
          child: LayoutBuilder(
            builder: (context, constraints) {
              final defaultOffset = Offset(
                math.max(
                  12.0,
                  constraints.maxWidth - Voice3dFloatingAgent.cardWidth - 16.0,
                ),
                math.max(
                  12.0,
                  constraints.maxHeight -
                      Voice3dFloatingAgent.cardHeight -
                      bottomComposerSpace -
                      116.0,
                ),
              );
              final resolvedOffset = _floatingAgentOffset == null
                  ? defaultOffset
                  : _clampAgentOffset(_floatingAgentOffset!, constraints);

              return Stack(
                children: [
                  Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(
                        maxWidth: AppSpacing.maxMobileWidth,
                      ),
                      child: Column(
                        children: [
                          // HealthOS Panel 2 Chat Header (32px dark circle avatar + 36px muted circular buttons)
                          Padding(
                            padding: const EdgeInsets.fromLTRB(
                              AppSpacing.s20,
                              AppSpacing.s8,
                              AppSpacing.s20,
                              AppSpacing.s8,
                            ),
                            child: Row(
                              children: [
                                const Voice2FixLogoMark(size: 30, radius: 15),
                                const SizedBox(width: AppSpacing.s8),
                                Expanded(
                                  child: Row(
                                    children: [
                                      Flexible(
                                        child: Text(
                                          strings.appName,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: context.appText.titleMedium,
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 8,
                                          vertical: 2,
                                        ),
                                        decoration: BoxDecoration(
                                          color: HealthOsTokens.green100,
                                          borderRadius: BorderRadius.circular(
                                              AppRadius.full),
                                        ),
                                        child: Text(
                                          'AI',
                                          style: context.appText.labelSmall
                                              ?.copyWith(
                                            color: HealthOsTokens.green700,
                                            fontWeight: FontWeight.w600,
                                            fontSize: 11,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                HealthOsCircleIconButton(
                                  icon: LucideIcons.history,
                                  size: 32,
                                  iconSize: 16,
                                  tooltip: strings.recentChatsTitle,
                                  onPressed: () =>
                                      unawaited(_showRecentChats()),
                                ),
                                const SizedBox(width: 6),
                                HealthOsCircleIconButton(
                                  icon: LucideIcons.plus,
                                  size: 32,
                                  iconSize: 16,
                                  tooltip: strings.newChatLabel,
                                  onPressed: _startNewChat,
                                ),
                                const SizedBox(width: 6),
                                HealthOsCircleIconButton(
                                  icon: LucideIcons.slidersHorizontal,
                                  size: 32,
                                  iconSize: 16,
                                  tooltip: strings.aiSettingsTitle,
                                  onPressed: () =>
                                      unawaited(_showVoiceSettings()),
                                ),
                                const SizedBox(width: 6),
                                NotificationBellButton(
                                  unreadCount: unreadCount,
                                  tooltip: strings.notificationsTitle,
                                  onPressed: () =>
                                      showNotificationsSheet(context),
                                ),
                              ],
                            ),
                          ),
                          if (activeReliabilityStatus != null ||
                              (activeReliabilityMessage != null &&
                                  activeReliabilityMessage.trim().isNotEmpty))
                            Padding(
                              padding: const EdgeInsets.fromLTRB(
                                AppSpacing.s20,
                                0,
                                AppSpacing.s20,
                                AppSpacing.s4,
                              ),
                              child: Row(
                                children: [
                                  if (activeReliabilityStatus != null)
                                    OfflineStatusChip(
                                      status: activeReliabilityStatus,
                                    ),
                                  if (activeReliabilityMessage != null &&
                                      activeReliabilityMessage
                                          .trim()
                                          .isNotEmpty) ...[
                                    const SizedBox(width: AppSpacing.s8),
                                    Expanded(
                                      child: Text(
                                        activeReliabilityMessage,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                        style: context.appText.bodySmall
                                            ?.copyWith(fontSize: 11),
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          if (chatState.errorBanner != null)
                            Padding(
                              padding: const EdgeInsets.fromLTRB(
                                AppSpacing.s20,
                                AppSpacing.s4,
                                AppSpacing.s20,
                                AppSpacing.s4,
                              ),
                              child: FeedbackBanner(
                                message: chatState.errorBanner!,
                                type: FeedbackBannerType.error,
                              ),
                            ),
                          Expanded(
                            child: RepaintBoundary(
                              child: SingleChildScrollView(
                                controller: _scrollController,
                              padding: EdgeInsets.fromLTRB(
                                AppSpacing.s20,
                                AppSpacing.s8,
                                AppSpacing.s20,
                                chatState.is3dAgentVisible
                                    ? 132.0
                                    : AppSpacing.s16,
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  _BotWelcomeCard(
                                    greeting: strings.chatGreeting,
                                    subtitle: strings.chatSubtitle,
                                  ),
                                  const SizedBox(height: AppSpacing.s12),

                                  if (chatState.messages.isEmpty) ...[
                                    Wrap(
                                      spacing: AppSpacing.s8,
                                      runSpacing: AppSpacing.s8,
                                      children: [
                                        HealthOsChip(
                                          label: strings.starterReportIssue,
                                          variant:
                                              HealthOsChipVariant.quickReply,
                                          onTap: () {
                                            _composerController.text =
                                                strings.starterReportIssue;
                                            unawaited(_sendText());
                                          },
                                        ),
                                        HealthOsChip(
                                          label: strings.starterAskStatus,
                                          variant:
                                              HealthOsChipVariant.quickReply,
                                          onTap: () {
                                            _composerController.text =
                                                strings.starterAskStatus;
                                            unawaited(_sendText());
                                          },
                                        ),
                                        HealthOsChip(
                                          label: strings.starterOpenVoice3d,
                                          variant:
                                              HealthOsChipVariant.quickReply,
                                          leadingIcon: LucideIcons.mic,
                                          onTap: () => _open3dVoiceModal(
                                              autoListen: true),
                                        ),
                                      ],
                                    ),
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
                                        crossAxisAlignment:
                                            CrossAxisAlignment.stretch,
                                        children: [
                                          if (!draft.isConfirmed && draft.version == 1 &&
                                              draft.status.toUpperCase() !=
                                                  'SUBMITTED' &&
                                              msg.analysis?.isQuery == false &&
                                              msg.agentSteps.any((step) =>
                                                  step.id == 'intake_draft' ||
                                                  step.id == 'intake')) ...[
                                            AiAgentPlanningCard(
                                              isGenerating: false,
                                              speechLangCode:
                                                  chatState.speechLangCode,
                                              strings: strings,
                                              analysis: msg.analysis,
                                              draft: draft,
                                              initiallyExpanded: true,
                                            ),
                                            const SizedBox(
                                                height: AppSpacing.s12),
                                          ],
                                          Padding(
                                            padding: const EdgeInsets.only(
                                              bottom: AppSpacing.s16,
                                            ),
                                            child: DraftCardWidget(
                                              draft: draft,
                                              strings: strings,
                                              isConfirming:
                                                  chatState.isConfirming,
                                              onConfirm: () =>
                                                  _confirmDraftGate(draft),
                                              onModify: () =>
                                                  _openModifyDraft(draft),
                                              onCancel: () =>
                                                  _confirmCancelDraft(draft),
                                              onAddPhoto: () =>
                                                  _showQuickAttachSheet(draft),
                                              onContinueWithoutPhoto: () => ref
                                                  .read(chatProvider.notifier)
                                                  .skipOptionalPhoto(
                                                      draft.draftId),
                                              onEnterLocation: () => _fillDraftLocation(draft, gps: false),
                                              onUseCurrentLocation: () =>
                                                  _fillDraftLocation(draft),
                                              onRemovePhoto: (attId) async {
                                                final ok = await ref
                                                    .read(chatProvider.notifier)
                                                    .removeAttachment(
                                                        draft.draftId, attId);
                                                if (!ok && context.mounted) {
                                                  final err = ref
                                                          .read(chatProvider)
                                                          .errorBanner ??
                                                      'Unable to remove photo.';
                                                  ScaffoldMessenger.of(context)
                                                      .showSnackBar(SnackBar(
                                                          content: Text(err)));
                                                }
                                              },
                                              onTapMissingDetail: (detail) {
                                                _composerController.text =
                                                    '$detail: ';
                                                _composerFocus.requestFocus();
                                              },
                                            ),
                                          ),
                                        ],
                                      );
                                    }

                                    if (msg.kind == ChatMessageKind.ticket) {
                                      final ticketId =
                                          (msg.ticketId ?? '').trim();
                                      return Padding(
                                        padding: const EdgeInsets.only(
                                            bottom: AppSpacing.s16),
                                        child: _TicketConfirmedBannerCard(
                                          ticketId: ticketId,
                                          department: msg.department ?? '',
                                          liveTicket: msg.liveTicket,
                                          strings: strings,
                                          onTrackStatus: () async {
                                            if (ticketId.isEmpty) return;
                                            final fresh = await ref
                                                .read(chatProvider.notifier)
                                                .refreshTicketForChat(ticketId);
                                            if (!mounted || !context.mounted) {
                                              return;
                                            }
                                            _showTicketStatusSheet(
                                              context,
                                              fresh ?? msg.liveTicket,
                                              ticketId,
                                              strings,
                                            );
                                          },
                                          onViewDetails: () {
                                            if (ticketId.isNotEmpty) {
                                              context
                                                  .push('/complaint/$ticketId');
                                            }
                                          },
                                          onStartNew: () => ref
                                              .read(chatProvider.notifier)
                                              .startNewSession(),
                                        ),
                                      );
                                    }

                                    if (msg.sender == ChatSender.system) {
                                      return Padding(
                                        padding: const EdgeInsets.only(
                                            bottom: AppSpacing.s12),
                                        child: FeedbackBanner(
                                          message:
                                              strings.draftCancelledMessage,
                                          type: FeedbackBannerType.info,
                                        ),
                                      );
                                    }

                                    final isUser =
                                        msg.sender == ChatSender.user;
                                    return Padding(
                                      padding: const EdgeInsets.only(
                                          bottom: AppSpacing.s12),
                                      child: _TextMessageBubble(
                                        message: msg,
                                        isUser: isUser,
                                        strings: strings,
                                        onReadAloud: isUser
                                            ? null
                                            : () => ref
                                                .read(chatProvider.notifier)
                                                .readAloud(
                                                  msg.speakText ?? msg.text,
                                                  languageCode: msg.analysis
                                                      ?.detectedLanguage,
                                                ),
                                        onRetry: msg.isFailed
                                            ? () => ref
                                                .read(chatProvider.notifier)
                                                .retryFailedMessage(msg)
                                            : null,
                                      ),
                                    );
                                  }),

                                  if (creatingDraft)
                                    Padding(
                                      padding: const EdgeInsets.only(
                                          bottom: AppSpacing.s16),
                                      child: AiAgentPlanningCard(
                                        key: ValueKey(pending.id),
                                        isGenerating: true,
                                        loadProgress: () async {
                                          final response = await ref
                                              .read(apiClientProvider)
                                              .get<Map<String, dynamic>>(
                                            '/api/chat/progress',
                                            queryParameters: {
                                              'progress_id': pending.id
                                            },
                                          );
                                          return response.data ??
                                              const <String, dynamic>{};
                                        },
                                        speechLangCode:
                                            chatState.speechLangCode,
                                        strings: strings,
                                        initiallyExpanded: true,
                                        intentElapsedMs:
                                            chatState.intentElapsedMs,
                                        intentReason: chatState.intentReason,
                                        intentLanguage:
                                            chatState.intentLanguage,
                                        intentModel: chatState.intentModel,
                                        queryPreview:
                                            chatState.pendingQueryText,
                                      ),
                                    )
                                  else if (chatState.isSending)
                                    Padding(
                                      padding: const EdgeInsets.only(
                                          bottom: AppSpacing.s16),
                                      child: Align(
                                        alignment: Alignment.centerLeft,
                                        child: Container(
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: AppSpacing.s16,
                                            vertical: 11,
                                          ),
                                          decoration: const BoxDecoration(
                                            color: HealthOsTokens.bgSurface,
                                            borderRadius: BorderRadius.only(
                                              topLeft:
                                                  Radius.circular(AppRadius.md),
                                              topRight:
                                                  Radius.circular(AppRadius.md),
                                              bottomRight:
                                                  Radius.circular(AppRadius.md),
                                              bottomLeft: Radius.circular(6),
                                            ),
                                            boxShadow: AppShadows.shadow1,
                                          ),
                                          child: Row(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              SizedBox(
                                                width: 14,
                                                height: 14,
                                                child:
                                                    CircularProgressIndicator(
                                                  strokeWidth: 2,
                                                  color: colors.primary,
                                                ),
                                              ),
                                              const SizedBox(width: 10),
                                              Text(
                                                chatState.isCheckingIntent
                                                    ? 'Checking request...'
                                                    : 'Thinking...',
                                                style: context
                                                    .appText.bodyMedium
                                                    ?.copyWith(
                                                  color: colors.textSecondary,
                                                ),
                                              ),
                                            ],
                                          ),
                                        ),
                                      ),
                                    ),

                                  // Calm helper disclaimer + outline manual-entry chip (Section 7.5)
                                  Padding(
                                    padding: const EdgeInsets.only(
                                        top: AppSpacing.s4),
                                    child: Wrap(
                                      spacing: AppSpacing.s8,
                                      runSpacing: AppSpacing.s4,
                                      crossAxisAlignment:
                                          WrapCrossAlignment.center,
                                      children: [
                                        Text(
                                          strings.aiSummaryUnverified,
                                          style: context.appText.bodySmall
                                              ?.copyWith(fontSize: 11),
                                        ),
                                        HealthOsChip(
                                          label: strings.manualReportButton,
                                          variant: HealthOsChipVariant.outline,
                                          onTap: _openManualReportForm,
                                        ),
                                        HealthOsChip(
                                          label: classificationTitle(strings.language),
                                          variant: HealthOsChipVariant.outline,
                                          onTap: () => Navigator.of(context).push(
                                            MaterialPageRoute<void>(
                                              builder: (_) => ClassificationScreen(initial: _composerController.text),
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),

                          if (chatState.isSpeaking &&
                              !chatState.is3dAgentVisible)
                            Padding(
                              padding:
                                  const EdgeInsets.only(bottom: AppSpacing.s8),
                              child: Center(
                                child: HealthOsCard(
                                  radius: AppRadius.full,
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 14,
                                    vertical: 7,
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(
                                        LucideIcons.audioLines,
                                        size: 16,
                                        color: colors.accent,
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        strings.speakingStatusLabel,
                                        style: context.appText.labelMedium
                                            ?.copyWith(
                                          color: colors.accentInk,
                                          fontWeight: FontWeight.w500,
                                        ),
                                      ),
                                      const SizedBox(width: 8),
                                      InkWell(
                                        onTap: () => unawaited(
                                          ref
                                              .read(chatProvider.notifier)
                                              .stopSpeaking(),
                                        ),
                                        child: const Icon(
                                          LucideIcons.square,
                                          size: 13,
                                          color: HealthOsTokens.ink800,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            ),

                          // Bottom composer bar positioned cleanly above dock with opaque warm fade
                          Container(
                            width: double.infinity,
                            padding: EdgeInsets.fromLTRB(
                              0,
                              AppSpacing.s4,
                              0,
                              bottomComposerSpace,
                            ),
                            decoration: BoxDecoration(
                              gradient: LinearGradient(
                                begin: Alignment.topCenter,
                                end: Alignment.bottomCenter,
                                colors: [
                                  HealthOsTokens.bgScreen
                                      .withValues(alpha: 0.92),
                                  HealthOsTokens.bgScreen,
                                ],
                              ),
                            ),
                            child: _ComposerBar(
                              controller: _composerController,
                              focusNode: _composerFocus,
                              hasText: _hasTypedText,
                              is3dAgentOpen: chatState.is3dAgentVisible,
                              isListening: chatState.isListening,
                              isSpeaking: chatState.isSpeaking,
                              isSending: chatState.isSending,
                              strings: strings,
                              onOpenAttach: () => _showQuickAttachSheet(
                                chatState.activeDraft,
                              ),
                              onSendText: _sendText,
                              onToggleVoiceAgent: () =>
                                  _open3dVoiceModal(autoListen: true),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  if (!inShell && chatState.is3dAgentVisible)
                    Positioned(
                      left: resolvedOffset.dx,
                      top: resolvedOffset.dy,
                      child: Voice3dFloatingAgent(
                        isDraggingPosition: _isDraggingAgent,
                        onPanStart: (_) {
                          setState(() => _isDraggingAgent = true);
                        },
                        onPanUpdate: (details) {
                          final base = _floatingAgentOffset ?? defaultOffset;
                          setState(() {
                            _floatingAgentOffset = _clampAgentOffset(
                              base + details.delta,
                              constraints,
                            );
                          });
                        },
                        onPanEnd: (_) {
                          setState(() => _isDraggingAgent = false);
                        },
                        onLongPressStart: (_) {
                          HapticFeedback.heavyImpact();
                          setState(() {
                            _isDraggingAgent = true;
                            _dragStartOffset = resolvedOffset;
                          });
                        },
                        onLongPressMoveUpdate: (details) {
                          final base = _dragStartOffset ?? resolvedOffset;
                          setState(() {
                            _floatingAgentOffset = _clampAgentOffset(
                              base + details.offsetFromOrigin,
                              constraints,
                            );
                          });
                        },
                        onLongPressEnd: (_) {
                          setState(() {
                            _isDraggingAgent = false;
                            _dragStartOffset = null;
                          });
                        },
                      ),
                    ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _BotWelcomeCard extends StatelessWidget {
  const _BotWelcomeCard({required this.greeting, required this.subtitle});

  final String greeting;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    final maxWidth = MediaQuery.sizeOf(context).width * 0.80;
    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: maxWidth),
        child: Container(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.s16,
            vertical: AppSpacing.s12,
          ),
          decoration: const BoxDecoration(
            color: HealthOsTokens.bgSurface,
            borderRadius: BorderRadius.only(
              topLeft: Radius.circular(AppRadius.md),
              topRight: Radius.circular(AppRadius.md),
              bottomRight: Radius.circular(AppRadius.md),
              bottomLeft: Radius.circular(6),
            ),
            boxShadow: AppShadows.shadow1,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                subtitle,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: context.appText.labelSmall?.copyWith(
                  color: HealthOsTokens.green700,
                ),
              ),
              const SizedBox(height: AppSpacing.s4),
              Text(greeting, style: context.appText.bodyLarge),
            ],
          ),
        ),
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
    final maxWidth = MediaQuery.sizeOf(context).width * (isUser ? 0.75 : 0.80);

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
                color:
                    isUser ? HealthOsTokens.ink800 : HealthOsTokens.bgSurface,
                borderRadius: BorderRadius.only(
                  topLeft: const Radius.circular(AppRadius.md),
                  topRight: const Radius.circular(AppRadius.md),
                  bottomLeft: Radius.circular(isUser ? AppRadius.md : 6),
                  bottomRight: Radius.circular(isUser ? 6 : AppRadius.md),
                ),
                boxShadow: isUser ? null : AppShadows.shadow1,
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
                            ? _FormattedChatText(
                                text: message.text,
                                style: context.appText.bodyLarge?.copyWith(
                                  color: isUser
                                      ? HealthOsTokens.onDark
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
                        const SizedBox(width: AppSpacing.s8),
                        InkWell(
                          onTap: onReadAloud,
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          child: Padding(
                            padding: const EdgeInsets.all(2),
                            child: Icon(
                              LucideIcons.volume2,
                              size: 16,
                              color: colors.accent,
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                  if (!isUser &&
                      (((message.securityNotice ??
                                      message.analysis?.securityNotice)
                                  ?.trim()
                                  .isNotEmpty ??
                              false) ||
                          message.blockedActions.isNotEmpty ||
                          (message.analysis?.blockedActions.isNotEmpty ??
                              false) ||
                          (message.analysis?.isSecurityBlocked ?? false))) ...[
                    const SizedBox(height: AppSpacing.s8),
                    _SecurityNoticePill(
                      messageText: message.text,
                      notice: (message.securityNotice ??
                              message.analysis?.securityNotice)
                          ?.trim(),
                      blockedActions: message.blockedActions.isNotEmpty
                          ? message.blockedActions
                          : (message.analysis?.blockedActions ??
                              const <String>[]),
                    ),
                  ],
                  if (!isUser &&
                      message.analysis != null &&
                      !message.analysis!.isQuery &&
                      !message.analysis!.isSecurityBlocked) ...[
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
                    Icon(LucideIcons.circleAlert,
                        size: 14, color: colors.danger),
                    const SizedBox(width: AppSpacing.s4),
                    Text(
                      message.queuedOffline
                          ? '${strings.queuedOfflineNote} · ${strings.retryLabel}'
                          : strings.retryLabel,
                      style: context.appText.bodySmall?.copyWith(
                        color: colors.danger,
                        fontWeight: FontWeight.w500,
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

void _showTicketStatusSheet(
  BuildContext context,
  GrievanceTicket? ticket,
  String ticketId,
  AppStrings strings,
) {
  showModalBottomSheet<void>(
    context: context,
    backgroundColor: Colors.transparent,
    builder: (ctx) {
      final statusVal = ticket?.status ?? 'RECEIVED';
      final priorityVal = ticket?.priorityBand ?? 'MEDIUM';
      final deptVal = ticket?.department ?? '';
      return HealthOsBottomSheetFrame(
        accent: AppScreenAccent.green,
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
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        strings.trackStatusLabel,
                        style: ctx.appText.titleLarge,
                      ),
                      const SizedBox(height: 2),
                      Text(
                        ticketId,
                        style: ctx.appText.bodySmall,
                      ),
                    ],
                  ),
                ),
                StatusChip.fromStatus(statusVal, strings),
              ],
            ),
            const SizedBox(height: AppSpacing.s12),
            HealthOsCard(
              radius: AppRadius.md,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(strings.priorityField, style: ctx.appText.bodySmall),
                      StatusChip(
                        label: priorityVal,
                        variant: priorityVal.toUpperCase() == 'HIGH' ||
                                priorityVal.toUpperCase() == 'CRITICAL'
                            ? StatusChipVariant.severe
                            : StatusChipVariant.neutral,
                      ),
                    ],
                  ),
                  if (deptVal.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.s8),
                    Text(
                      '${strings.departmentLabel}: $deptVal',
                      style: ctx.appText.bodyMedium,
                    ),
                  ],
                  if (ticket?.resolutionText != null &&
                      ticket!.resolutionText!.trim().isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.s8),
                    Text(
                      ticket.resolutionText!,
                      style: ctx.appText.bodySmall,
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      );
    },
  );
}

class _TicketConfirmedBannerCard extends ConsumerStatefulWidget {
  const _TicketConfirmedBannerCard({
    required this.ticketId,
    required this.department,
    required this.strings,
    required this.onViewDetails,
    required this.onStartNew,
    this.liveTicket,
    this.onTrackStatus,
  });

  final String ticketId;
  final String department;
  final GrievanceTicket? liveTicket;
  final AppStrings strings;
  final VoidCallback? onTrackStatus;
  final VoidCallback onViewDetails;
  final VoidCallback onStartNew;

  @override
  ConsumerState<_TicketConfirmedBannerCard> createState() =>
      _TicketConfirmedBannerCardState();
}

class _TicketConfirmedBannerCardState
    extends ConsumerState<_TicketConfirmedBannerCard> {
  bool _expandedComplaint = false;

  StatusChipVariant _priorityVariant(String raw) {
    switch (raw.trim().toUpperCase()) {
      case 'CRITICAL':
      case 'HIGH':
        return StatusChipVariant.severe;
      case 'LOW':
        return StatusChipVariant.neutral;
      default:
        return StatusChipVariant.pending;
    }
  }

  void _openFullImageViewer(
    BuildContext context,
    String imageUrl,
  ) {
    showDialog<void>(
      context: context,
      barrierColor: Colors.black87,
      builder: (dlgCtx) => Dialog.fullscreen(
        backgroundColor: Colors.black,
        child: Stack(
          children: [
            Center(
              child: InteractiveViewer(
                minScale: 0.8,
                maxScale: 4.0,
                child: Image.network(imageUrl, fit: BoxFit.contain),
              ),
            ),
            Positioned(
              top: 24,
              right: 20,
              child: IconButton(
                onPressed: () => Navigator.of(dlgCtx).pop(),
                icon: const Icon(LucideIcons.x, color: Colors.white),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = widget.strings;
    final dashTickets = ref.watch(dashboardProvider.select((s) => s.tickets));
    final syncedTicket =
        dashTickets.where((t) => t.ticketId == widget.ticketId).firstOrNull ??
            widget.liveTicket;
    final baseUrl = ref.watch(apiBaseUrlProvider);

    final statusVal = syncedTicket?.status ?? 'RECEIVED';
    final priorityVal = syncedTicket?.priorityBand ?? 'MEDIUM';
    final complaintText = (syncedTicket?.description ?? '').trim();
    final categoryVal = (syncedTicket?.category ?? '').trim();
    final subcategoryVal = (syncedTicket?.subcategory ?? '').trim();
    final talukaVal = (syncedTicket?.broadLocationTaluka ?? '').trim();
    final localityVal =
        (syncedTicket?.broadLocationLocality ?? syncedTicket?.location ?? '')
            .trim();
    final attachments = syncedTicket?.attachments ?? const <TicketAttachment>[];

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(20),
        boxShadow: AppShadows.shadow1,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Header: compact check badge + Grievance registered + Status pill + single-line GRV ID
          Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Container(
                width: 26,
                height: 26,
                decoration: const BoxDecoration(
                  color: HealthOsTokens.green100,
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  LucideIcons.circleCheck,
                  size: 14,
                  color: HealthOsTokens.green700,
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Text(
                  strings.grievanceRegisteredTitle,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.labelLarge?.copyWith(
                    color: colors.textPrimary,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              StatusChip.fromStatus(statusVal, strings),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: HealthOsTokens.bgSurfaceMuted,
                  borderRadius: BorderRadius.circular(AppRadius.xs),
                ),
                child: Text(
                  widget.ticketId,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.labelMedium?.copyWith(
                    color: HealthOsTokens.ink900,
                    fontWeight: FontWeight.w600,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
              ),
              const SizedBox(width: 4),
              InkWell(
                borderRadius: BorderRadius.circular(AppRadius.full),
                onTap: () {
                  Clipboard.setData(ClipboardData(text: widget.ticketId));
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text(strings.copiedIdBanner)),
                  );
                },
                child: Padding(
                  padding: const EdgeInsets.all(4),
                  child: Icon(
                    LucideIcons.copy,
                    size: 13,
                    color: colors.textMuted,
                  ),
                ),
              ),
              const Spacer(),
              StatusChip(
                label: priorityVal,
                variant: _priorityVariant(priorityVal),
              ),
            ],
          ),

          if (complaintText.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            Divider(height: 1, color: colors.border),
            const SizedBox(height: AppSpacing.s8),
            Text(
              complaintText,
              maxLines: _expandedComplaint ? null : 2,
              overflow: _expandedComplaint
                  ? TextOverflow.visible
                  : TextOverflow.ellipsis,
              style: context.appText.bodyMedium?.copyWith(
                color: colors.textPrimary,
                height: 1.38,
              ),
            ),
            if (complaintText.length > 95)
              Align(
                alignment: Alignment.centerLeft,
                child: InkWell(
                  onTap: () =>
                      setState(() => _expandedComplaint = !_expandedComplaint),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 2),
                    child: Text(
                      _expandedComplaint ? strings.showLess : strings.readMore,
                      style: context.appText.labelSmall?.copyWith(
                        color: HealthOsTokens.green700,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
              ),
          ],

          // Compact metadata strip for Classification + Taluka + Locality
          if (categoryVal.isNotEmpty ||
              subcategoryVal.isNotEmpty ||
              talukaVal.isNotEmpty ||
              localityVal.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: HealthOsTokens.bgScreen,
                borderRadius: BorderRadius.circular(AppRadius.sm),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (categoryVal.isNotEmpty || subcategoryVal.isNotEmpty)
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${strings.categoryField}: ',
                          style: context.appText.labelSmall?.copyWith(
                            color: colors.textMuted,
                          ),
                        ),
                        Expanded(
                          child: Text(
                            subcategoryVal.isNotEmpty
                                ? '$categoryVal · $subcategoryVal'
                                : categoryVal,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: context.appText.labelMedium?.copyWith(
                              color: colors.textPrimary,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ),
                      ],
                    ),
                  if ((categoryVal.isNotEmpty || subcategoryVal.isNotEmpty) &&
                      (talukaVal.isNotEmpty || localityVal.isNotEmpty))
                    const SizedBox(height: 6),
                  if (talukaVal.isNotEmpty || localityVal.isNotEmpty)
                    Row(
                      children: [
                        if (talukaVal.isNotEmpty)
                          Expanded(
                            child: Row(
                              children: [
                                Text(
                                  '${strings.talukaField}: ',
                                  style: context.appText.labelSmall?.copyWith(
                                    color: colors.textMuted,
                                  ),
                                ),
                                Expanded(
                                  child: Text(
                                    talukaVal,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style:
                                        context.appText.labelMedium?.copyWith(
                                      color: colors.textPrimary,
                                      fontWeight: FontWeight.w500,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        if (talukaVal.isNotEmpty && localityVal.isNotEmpty)
                          const SizedBox(width: AppSpacing.s8),
                        if (localityVal.isNotEmpty)
                          Expanded(
                            child: Row(
                              children: [
                                Text(
                                  '${strings.localityField}: ',
                                  style: context.appText.labelSmall?.copyWith(
                                    color: colors.textMuted,
                                  ),
                                ),
                                Expanded(
                                  child: Text(
                                    localityVal,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style:
                                        context.appText.labelMedium?.copyWith(
                                      color: colors.textPrimary,
                                      fontWeight: FontWeight.w500,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
                ],
              ),
            ),
          ],

          // Image evidence: hidden completely when no images exist
          if (attachments.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            SizedBox(
              height: 52,
              child: ListView(
                scrollDirection: Axis.horizontal,
                children: attachments.map((att) {
                  final rawUrl =
                      (att.thumbnailUri != null && att.thumbnailUri!.isNotEmpty)
                          ? att.thumbnailUri!
                          : att.fileUri;
                  final resolvedUrl = rawUrl.isNotEmpty
                      ? ApiConfig.resolveMediaUrl(baseUrl, rawUrl)
                      : '';
                  return Padding(
                    padding: const EdgeInsets.only(right: AppSpacing.s8),
                    child: GestureDetector(
                      onTap: resolvedUrl.isNotEmpty
                          ? () => _openFullImageViewer(context, resolvedUrl)
                          : null,
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(AppRadius.xs),
                        child: Container(
                          width: 52,
                          height: 52,
                          color: colors.surfaceAlt,
                          child: resolvedUrl.isNotEmpty
                              ? Image.network(
                                  resolvedUrl,
                                  fit: BoxFit.cover,
                                  errorBuilder: (_, __, ___) => Icon(
                                    LucideIcons.image,
                                    size: 18,
                                    color: colors.textSecondary,
                                  ),
                                )
                              : Icon(
                                  LucideIcons.image,
                                  size: 18,
                                  color: colors.textSecondary,
                                ),
                        ),
                      ),
                    ),
                  );
                }).toList(growable: false),
              ),
            ),
          ],

          const SizedBox(height: AppSpacing.s12),
          Row(
            children: [
              Expanded(
                flex: 2,
                child: SizedBox(
                  height: 38,
                  child: OutlinedButton(
                    onPressed: widget.onTrackStatus ?? widget.onViewDetails,
                    style: OutlinedButton.styleFrom(
                      foregroundColor: HealthOsTokens.ink900,
                      backgroundColor: HealthOsTokens.bgSurfaceMuted,
                      side: BorderSide(color: colors.border),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(AppRadius.full),
                      ),
                      padding: const EdgeInsets.symmetric(horizontal: 6),
                    ),
                    child: Text(
                      strings.trackStatusLabel,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.labelMedium?.copyWith(
                        fontSize: 12,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                flex: 3,
                child: SizedBox(
                  height: 38,
                  child: FilledButton.icon(
                    onPressed: widget.onViewDetails,
                    style: FilledButton.styleFrom(
                      backgroundColor: HealthOsTokens.ink800,
                      foregroundColor: HealthOsTokens.onDark,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(AppRadius.full),
                      ),
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                    ),
                    icon: const Icon(LucideIcons.eye, size: 13),
                    label: Text(
                      strings.viewDetailsLabel,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.labelMedium?.copyWith(
                        fontSize: 12,
                        color: HealthOsTokens.onDark,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 2),
              PopupMenuButton<String>(
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(minWidth: 140),
                icon: Icon(
                  LucideIcons.ellipsisVertical,
                  size: 16,
                  color: colors.textSecondary,
                ),
                onSelected: (value) {
                  if (value == 'copy') {
                    Clipboard.setData(ClipboardData(text: widget.ticketId));
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(content: Text(strings.copiedIdBanner)),
                    );
                  } else if (value == 'new') {
                    widget.onStartNew();
                  }
                },
                itemBuilder: (_) => [
                  PopupMenuItem<String>(
                    value: 'copy',
                    child: Text(strings.copyIdLabel),
                  ),
                  PopupMenuItem<String>(
                    value: 'new',
                    child: Text(strings.startNewComplaint),
                  ),
                ],
              ),
            ],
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
    this.is3dAgentOpen = false,
    this.isListening = false,
    this.isSpeaking = false,
    required this.isSending,
    required this.strings,
    required this.onOpenAttach,
    required this.onSendText,
    required this.onToggleVoiceAgent,
  });

  final TextEditingController controller;
  final FocusNode focusNode;
  final bool hasText;
  final bool is3dAgentOpen;
  final bool isListening;
  final bool isSpeaking;
  final bool isSending;
  final AppStrings strings;
  final VoidCallback onOpenAttach;
  final VoidCallback onSendText;
  final VoidCallback onToggleVoiceAgent;

  @override
  Widget build(BuildContext context) {
    final activeBorderColor = !is3dAgentOpen
        ? HealthOsTokens.borderHairline
        : isListening
            ? HealthOsTokens.green500.withValues(alpha: 0.65)
            : isSpeaking
                ? HealthOsTokens.blue400.withValues(alpha: 0.65)
                : HealthOsTokens.green500.withValues(alpha: 0.35);

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s16),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            maxWidth: AppSpacing.maxMobileWidth,
            minHeight: 48,
          ),
          child: AnimatedContainer(
            duration: AppMotion.fast,
            curve: AppMotion.easeOut,
            height: 48,
            padding: const EdgeInsets.symmetric(horizontal: 6),
            decoration: BoxDecoration(
              color: HealthOsTokens.bgSurface,
              borderRadius: BorderRadius.circular(AppRadius.full),
              border: Border.all(
                color: activeBorderColor,
                width: is3dAgentOpen && (isListening || isSpeaking) ? 1.5 : 1.0,
              ),
              boxShadow: is3dAgentOpen && isListening
                  ? <BoxShadow>[
                      ...AppShadows.shadow1,
                      BoxShadow(
                        color: HealthOsTokens.green500.withValues(alpha: 0.14),
                        blurRadius: 12,
                        offset: const Offset(0, 3),
                      ),
                    ]
                  : AppShadows.shadow1,
            ),
            child: Row(
              children: [
                // Leading circular add button (36px, --bg-surface-muted)
                HealthOsCircleIconButton(
                  icon: LucideIcons.plus,
                  tooltip: strings.manualReportButton,
                  onPressed: onOpenAttach,
                ),
                const SizedBox(width: AppSpacing.s8),
                if (is3dAgentOpen && isListening && !hasText) ...[
                  Container(
                    width: 8,
                    height: 8,
                    decoration: const BoxDecoration(
                      color: HealthOsTokens.green500,
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: AppSpacing.s8),
                ],
                Expanded(
                  child: TextField(
                    controller: controller,
                    focusNode: focusNode,
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => onSendText(),
                    style: context.appText.bodyLarge,
                    decoration: InputDecoration(
                      filled: false,
                      hintText: (is3dAgentOpen && isListening)
                          ? strings.askOrReportListeningHint
                          : strings.askOrReportHint,
                      hintStyle: context.appText.bodyLarge?.copyWith(
                        color: (is3dAgentOpen && isListening)
                            ? HealthOsTokens.green700
                            : HealthOsTokens.ink400,
                      ),
                      border: InputBorder.none,
                      enabledBorder: InputBorder.none,
                      focusedBorder: InputBorder.none,
                      isDense: true,
                      contentPadding: EdgeInsets.zero,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                // Trailing circular action button connected to the 5th AI orb control:
                // Send (dark arrowUp) when text is typed, otherwise active green mic when AI agent is open
                Semantics(
                  button: true,
                  toggled: !hasText && is3dAgentOpen,
                  label: hasText
                      ? strings.sendMessageTooltip
                      : strings.toggleVoiceAssistantTooltip,
                  child: HealthOsCircleIconButton(
                    key: hasText
                        ? const ValueKey<String>('composer_send_btn')
                        : (is3dAgentOpen
                            ? const ValueKey<String>('composer_mic_active')
                            : const ValueKey<String>('composer_mic_idle')),
                    icon: hasText ? LucideIcons.arrowUp : LucideIcons.mic,
                    tooltip: hasText
                        ? strings.sendMessageTooltip
                        : strings.toggleVoiceAssistantTooltip,
                    backgroundColor: hasText
                        ? HealthOsTokens.ink800
                        : (is3dAgentOpen
                            ? HealthOsTokens.green500
                            : HealthOsTokens.bgSurfaceMuted),
                    iconColor: (hasText || is3dAgentOpen)
                        ? HealthOsTokens.onDark
                        : HealthOsTokens.ink800,
                    onPressed: hasText
                        ? onSendText
                        : ((isSending && !is3dAgentOpen)
                            ? null
                            : onToggleVoiceAgent),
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

class _FormattedChatText extends StatelessWidget {
  const _FormattedChatText({
    required this.text,
    required this.style,
  });

  final String text;
  final TextStyle? style;

  static final RegExp _tokenRe = RegExp(
    r'\b(GRV-\d{6,8}-\d{3,6}|DRF-\d{6,8}-\d{3,6}|PENDING|IN_REVIEW|HUMAN_REVIEW|HUMAN_REVIEW_RESTRICTED|WITH_OFFICER|IN_PROGRESS|RESOLUTION_PROPOSED|RESOLVED_PENDING_CITIZEN|CLOSED_AUTO|REOPENED_DISPUTED|RECEIVED|ASSIGNED|RESOLVED|CLOSED|REOPENED|REJECTED|CRITICAL|HIGH|MEDIUM|LOW|DRAFT)\b',
  );

  ({Color bg, Color fg, Color? border, String label, bool isId})? _badgeSpec(
    String token,
  ) {
    if (token.startsWith('GRV-') || token.startsWith('DRF-')) {
      return (
        bg: HealthOsTokens.bgSurfaceMuted,
        fg: HealthOsTokens.ink900,
        border: HealthOsTokens.borderHairline,
        label: token,
        isId: true,
      );
    }
    switch (token) {
      case 'PENDING':
      case 'IN_REVIEW':
      case 'HUMAN_REVIEW':
      case 'HUMAN_REVIEW_RESTRICTED':
      case 'RECEIVED':
      case 'DRAFT':
      case 'MEDIUM':
        return (
          bg: const Color(0xFFFEF3C7),
          fg: const Color(0xFF92400E),
          border: const Color(0xFFFDE68A),
          label: _prettyStatus(token),
          isId: false,
        );
      case 'ASSIGNED':
      case 'WITH_OFFICER':
      case 'IN_PROGRESS':
        return (
          bg: HealthOsTokens.blue100,
          fg: HealthOsTokens.blue800,
          border: null,
          label: _prettyStatus(token),
          isId: false,
        );
      case 'RESOLVED':
      case 'RESOLUTION_PROPOSED':
      case 'RESOLVED_PENDING_CITIZEN':
      case 'CLOSED':
      case 'CLOSED_AUTO':
        return (
          bg: HealthOsTokens.green100,
          fg: HealthOsTokens.green700,
          border: null,
          label: _prettyStatus(token),
          isId: false,
        );
      case 'CRITICAL':
      case 'HIGH':
      case 'REOPENED':
      case 'REOPENED_DISPUTED':
      case 'REJECTED':
        return (
          bg: HealthOsTokens.dangerBg,
          fg: HealthOsTokens.danger,
          border: null,
          label: _prettyStatus(token),
          isId: false,
        );
      case 'LOW':
        return (
          bg: HealthOsTokens.chipNeutralBg,
          fg: HealthOsTokens.ink600,
          border: null,
          label: 'Low',
          isId: false,
        );
      default:
        return null;
    }
  }

  static String _prettyStatus(String raw) {
    final words = raw.toLowerCase().split('_').where((w) => w.isNotEmpty);
    return words.map((w) => '${w[0].toUpperCase()}${w.substring(1)}').join(' ');
  }

  List<InlineSpan> _appendHighlightedSegment(
    String segment, {
    required bool isBold,
  }) {
    final out = <InlineSpan>[];
    final segStyle =
        isBold ? const TextStyle(fontWeight: FontWeight.w600) : null;
    var pos = 0;
    for (final m in _tokenRe.allMatches(segment)) {
      if (m.start > pos) {
        out.add(
            TextSpan(text: segment.substring(pos, m.start), style: segStyle));
      }
      final token = m.group(0)!;
      final spec = _badgeSpec(token);
      if (spec == null) {
        out.add(TextSpan(text: token, style: segStyle));
      } else if (spec.isId) {
        out.add(
          TextSpan(
            text: '\u00A0${spec.label}\u00A0',
            style: TextStyle(
              backgroundColor: spec.bg,
              color: spec.fg,
              fontWeight: FontWeight.w600,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
          ),
        );
      } else {
        out.add(
          WidgetSpan(
            alignment: PlaceholderAlignment.middle,
            child: Container(
              margin: const EdgeInsets.symmetric(horizontal: 2),
              padding: EdgeInsets.symmetric(
                horizontal: spec.isId ? 7 : 8,
                vertical: 2,
              ),
              decoration: BoxDecoration(
                color: spec.bg,
                borderRadius: BorderRadius.circular(
                  spec.isId ? AppRadius.xs : AppRadius.full,
                ),
                border: spec.border != null
                    ? Border.all(color: spec.border!, width: 1)
                    : null,
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (!spec.isId) ...[
                    Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(
                        color: spec.fg,
                        shape: BoxShape.circle,
                      ),
                    ),
                    const SizedBox(width: 5),
                  ],
                  Text(
                    spec.label,
                    style: TextStyle(
                      fontSize: 11.5,
                      height: 1.15,
                      fontWeight: FontWeight.w600,
                      color: spec.fg,
                      fontFeatures: spec.isId
                          ? const [FontFeature.tabularFigures()]
                          : null,
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      }
      pos = m.end;
    }
    if (pos < segment.length) {
      out.add(TextSpan(text: segment.substring(pos), style: segStyle));
    }
    return out;
  }

  @override
  Widget build(BuildContext context) {
    final normalizedLines = text.split('\n').map((rawLine) {
      var line = rawLine.replaceFirst(RegExp(r'^\s*#{1,4}\s+'), '');
      line = line.replaceFirstMapped(RegExp(r'^(\s*)[-*]\s+'), (m) {
        final indent = (m.group(1)?.isNotEmpty ?? false) ? '  ' : '';
        return '$indent• ';
      });
      return line;
    }).join('\n');

    final spans = <InlineSpan>[];
    final boldRe = RegExp(r'\*\*(.+?)\*\*');
    var cursor = 0;
    for (final match in boldRe.allMatches(normalizedLines)) {
      if (match.start > cursor) {
        spans.addAll(
          _appendHighlightedSegment(
            normalizedLines.substring(cursor, match.start),
            isBold: false,
          ),
        );
      }
      spans.addAll(
        _appendHighlightedSegment(
          match.group(1) ?? '',
          isBold: true,
        ),
      );
      cursor = match.end;
    }
    if (cursor < normalizedLines.length) {
      spans.addAll(
        _appendHighlightedSegment(
          normalizedLines.substring(cursor),
          isBold: false,
        ),
      );
    }
    if (spans.isEmpty) {
      return Text(normalizedLines, style: style);
    }
    return Text.rich(
      TextSpan(style: style, children: spans),
    );
  }
}

class _SecurityNoticePill extends StatelessWidget {
  const _SecurityNoticePill({
    required this.messageText,
    required this.notice,
    required this.blockedActions,
  });

  final String messageText;
  final String? notice;
  final List<String> blockedActions;

  static String _humanizeAction(String raw) {
    final cleaned = raw.trim().replaceAll('_', ' ').replaceAll(':', ' · ');
    if (cleaned.isEmpty) return raw;
    return cleaned
        .toLowerCase()
        .split(' ')
        .where((w) => w.isNotEmpty)
        .map((w) => '${w[0].toUpperCase()}${w.substring(1)}')
        .join(' ');
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final trimmedNotice = notice?.trim() ?? '';
    final showNoticeBody = trimmedNotice.isNotEmpty &&
        !messageText.toLowerCase().contains(trimmedNotice.toLowerCase());
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s8),
      decoration: BoxDecoration(
        color: colors.warningBg,
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: colors.amber700.withValues(alpha: 0.28)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Icon(LucideIcons.shieldAlert, size: 13, color: colors.amber700),
              const SizedBox(width: AppSpacing.s4),
              Expanded(
                child: Text(
                  blockedActions.isNotEmpty
                      ? 'Unauthorized action blocked'
                      : 'Security notice',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.bodySmall?.copyWith(
                    color: colors.amber700,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          if (showNoticeBody) ...[
            const SizedBox(height: 4),
            Text(
              trimmedNotice,
              style: context.appText.bodySmall?.copyWith(
                color: colors.textPrimary,
              ),
            ),
          ],
          if (blockedActions.isNotEmpty) ...[
            const SizedBox(height: 6),
            Wrap(
              spacing: 6,
              runSpacing: 4,
              children: blockedActions
                  .map(
                    (code) => Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 2,
                      ),
                      decoration: BoxDecoration(
                        color: colors.surface,
                        borderRadius: BorderRadius.circular(AppRadius.full),
                        border: Border.all(
                          color: colors.danger.withValues(alpha: 0.35),
                        ),
                      ),
                      child: Text(
                        _humanizeAction(code),
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.danger,
                          fontSize: 10.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  )
                  .toList(growable: false),
            ),
          ],
        ],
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
    final confPct = (analysis.confidence * 100).round();
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s8),
      decoration: BoxDecoration(
        color: HealthOsTokens.green50,
        borderRadius: BorderRadius.circular(AppRadius.sm),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              const Icon(
                LucideIcons.sparkles,
                size: 13,
                color: HealthOsTokens.green700,
              ),
              const SizedBox(width: AppSpacing.s4),
              Expanded(
                child: Text(
                  strings.liveAnalysisTitle,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.bodySmall?.copyWith(
                    color: HealthOsTokens.green700,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              Text(
                '${strings.languageDisplayName(analysis.detectedLanguage)} · $confPct%',
                style: context.appText.bodySmall?.copyWith(
                  color: HealthOsTokens.green700,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
          if (analysis.department.isNotEmpty) ...[
            const SizedBox(height: 2),
            Text(
              '${strings.departmentLabel}: ${analysis.department}',
              style: context.appText.bodySmall?.copyWith(
                color: HealthOsTokens.ink600,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
