import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/config/api_config.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/whatsapp_fab.dart';
import 'chat_models.dart';
import 'chat_provider.dart';
import 'draft_card_widget.dart';
import 'voice_hardware_service.dart';
import 'draft_location.dart';

enum ModifyDraftMode { chat, manual }

/// Modify Draft screen aligned with `modify-draft-reference.jpg` and
/// `modify-draft-workflow-reference.jpg`:
/// - `Chat (Voice/Text)` -> `POST /api/drafts/{id}/patch`
/// - `Edit Manually` -> `PUT /api/drafts/{id}` + `POST /api/drafts/{id}/polish`
/// - Evidence capture -> `POST /api/media/upload` + `POST /api/drafts/{id}/attachments`
/// - Modified Fields Diff & Version History (`v1 -> v2 -> v3`)
class ModifyDraftScreen extends ConsumerStatefulWidget {
  const ModifyDraftScreen({
    super.key,
    this.draftId,
    this.initialMode = ModifyDraftMode.chat,
    this.initialDraft,
  });

  final String? draftId;
  final ModifyDraftMode initialMode;
  final GrievanceDraft? initialDraft;

  @override
  ConsumerState<ModifyDraftScreen> createState() => _ModifyDraftScreenState();
}

class _ModifyDraftScreenState extends ConsumerState<ModifyDraftScreen> {
  late ModifyDraftMode _mode;
  final TextEditingController _patchController = TextEditingController();
  final TextEditingController _locationController = TextEditingController();
  final TextEditingController _wardController = TextEditingController();
  final TextEditingController _affectedController = TextEditingController();
  final TextEditingController _descriptionController = TextEditingController();
  final TextEditingController _missingController = TextEditingController();

  final List<({bool isUser, String text})> _patchLog =
      <({bool isUser, String text})>[];

  late String _selectedCategory;
  late DraftUrgency _selectedUrgency;
  int _selectedPhotoIdx = 0;
  bool _syncedControllers = false;
  String? _localFeedback;
  String? _locationError;
  String? _descriptionError;
  PickedEvidenceImage? _stagedPhoto;

  bool get _isNewManual =>
      widget.draftId == null || widget.draftId!.trim().isEmpty;

  @override
  void initState() {
    super.initState();
    _mode = _isNewManual ? ModifyDraftMode.manual : widget.initialMode;
    final draft = widget.initialDraft ??
        (_isNewManual ? null : ref.read(chatProvider).activeDraft);
    _initFromDraft(draft);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        unawaited(ref.read(chatProvider.notifier).loadCategories());
      }
    });
  }

  void _initFromDraft(GrievanceDraft? draft) {
    if (draft == null) {
      _selectedCategory = '';
      _selectedUrgency = DraftUrgency.medium;
      return;
    }
    _selectedCategory = draft.category;
    _selectedUrgency = draft.urgency;
    _locationController.text = draft.location;
    _wardController.text = draft.ward;
    _affectedController.text = draft.affectedHouseholds;
    _descriptionController.text = draft.description;
    _missingController.text = draft.missingDetails.join(', ');
    _syncedControllers = true;
  }

  @override
  void dispose() {
    _patchController.dispose();
    _locationController.dispose();
    _wardController.dispose();
    _affectedController.dispose();
    _descriptionController.dispose();
    _missingController.dispose();
    super.dispose();
  }

  Future<void> _submitPatchInstruction([String? preset]) async {
    if (_isNewManual) return;
    final draftId = widget.draftId!;
    final text = (preset ?? _patchController.text).trim();
    if (text.isEmpty) return;

    setState(() {
      _patchLog.add((isUser: true, text: text));
      if (preset == null) _patchController.clear();
      _localFeedback = null;
    });

    final res =
        await ref.read(chatProvider.notifier).patchDraftViaChat(draftId, text);
    if (!mounted) return;

    if (res.ok) {
      final updated = ref.read(chatProvider).activeDraft;
      if (updated != null) {
        _locationController.text = updated.location;
        _affectedController.text = updated.affectedHouseholds;
        _descriptionController.text = updated.description;
        _selectedUrgency = updated.urgency;
        _selectedCategory = updated.category;
      }
      setState(() {
        _patchLog.add((
          isUser: false,
          text: res.reply ??
              'Updated draft to v${updated?.version ?? ''}. Review changes below.',
        ));
      });
    } else if (res.error != null) {
      setState(() => _localFeedback = res.error);
    }
  }

  Future<void> _runAiPolish() async {
    if (_isNewManual) {
      setState(() {
        _localFeedback = ref.read(stringsProvider).manualAiHint;
      });
      return;
    }
    final strings = ref.read(stringsProvider);
    final lang = ref.read(localeProvider).code;
    final text = _descriptionController.text.trim();
    if (text.isEmpty) return;

    final res = await ref.read(chatProvider.notifier).polishDraftText(
          widget.draftId!,
          text: text,
          language: lang,
        );
    if (!mounted) return;

    if (res.result == null) {
      setState(() => _localFeedback = res.error ?? strings.errUnexpected);
      return;
    }

    await _showPolishCompareSheet(
      yours: text,
      polish: res.result!,
      strings: strings,
    );
  }

  Future<void> _showPolishCompareSheet({
    required String yours,
    required PolishSuggestionResult polish,
    required AppStrings strings,
  }) async {
    final chosen = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (ctx) {
        return HealthOsBottomSheetFrame(
          accent: AppScreenAccent.lavender,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
                const SizedBox(height: AppSpacing.s16),
                Text(strings.polishCompareTitle, style: ctx.appText.titleLarge),
                const SizedBox(height: AppSpacing.s4),
                Text(strings.polishSameFactsNote, style: ctx.appText.bodySmall),
                const SizedBox(height: AppSpacing.s16),
                Text(strings.polishYours, style: ctx.appText.labelSmall),
                const SizedBox(height: AppSpacing.s4),
                Container(
                  padding: const EdgeInsets.all(AppSpacing.s12),
                  decoration: BoxDecoration(
                    color: HealthOsTokens.bgSurfaceMuted,
                    borderRadius: BorderRadius.circular(AppRadius.md),
                  ),
                  child: Text(yours, style: ctx.appText.bodyMedium),
                ),
                const SizedBox(height: AppSpacing.s12),
                Text(
                  strings.polishImproved,
                  style: ctx.appText.labelSmall?.copyWith(
                    color: HealthOsTokens.lav700,
                  ),
                ),
                const SizedBox(height: AppSpacing.s4),
                Container(
                  padding: const EdgeInsets.all(AppSpacing.s12),
                  decoration: BoxDecoration(
                    color: HealthOsTokens.lav100,
                    borderRadius: BorderRadius.circular(AppRadius.md),
                  ),
                  child: Text(
                    polish.improved,
                    style: ctx.appText.bodyLarge,
                  ),
                ),
                const SizedBox(height: AppSpacing.s16),
                PrimaryButton(
                  label: strings.useImproved,
                  leadingIcon: LucideIcons.check,
                  onPressed: () => Navigator.of(ctx).pop(true),
                ),
                const SizedBox(height: AppSpacing.s8),
                SecondaryButton(
                  label: strings.keepMine,
                  onPressed: () => Navigator.of(ctx).pop(false),
                ),
              ],
            ),
        );
      },
    );

    if (chosen == true && mounted) {
      setState(() {
        _descriptionController.text = polish.improved;
      });
    }
  }

  Future<void> _saveManualChanges({bool popAfter = true}) async {
    final strings = ref.read(stringsProvider);
    final loc = _locationController.text.trim();
    final desc = _descriptionController.text.trim();
    if (desc.isEmpty || loc.isEmpty) {
      setState(() {
        _descriptionError = desc.isEmpty ? strings.descriptionField : null;
        _locationError = loc.isEmpty ? strings.locationField : null;
      });
      return;
    }
    setState(() {
      _descriptionError = null;
      _locationError = null;
    });

    if (_isNewManual) {
      final cats = ref.read(chatProvider).categories;
      CategoryOption? chosenCat;
      for (final c in cats) {
        if (c.category == _selectedCategory) {
          chosenCat = c;
          break;
        }
      }
      final res = await ref.read(chatProvider.notifier).createDraftManually(
            categoryId: chosenCat?.categoryId,
            category: _selectedCategory,
            subcategory: chosenCat?.subcategory,
            location: loc,
          selectedLocation: _selectedLocation,
            ward: _wardController.text.trim(),
            affectedScope: _affectedController.text.trim(),
            urgency: _selectedUrgency,
            description: desc,
            pendingPhoto: _stagedPhoto,
          );
      if (!mounted) return;
      if (!res.ok) {
        setState(() => _localFeedback = res.error ?? strings.errUnexpected);
        return;
      }
      if (res.polish != null) {
        await _showPolishCompareSheet(
          yours: desc,
          polish: res.polish!,
          strings: strings,
        );
      }
      if (mounted && popAfter) {
        Navigator.of(context).pop();
      }
      return;
    }

    final missing = _missingController.text
        .split(',')
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList(growable: false);

    final res = await ref.read(chatProvider.notifier).updateDraftManually(
          widget.draftId!,
          category: _selectedCategory,
          location: loc,
          selectedLocation: _selectedLocation,
          ward: _wardController.text.trim(),
          affectedScope: _affectedController.text.trim(),
          urgency: _selectedUrgency,
          description: desc,
          missingDetails: missing,
        );
    if (!mounted) return;

    if (!res.ok) {
      setState(() => _localFeedback = res.error ?? strings.errUnexpected);
      return;
    }

    if (res.polish != null) {
      await _showPolishCompareSheet(
        yours: desc,
        polish: res.polish!,
        strings: strings,
      );
    }

    if (mounted && popAfter) {
      Navigator.of(context).pop();
    }
  }

  Future<void> _pickAndUploadImage(ImageSource source) async {
    final hardware = ref.read(voiceHardwareServiceProvider);
    PickedEvidenceImage? picked;
    try {
      picked = await hardware.pickAndCompressImage(source: source);
    } on EvidencePermissionException {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: const Text(
            'Allow photo access in app settings to attach evidence.'),
        action: SnackBarAction(
          label: 'Settings',
          onPressed: () => unawaited(hardware.openAppSettings()),
        ),
      ));
      return;
    }
    if (picked == null || !mounted) return;
    if (_isNewManual) {
      setState(() => _stagedPhoto = picked);
      return;
    }
    await ref
        .read(chatProvider.notifier)
        .attachEvidenceImage(widget.draftId!, picked);
  }

  DraftLocation? _selectedLocation;
  Future<void> _fillGpsLocation() async {
    final selected = await chooseDraftLocation(context, ref.read(stringsProvider),
        ref.read(voiceHardwareServiceProvider), locality: _locationController.text.trim());
    if (mounted && selected != null) {
      setState(() {
        _selectedLocation = selected;
        _locationController.text = selected.label;
        _locationError = null;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final chatState = ref.watch(chatProvider);
    final draft =
        _isNewManual ? null : (chatState.activeDraft ?? widget.initialDraft);

    if (!_syncedControllers && draft != null) {
      _initFromDraft(draft);
    }

    final categoriesList = <String>{
      for (final c in chatState.categories)
        if (c.category.isNotEmpty) c.category,
      if (_selectedCategory.isNotEmpty) _selectedCategory,
    }.toList(growable: false);

    return WhatsAppOverlay(
      language: ref.watch(localeProvider),
      child: HealthOsScreenBackground(
      accent: AppScreenAccent.lavender,
      child: Scaffold(
        backgroundColor: Colors.transparent,
        appBar: AppBar(
          backgroundColor: Colors.transparent,
          leading: Padding(
            padding: const EdgeInsets.only(left: AppSpacing.s12),
            child: Center(
              child: HealthOsCircleIconButton(
                icon: LucideIcons.arrowLeft,
                tooltip: strings.backLabel,
                onPressed: () => Navigator.of(context).pop(),
              ),
            ),
          ),
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _isNewManual
                    ? strings.manualStartTitle
                    : strings.modifyDraftTitle,
                style: context.appText.titleLarge?.copyWith(
                  color: HealthOsTokens.plum900,
                ),
              ),
              if (draft != null)
                Text(
                  '${draft.draftId} · v${draft.version}',
                  style: context.appText.bodySmall?.copyWith(
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
            ],
          ),
          actions: const [
            Padding(
              padding: EdgeInsets.only(right: AppSpacing.s12),
              child: Center(child: HeaderLanguagePill()),
            ),
          ],
        ),
        body: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(AppSpacing.s20, AppSpacing.s20, AppSpacing.s20, 88),
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(
                  maxWidth: AppSpacing.maxMobileWidth,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                  if (_isNewManual) ...[
                    FeedbackBanner(
                      message: strings.manualAiHint,
                      type: FeedbackBannerType.info,
                    ),
                    const SizedBox(height: AppSpacing.s12),
                  ] else ...[
                    // Segmented mode switch: Chat (Voice/Text) vs Edit Manually
                    _ModeToggleBar(
                      selected: _mode,
                      chatLabel: strings.modifyViaChat,
                      manualLabel: strings.editManually,
                      onChanged: (next) => setState(() => _mode = next),
                    ),
                    const SizedBox(height: AppSpacing.s16),
                  ],

                  if (_localFeedback != null) ...[
                    FeedbackBanner(
                      message: _localFeedback!,
                      type: FeedbackBannerType.error,
                    ),
                    const SizedBox(height: AppSpacing.s12),
                  ],

                  if (_mode == ModifyDraftMode.chat && !_isNewManual)
                    _buildChatModifySection(colors, strings, chatState, draft)
                  else
                    _buildManualEditSection(
                      colors,
                      strings,
                      chatState,
                      categoriesList,
                    ),

                  const SizedBox(height: AppSpacing.s20),

                  // Add Evidence & Manage Photos section (works both for new manual creation & existing drafts)
                  _buildEvidenceSection(colors, strings, chatState, draft),

                  const SizedBox(height: AppSpacing.s16),

                  // Modified Fields Diff & Version History
                  if (draft != null)
                    _buildDiffAndHistory(colors, strings, draft),

                  const SizedBox(height: AppSpacing.s20),

                  if (draft != null)
                    AiDraftDisclaimerPill(
                      label: strings.aiDraftBadge,
                      confidence:
                          draft.confidence > 0 ? draft.confidence : null,
                      confidenceLabel: strings.aiConfidenceLabel,
                    ),
                  const SizedBox(height: AppSpacing.s16),

                  PrimaryButton(
                    label: _isNewManual
                        ? strings.manualSubmitAnalyze
                        : strings.confirmUpdateButton,
                    leadingIcon: _isNewManual
                        ? LucideIcons.sparkles
                        : LucideIcons.circleCheck,
                    isLoading: chatState.isModifying,
                    onPressed: _mode == ModifyDraftMode.manual || _isNewManual
                        ? () => _saveManualChanges(popAfter: true)
                        : () => Navigator.of(context).pop(),
                  ),
                  const SizedBox(height: AppSpacing.s8),
                  SecondaryButton(
                    label: strings.continueEditingButton,
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  ),
    );
  }

  Widget _buildChatModifySection(
    AppColors colors,
    AppStrings strings,
    ChatState chatState,
    GrievanceDraft? draft,
  ) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          padding: const EdgeInsets.all(AppSpacing.s16),
          decoration: BoxDecoration(
            color: colors.surface,
            borderRadius: BorderRadius.circular(AppRadius.lg),
            boxShadow: AppShadows.shadow1,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(LucideIcons.bot, size: 18, color: colors.accentInk),
                  const SizedBox(width: AppSpacing.s8),
                  Expanded(
                    child: Text(
                      strings.modifyChatPrompt,
                      style: context.appText.bodyLarge,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.s12),
              Wrap(
                spacing: AppSpacing.s8,
                runSpacing: AppSpacing.s8,
                children: [
                  ActionChip(
                    label: Text(
                      'Gate 2 -> Gate 4',
                      style: context.appText.bodySmall,
                    ),
                    onPressed: () =>
                        _submitPatchInstruction('Change location to Gate 4'),
                  ),
                  ActionChip(
                    label: Text(
                      strings.urgencyHigh,
                      style: context.appText.bodySmall,
                    ),
                    onPressed: () =>
                        _submitPatchInstruction('Set urgency to High'),
                  ),
                ],
              ),
              if (_patchLog.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.s12),
                ..._patchLog.map((entry) {
                  return Align(
                    alignment: entry.isUser
                        ? Alignment.centerRight
                        : Alignment.centerLeft,
                    child: Container(
                      margin: const EdgeInsets.only(bottom: AppSpacing.s8),
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.s12,
                        vertical: AppSpacing.s8,
                      ),
                      decoration: BoxDecoration(
                        color: entry.isUser
                            ? colors.sentBubble
                            : colors.surfaceAlt,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                      ),
                      child: Text(
                        entry.text,
                        style: context.appText.bodyMedium?.copyWith(
                          color: entry.isUser
                              ? colors.onPrimary
                              : colors.textPrimary,
                        ),
                      ),
                    ),
                  );
                }),
              ],
              const SizedBox(height: AppSpacing.s12),
              Row(
                children: [
                  Expanded(
                    child: AppTextField(
                      controller: _patchController,
                      hintText: strings.modifyInstructionHint,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (_) => _submitPatchInstruction(),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.s8),
                  SizedBox(
                    width: AppSpacing.s48,
                    height: AppSpacing.s48,
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        backgroundColor: colors.primaryStrong,
                        padding: EdgeInsets.zero,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(AppRadius.md),
                        ),
                      ),
                      onPressed: chatState.isModifying
                          ? null
                          : _submitPatchInstruction,
                      child: chatState.isModifying
                          ? SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: colors.onPrimary,
                              ),
                            )
                          : Icon(
                              LucideIcons.send,
                              size: 18,
                              color: colors.onPrimary,
                            ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        if (draft != null) ...[
          const SizedBox(height: AppSpacing.s16),
          DraftCardWidget(
            draft: draft,
            strings: strings,
            showActions: false,
            onAddPhoto: () => _pickAndUploadImage(ImageSource.gallery),
            onRemovePhoto: (id) => ref
                .read(chatProvider.notifier)
                .removeAttachment(draft.draftId, id),
          ),
        ],
      ],
    );
  }

  Widget _buildManualEditSection(
    AppColors colors,
    AppStrings strings,
    ChatState chatState,
    List<String> categoriesList,
  ) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        boxShadow: AppShadows.shadow1,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            strings.categoryField,
            style: context.appText.bodyMedium?.copyWith(
              color: colors.textPrimary,
              fontWeight: FontWeight.w600,
              fontSize: 13,
            ),
          ),
          if (categoriesList.isEmpty) ...[
            Text(
              'No categories are available from the server. You can retry or continue with an unclassified draft.',
              style: context.appText.bodySmall
                  ?.copyWith(color: colors.textSecondary),
            ),
            TextButton.icon(
              onPressed: () => ref.read(chatProvider.notifier).loadCategories(),
              icon: const Icon(LucideIcons.refreshCw, size: 16),
              label: const Text('Retry category load'),
            ),
          ],
          const SizedBox(height: AppSpacing.s8),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: categoriesList.contains(_selectedCategory)
                ? _selectedCategory
                : null,
            hint: const Text('Select an available category'),
            decoration: InputDecoration(
              filled: true,
              fillColor: colors.surface,
              contentPadding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.s16,
                vertical: AppSpacing.s12,
              ),
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(AppRadius.md),
                borderSide: BorderSide(color: colors.border),
              ),
              enabledBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(AppRadius.md),
                borderSide: BorderSide(color: colors.border),
              ),
            ),
            items: categoriesList
                .map(
                  (c) => DropdownMenuItem<String>(
                    value: c,
                    child: Text(c, overflow: TextOverflow.ellipsis),
                  ),
                )
                .toList(growable: false),
            onChanged: categoriesList.isEmpty
                ? null
                : (val) {
                    if (val != null) setState(() => _selectedCategory = val);
                  },
          ),
          const SizedBox(height: AppSpacing.s16),
          AppTextField(
            controller: _locationController,
            label: strings.locationField,
            errorText: _locationError,
            prefixIcon: LucideIcons.mapPin,
            suffix: IconButton(
              tooltip: strings.useGpsTooltip,
              onPressed: _fillGpsLocation,
              icon: Icon(LucideIcons.mapPin, size: 18, color: colors.primary),
            ),
          ),
          const SizedBox(height: AppSpacing.s16),
          Text(
            strings.householdsField,
            style: context.appText.bodyMedium?.copyWith(
              color: colors.textPrimary,
              fontWeight: FontWeight.w600,
              fontSize: 13,
            ),
          ),
          const SizedBox(height: AppSpacing.s8),
          TextField(
            controller: _affectedController,
            keyboardType: TextInputType.text,
            textInputAction: TextInputAction.next,
            decoration: const InputDecoration(
              hintText: 'e.g. 20 households, 3 persons, Complete colony, Complete school',
              prefixIcon: Icon(LucideIcons.users, size: 18),
            ),
          ),
          const SizedBox(height: AppSpacing.s16),
          Text(
            strings.urgencyField,
            style: context.appText.bodyMedium?.copyWith(
              color: colors.textPrimary,
              fontWeight: FontWeight.w600,
              fontSize: 13,
            ),
          ),
          const SizedBox(height: AppSpacing.s8),
          Row(
            children: [
              DraftUrgency.low,
              DraftUrgency.medium,
              DraftUrgency.high,
            ].map((u) {
              final active = _selectedUrgency == u;
              final label = switch (u) {
                DraftUrgency.low => strings.urgencyLow,
                DraftUrgency.medium => strings.urgencyMedium,
                DraftUrgency.high => strings.urgencyHigh,
                DraftUrgency.critical => strings.urgencyCritical,
              };
              return Expanded(
                child: Padding(
                  padding: EdgeInsets.only(
                    right: u == DraftUrgency.high ? 0 : AppSpacing.s8,
                  ),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    onTap: () => setState(() => _selectedUrgency = u),
                    child: Container(
                      constraints: const BoxConstraints(minHeight: 44),
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: active
                            ? (u == DraftUrgency.high
                                ? colors.dangerBg
                                : colors.primaryLight)
                            : colors.surfaceAlt,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(
                          color: active
                              ? (u == DraftUrgency.high
                                  ? colors.danger
                                  : colors.primary)
                              : colors.border,
                        ),
                      ),
                      child: Text(
                        label,
                        style: context.appText.bodyMedium?.copyWith(
                          fontWeight:
                              active ? FontWeight.w600 : FontWeight.w500,
                          color: active
                              ? (u == DraftUrgency.high
                                  ? colors.danger
                                  : colors.primary)
                              : colors.textSecondary,
                        ),
                      ),
                    ),
                  ),
                ),
              );
            }).toList(growable: false),
          ),
          const SizedBox(height: AppSpacing.s16),
          Row(
            children: [
              Expanded(
                child: Text(
                  strings.descriptionField,
                  style: context.appText.bodyMedium?.copyWith(
                    color: colors.textPrimary,
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                ),
              ),
              TextButton.icon(
                onPressed: chatState.isModifying ? null : _runAiPolish,
                icon:
                    Icon(LucideIcons.sparkles, size: 16, color: colors.primary),
                label: Text(
                  strings.aiPolishButton,
                  style: context.appText.labelSmall?.copyWith(
                    color: colors.primary,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.s4),
          AppTextField(
            controller: _descriptionController,
            errorText: _descriptionError,
            minLines: 3,
            maxLines: 5,
          ),
          const SizedBox(height: AppSpacing.s16),
          AppTextField(
            controller: _wardController,
            label: strings.wardField,
          ),
        ],
      ),
    );
  }

  Widget _buildEvidenceSection(
    AppColors colors,
    AppStrings strings,
    ChatState chatState,
    GrievanceDraft? draft,
  ) {
    final baseUrl = ref.watch(apiBaseUrlProvider);
    final photos = draft?.attachments ??
        (_stagedPhoto != null
            ? <DraftAttachment>[
                DraftAttachment(
                  attId: 'STAGED',
                  filename: _stagedPhoto!.filename,
                  localBytes: _stagedPhoto!.bytes,
                  assetPath: _stagedPhoto!.assetPath,
                  sizeBytes: _stagedPhoto!.bytes.length,
                ),
              ]
            : const <DraftAttachment>[]);
    final activeIdx =
        photos.isEmpty ? 0 : _selectedPhotoIdx.clamp(0, photos.length - 1);
    final activePhoto = photos.isEmpty ? null : photos[activeIdx];

    return Container(
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: colors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(LucideIcons.images, size: 18, color: colors.primary),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Text(
                  strings.addEvidenceSection,
                  style: context.appText.titleMedium,
                ),
              ),
              if (chatState.isUploadingPhoto)
                const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.s12),
          Row(
            children: [
              _CaptureSourceTile(
                icon: LucideIcons.camera,
                label: strings.cameraSource,
                onTap: () => _pickAndUploadImage(ImageSource.camera),
              ),
              const SizedBox(width: AppSpacing.s8),
              _CaptureSourceTile(
                icon: LucideIcons.image,
                label: strings.gallerySource,
                onTap: () => _pickAndUploadImage(ImageSource.gallery),
              ),
              const SizedBox(width: AppSpacing.s8),
              _CaptureSourceTile(
                icon: LucideIcons.mapPin,
                label: strings.gpsSource,
                onTap: _fillGpsLocation,
              ),
            ],
          ),
          if (photos.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s16),
            SizedBox(
              height: 88,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: photos.length,
                separatorBuilder: (_, __) =>
                    const SizedBox(width: AppSpacing.s8),
                itemBuilder: (ctx, i) {
                  final att = photos[i];
                  final selected = i == activeIdx;
                  return GestureDetector(
                    onTap: () => setState(() => _selectedPhotoIdx = i),
                    child: Container(
                      width: 92,
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(
                          color: selected ? colors.primary : colors.border,
                          width: selected ? 2 : 1,
                        ),
                      ),
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(AppRadius.md - 2),
                        child: Stack(
                          fit: StackFit.expand,
                          children: [
                            _buildPhotoImage(att, baseUrl, colors),
                            Positioned(
                              bottom: 0,
                              left: 0,
                              right: 0,
                              child: Container(
                                color:
                                    colors.textPrimary.withValues(alpha: 0.7),
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 4,
                                  vertical: 2,
                                ),
                                child: Text(
                                  att.formattedSize,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.appText.labelSmall?.copyWith(
                                    color: colors.surface,
                                    fontSize: 10,
                                  ),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
            if (activePhoto != null && draft != null) ...[
              const SizedBox(height: AppSpacing.s12),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _ImageActionBtn(
                    icon: LucideIcons.crop,
                    label: strings.imageCrop,
                    active: activePhoto.cropped,
                    onTap: () {
                      ref.read(chatProvider.notifier).updateAttachmentMetadata(
                            draft.draftId,
                            activePhoto.copyWith(cropped: !activePhoto.cropped),
                          );
                    },
                  ),
                  _ImageActionBtn(
                    icon: LucideIcons.slidersHorizontal,
                    label: strings.imageEnhance,
                    active: activePhoto.enhanced,
                    onTap: () {
                      ref.read(chatProvider.notifier).updateAttachmentMetadata(
                            draft.draftId,
                            activePhoto.copyWith(
                                enhanced: !activePhoto.enhanced),
                          );
                    },
                  ),
                  _ImageActionBtn(
                    icon: LucideIcons.rotateCw,
                    label: strings.imageRotate,
                    active: activePhoto.rotationDeg != 0,
                    onTap: () {
                      ref.read(chatProvider.notifier).updateAttachmentMetadata(
                            draft.draftId,
                            activePhoto.copyWith(
                              rotationDeg: (activePhoto.rotationDeg + 90) % 360,
                            ),
                          );
                    },
                  ),
                  _ImageActionBtn(
                    icon: LucideIcons.minimize2,
                    label: strings.imageCompress,
                    active: activePhoto.compressed,
                    onTap: () {
                      ref.read(chatProvider.notifier).updateAttachmentMetadata(
                            draft.draftId,
                            activePhoto.copyWith(compressed: true),
                          );
                    },
                  ),
                  _ImageActionBtn(
                    icon: LucideIcons.trash2,
                    label: strings.imageRemove,
                    danger: true,
                    onTap: () {
                      ref.read(chatProvider.notifier).removeAttachment(
                            draft.draftId,
                            activePhoto.attId,
                          );
                      setState(() => _selectedPhotoIdx = 0);
                    },
                  ),
                ],
              ),
              if (activePhoto.aiObservation != null &&
                  activePhoto.aiObservation!.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.s12),
                AiDraftDisclaimerPill(
                  label: activePhoto.aiObservation!,
                  confidence: activePhoto.aiConfidence,
                  confidenceLabel: strings.aiConfidenceLabel,
                ),
              ],
            ] else if (activePhoto != null && _stagedPhoto != null) ...[
              const SizedBox(height: AppSpacing.s8),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton.icon(
                  onPressed: () => setState(() => _stagedPhoto = null),
                  icon:
                      Icon(LucideIcons.trash2, size: 14, color: colors.danger),
                  label: Text(
                    strings.imageRemove,
                    style: context.appText.labelSmall
                        ?.copyWith(color: colors.danger),
                  ),
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.s8),
            Text(
              strings.exifStrippedNote,
              style: context.appText.bodySmall,
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildDiffAndHistory(
    AppColors colors,
    AppStrings strings,
    GrievanceDraft draft,
  ) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: colors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (draft.changedFields.isNotEmpty) ...[
            Text(strings.modifiedFieldsTitle,
                style: context.appText.titleMedium),
            const SizedBox(height: AppSpacing.s8),
            ...draft.changedFields.map((field) {
              final prev = draft.previousValues[field];
              final curr = switch (field) {
                'location' => draft.location,
                'urgency' => draft.urgency.apiValue,
                'category' => draft.category,
                'description' => draft.description,
                'photos' => '${draft.attachments.length} photos',
                _ => 'Updated',
              };
              return Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.s8),
                child: Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.s8,
                        vertical: AppSpacing.s4,
                      ),
                      decoration: BoxDecoration(
                        color: colors.warningBg,
                        borderRadius: BorderRadius.circular(AppRadius.sm),
                      ),
                      child: Text(
                        field,
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.warning,
                        ),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.s8),
                    Expanded(
                      child: Text(
                        prev != null && prev.isNotEmpty
                            ? '$prev -> $curr'
                            : curr,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.bodySmall?.copyWith(
                          color: colors.textPrimary,
                        ),
                      ),
                    ),
                  ],
                ),
              );
            }),
            const SizedBox(height: AppSpacing.s12),
            Divider(height: 1, color: colors.border),
            const SizedBox(height: AppSpacing.s12),
          ],
          Row(
            children: [
              Icon(LucideIcons.history, size: 16, color: colors.primary),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Text(
                  strings.draftVersionHistoryTitle,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.titleMedium,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.s12),
          ...draft.versions.map((v) {
            final isLatest = v.version == draft.version;
            return Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.s8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 28,
                    height: 28,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color:
                          isLatest ? colors.primaryStrong : colors.surfaceAlt,
                      shape: BoxShape.circle,
                    ),
                    child: Text(
                      'v${v.version}',
                      style: context.appText.labelSmall?.copyWith(
                        color:
                            isLatest ? colors.onPrimary : colors.textSecondary,
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.s12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          v.summary,
                          style: context.appText.bodyMedium?.copyWith(
                            color: colors.textPrimary,
                            fontWeight:
                                isLatest ? FontWeight.w600 : FontWeight.w400,
                          ),
                        ),
                        Text(
                          v.changeSource,
                          style: context.appText.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }

  Widget _buildPhotoImage(
    DraftAttachment att,
    String baseUrl,
    AppColors colors,
  ) {
    Widget img;
    if (att.localBytes != null) {
      img = Image.memory(att.localBytes!, fit: BoxFit.cover);
    } else if (att.assetPath != null) {
      img = Image.asset(att.assetPath!, fit: BoxFit.cover);
    } else if (att.fileUri.isNotEmpty) {
      img = Image.network(
        ApiConfig.resolveMediaUrl(baseUrl, att.fileUri),
        fit: BoxFit.cover,
        errorBuilder: (_, __, ___) =>
            Icon(LucideIcons.image, color: colors.textSecondary),
      );
    } else {
      img = Icon(LucideIcons.image, color: colors.textSecondary);
    }
    if (att.rotationDeg != 0) {
      img = RotatedBox(quarterTurns: (att.rotationDeg ~/ 90) % 4, child: img);
    }
    return img;
  }
}

class _ModeToggleBar extends StatelessWidget {
  const _ModeToggleBar({
    required this.selected,
    required this.chatLabel,
    required this.manualLabel,
    required this.onChanged,
  });

  final ModifyDraftMode selected;
  final String chatLabel;
  final String manualLabel;
  final ValueChanged<ModifyDraftMode> onChanged;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s4),
      decoration: BoxDecoration(
        color: colors.surfaceAlt,
        borderRadius: BorderRadius.circular(AppRadius.full),
      ),
      child: Row(
        children: [
          _ModeTab(
            icon: LucideIcons.mic,
            label: chatLabel,
            active: selected == ModifyDraftMode.chat,
            onTap: () => onChanged(ModifyDraftMode.chat),
          ),
          _ModeTab(
            icon: LucideIcons.pencil,
            label: manualLabel,
            active: selected == ModifyDraftMode.manual,
            onTap: () => onChanged(ModifyDraftMode.manual),
          ),
        ],
      ),
    );
  }
}

class _ModeTab extends StatelessWidget {
  const _ModeTab({
    required this.icon,
    required this.label,
    required this.active,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.sm),
        onTap: onTap,
        child: AnimatedContainer(
          duration: AppMotion.fast,
          constraints: const BoxConstraints(minHeight: 42),
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s8),
          decoration: BoxDecoration(
            color: active ? colors.emphasis : Colors.transparent,
            borderRadius: BorderRadius.circular(AppRadius.full),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                icon,
                size: 16,
                color: active ? HealthOsTokens.onDark : colors.textSecondary,
              ),
              const SizedBox(width: AppSpacing.s8),
              Flexible(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.bodyMedium?.copyWith(
                    fontSize: 13,
                    fontWeight: active ? FontWeight.w500 : FontWeight.w400,
                    color:
                        active ? HealthOsTokens.onDark : colors.textSecondary,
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

class _CaptureSourceTile extends StatelessWidget {
  const _CaptureSourceTile({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.md),
        onTap: onTap,
        child: Container(
          constraints: const BoxConstraints(minHeight: 72),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.s4,
            vertical: AppSpacing.s8,
          ),
          decoration: BoxDecoration(
            color: colors.surfaceAlt,
            borderRadius: BorderRadius.circular(AppRadius.md),
            border: Border.all(color: colors.border),
          ),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 18, color: colors.primary),
              const SizedBox(height: AppSpacing.s4),
              Text(
                label,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: context.appText.labelSmall?.copyWith(
                  color: colors.textPrimary,
                  fontSize: 10.5,
                  height: 1.15,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ImageActionBtn extends StatelessWidget {
  const _ImageActionBtn({
    required this.icon,
    required this.label,
    required this.onTap,
    this.active = false,
    this.danger = false,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool active;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final fg = danger
        ? colors.danger
        : active
            ? colors.primary
            : colors.textSecondary;

    return InkWell(
      borderRadius: BorderRadius.circular(AppRadius.sm),
      onTap: onTap,
      child: Container(
        constraints: const BoxConstraints(minWidth: 52, minHeight: 48),
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.s8,
          vertical: AppSpacing.s4,
        ),
        decoration: BoxDecoration(
          color: active ? colors.primaryLight : Colors.transparent,
          borderRadius: BorderRadius.circular(AppRadius.sm),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: fg),
            const SizedBox(height: 2),
            Text(
              label,
              style: context.appText.labelSmall?.copyWith(
                color: fg,
                fontSize: 10,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
