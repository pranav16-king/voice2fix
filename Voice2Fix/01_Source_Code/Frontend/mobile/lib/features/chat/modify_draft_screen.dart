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

  String? _selectedCategoryId;
  late String _selectedCategory;
  String _selectedSubcategory = '';
  late DraftUrgency _selectedUrgency;
  int _selectedPhotoIdx = 0;
  bool _syncedControllers = false;
  bool _isPickingImage = false;
  bool _isSubmittingLocal = false;
  bool _allowPop = false;
  String? _localFeedback;
  String? _locationError;
  String? _affectedError;
  String? _descriptionError;
  final List<PickedEvidenceImage> _stagedPhotos = <PickedEvidenceImage>[];

  String _initialSnapshot = '';

  static const int _maxLocationLen = 255;
  static const int _maxDescriptionLen = 1500;
  static const int _maxAffectedLen = 120;
  static const int _maxWardLen = 120;
  static const int _maxPhotos = 3;

  static final RegExp _devanagariDigitRe = RegExp(r'[०-९]');
  static final RegExp _negativeNumberRe = RegExp(r'(?:^|\s)-\s*\d');
  static final RegExp _bareNumberRe = RegExp(r'^[+-]?\d+(?:\.\d+)?$');
  static final RegExp _zeroWithUnitRe = RegExp(
    r'^0+(?:\.0+)?\s*(?:people|person|households?|families?|family|villagers?|students?|व्यक्ती|घरे|कुटुंबे|लोग|परिवार)?$',
    caseSensitive: false,
  );
  static final RegExp _nonNumericBadTokenRe =
      RegExp(r'\b(?:nan|inf|infinity)\b', caseSensitive: false);

  static String _normalizeDigits(String raw) => raw.replaceAllMapped(
        _devanagariDigitRe,
        (m) => String.fromCharCode(m[0]!.codeUnitAt(0) - 0x0966 + 0x30),
      );

  /// Validates manual "People Affected" input while preserving EN/HI/MR descriptive text.
  static String? validateAffectedInput(String raw) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return null;
    if (trimmed.length > _maxAffectedLen) {
      return 'Must be $_maxAffectedLen characters or fewer.';
    }
    final normalized = _normalizeDigits(trimmed);
    if (_nonNumericBadTokenRe.hasMatch(normalized)) {
      return 'Enter a valid positive number or description.';
    }
    if (_negativeNumberRe.hasMatch(normalized)) {
      return 'Affected count cannot be negative.';
    }
    if (_zeroWithUnitRe.hasMatch(normalized)) {
      return 'Enter a count greater than 0 or leave blank.';
    }
    if (_bareNumberRe.hasMatch(normalized)) {
      if (normalized.contains('.')) {
        return 'Enter a whole number (e.g., 20).';
      }
      final parsed = int.tryParse(normalized);
      if (parsed == null || parsed <= 0) {
        return 'Enter a whole number greater than 0.';
      }
    }
    return null;
  }

  bool get _isNewManual =>
      widget.draftId == null || widget.draftId!.trim().isEmpty;

  String _currentSnapshot() => [
        _selectedCategoryId ?? '',
        _selectedCategory.trim(),
        _selectedSubcategory.trim(),
        _selectedUrgency.apiValue,
        _locationController.text.trim(),
        _wardController.text.trim(),
        _affectedController.text.trim(),
        _descriptionController.text.trim(),
        _stagedPhotos.length.toString(),
      ].join('\u0000');

  bool get _hasUnsavedChanges =>
      !_allowPop && _currentSnapshot() != _initialSnapshot;

  GrievanceDraft? _matchingDraft(ChatState chatState) {
    if (_isNewManual) return null;
    if (chatState.activeDraft?.draftId == widget.draftId) {
      return chatState.activeDraft;
    }
    return widget.initialDraft;
  }

  @override
  void initState() {
    super.initState();
    _mode = _isNewManual ? ModifyDraftMode.manual : widget.initialMode;
    final active = ref.read(chatProvider).activeDraft;
    final draft = _isNewManual
        ? null
        : (active?.draftId == widget.draftId ? active : widget.initialDraft);
    _initFromDraft(draft);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        unawaited(ref.read(chatProvider.notifier).loadCategories());
      }
    });
  }

  void _initFromDraft(GrievanceDraft? draft) {
    if (draft == null) {
      _selectedCategoryId = null;
      _selectedCategory = '';
      _selectedSubcategory = '';
      _selectedUrgency = DraftUrgency.medium;
      _initialSnapshot = _currentSnapshot();
      return;
    }
    final rawCatId = (draft.categoryId ?? '').trim();
    _selectedCategoryId =
        (rawCatId.isNotEmpty && rawCatId != 'UNMAPPED') ? rawCatId : null;
    _selectedCategory = draft.category;
    _selectedSubcategory = draft.subcategory;
    _selectedUrgency = draft.urgency;
    _locationController.text = draft.location;
    _wardController.text = draft.ward;
    _affectedController.text = draft.affectedHouseholds.isNotEmpty
        ? draft.affectedHouseholds
        : draft.affectedPeopleDisplay;
    _descriptionController.text = draft.description;
    _missingController.text = draft.missingDetails.join(', ');
    _syncedControllers = true;
    _initialSnapshot = _currentSnapshot();
  }

  Future<bool> _confirmDiscardIfDirty() async {
    if (!_hasUnsavedChanges || _isSubmittingLocal || ref.read(chatProvider).isModifying) {
      return !(_isSubmittingLocal || ref.read(chatProvider).isModifying);
    }
    final discard = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Discard unsaved edits?'),
        content: const Text(
          'Your manual changes have not been saved yet. Go back and discard them?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Keep editing'),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Discard'),
          ),
        ],
      ),
    );
    return discard == true;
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
    if (_isNewManual || ref.read(chatProvider).isModifying) return;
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
      if (updated != null && updated.draftId == draftId) {
        if (updated.location != _locationController.text.trim()) {
          _selectedLocation = null;
        }
        _locationController.text = updated.location;
        _wardController.text = updated.ward;
        _affectedController.text = updated.affectedHouseholds.isNotEmpty
            ? updated.affectedHouseholds
            : updated.affectedPeopleDisplay;
        _descriptionController.text = updated.description;
        _missingController.text = updated.missingDetails.join(', ');
        _selectedUrgency = updated.urgency;
        _selectedCategory = updated.category;
        _selectedSubcategory = updated.subcategory;
        final rawCatId = (updated.categoryId ?? '').trim();
        _selectedCategoryId =
            (rawCatId.isNotEmpty && rawCatId != 'UNMAPPED') ? rawCatId : null;
        _initialSnapshot = _currentSnapshot();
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

  Future<bool> _showPolishCompareSheet({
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
        _descriptionError = null;
      });
      return true;
    }
    return false;
  }

  String? _resolveCategoryIdForSubmit(
    List<CategoryOption> cats,
    GrievanceDraft? draft,
  ) {
    final cat = _selectedCategory.trim();
    final sub = _selectedSubcategory.trim();
    if (cat.isEmpty) return null;
    if (sub.isNotEmpty) {
      for (final c in cats) {
        if (c.category == cat && c.subcategory == sub) {
          return c.categoryId.isNotEmpty ? c.categoryId : null;
        }
      }
      if (draft != null &&
          draft.category == cat &&
          draft.subcategory == sub &&
          (draft.categoryId ?? '').isNotEmpty &&
          draft.categoryId != 'UNMAPPED') {
        return draft.categoryId;
      }
      return null;
    }
    if (_selectedCategoryId != null && _selectedCategoryId!.isNotEmpty) {
      for (final c in cats) {
        if (c.categoryId == _selectedCategoryId && c.category == cat) {
          return c.categoryId;
        }
      }
    }
    return null;
  }

  Future<void> _saveManualChanges({bool popAfter = true}) async {
    if (_isSubmittingLocal || ref.read(chatProvider).isModifying) return;
    final strings = ref.read(stringsProvider);
    final lang = ref.read(localeProvider).code;
    final loc = _locationController.text.trim();
    final desc = _descriptionController.text.trim();
    final ward = _wardController.text.trim();
    final affected = _affectedController.text.trim();

    final locErr = loc.isEmpty
        ? strings.locationField
        : (loc.length > _maxLocationLen
            ? 'Location must be $_maxLocationLen characters or fewer.'
            : null);
    final descErr = desc.isEmpty
        ? strings.descriptionField
        : (desc.length > _maxDescriptionLen
            ? 'Description must be $_maxDescriptionLen characters or fewer.'
            : null);
    final affErr = validateAffectedInput(affected);
    final wardErr = ward.length > _maxWardLen
        ? 'Ward / landmark must be $_maxWardLen characters or fewer.'
        : null;

    if (locErr != null || descErr != null || affErr != null || wardErr != null) {
      setState(() {
        _locationError = locErr;
        _descriptionError = descErr;
        _affectedError = affErr;
        _localFeedback = wardErr;
      });
      return;
    }
    setState(() {
      _descriptionError = null;
      _locationError = null;
      _affectedError = null;
      _localFeedback = null;
      _isSubmittingLocal = true;
    });

    try {
      final chatState = ref.read(chatProvider);
      final cats = chatState.categories;
      final existingDraft = _matchingDraft(chatState);
      final chosenCategoryId = _resolveCategoryIdForSubmit(cats, existingDraft);

      if (_isNewManual) {
        final res = await ref.read(chatProvider.notifier).createDraftManually(
              categoryId: chosenCategoryId,
              category: _selectedCategory.trim(),
              subcategory: _selectedSubcategory.trim().isNotEmpty
                  ? _selectedSubcategory.trim()
                  : null,
              location: loc,
              selectedLocation: _selectedLocation,
              ward: ward,
              affectedScope: affected,
              urgency: _selectedUrgency,
              description: desc,
              pendingPhotos: List<PickedEvidenceImage>.unmodifiable(
                _stagedPhotos,
              ),
            );
        if (!mounted) return;
        if (!res.ok) {
          setState(() => _localFeedback = res.error ?? strings.errUnexpected);
          return;
        }
        final createdId = res.draft?.draftId ?? '';
        if (res.polish != null && createdId.isNotEmpty) {
          final usedImproved = await _showPolishCompareSheet(
            yours: desc,
            polish: res.polish!,
            strings: strings,
          );
          if (usedImproved && mounted) {
            final applied =
                await ref.read(chatProvider.notifier).polishDraftText(
                      createdId,
                      text: res.polish!.improved,
                      language: lang,
                      apply: true,
                    );
            if (!mounted) return;
            if (applied.result == null && applied.error != null) {
              ScaffoldMessenger.of(context)
                  .showSnackBar(SnackBar(content: Text(applied.error!)));
            }
          }
        }
        if (res.error != null && mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(res.error!)));
        }
        if (mounted && popAfter) {
          _allowPop = true;
          Navigator.of(context).pop();
        }
        return;
      }

      final res = await ref.read(chatProvider.notifier).updateDraftManually(
            widget.draftId!,
            categoryId: chosenCategoryId,
            category: _selectedCategory.trim(),
            subcategory: _selectedSubcategory.trim().isNotEmpty
                ? _selectedSubcategory.trim()
                : null,
            location: loc,
            selectedLocation: _selectedLocation,
            ward: ward,
            affectedScope: affected,
            urgency: _selectedUrgency,
            description: desc,
          );
      if (!mounted) return;

      if (!res.ok) {
        setState(() => _localFeedback = res.error ?? strings.errUnexpected);
        return;
      }

      if (res.polish != null) {
        final usedImproved = await _showPolishCompareSheet(
          yours: desc,
          polish: res.polish!,
          strings: strings,
        );
        if (usedImproved && mounted) {
          final applied = await ref.read(chatProvider.notifier).polishDraftText(
                widget.draftId!,
                text: res.polish!.improved,
                language: lang,
                apply: true,
              );
          if (!mounted) return;
          if (applied.result == null && applied.error != null) {
            setState(() => _localFeedback = applied.error);
            return;
          }
        }
      }

      if (mounted && popAfter) {
        _allowPop = true;
        Navigator.of(context).pop();
      }
    } finally {
      if (mounted) {
        setState(() => _isSubmittingLocal = false);
      }
    }
  }

  Future<void> _pickAndUploadImage(ImageSource source) async {
    if (_isPickingImage ||
        ref.read(chatProvider).isUploadingPhoto ||
        ref.read(chatProvider).isModifying) {
      return;
    }
    final draft = _matchingDraft(ref.read(chatProvider));
    final currentCount =
        _isNewManual ? _stagedPhotos.length : (draft?.attachments.length ?? 0);
    if (currentCount >= _maxPhotos) {
      setState(() => _localFeedback = 'Maximum $_maxPhotos photos per draft.');
      return;
    }

    _isPickingImage = true;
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
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _localFeedback =
            'Unable to read the selected image. Please try another photo.';
      });
      return;
    } finally {
      _isPickingImage = false;
    }
    if (picked == null || !mounted) return;
    if (_isNewManual) {
      setState(() {
        if (_stagedPhotos.length < _maxPhotos) {
          _stagedPhotos.add(picked!);
          _selectedPhotoIdx = _stagedPhotos.length - 1;
          _localFeedback = null;
        }
      });
      return;
    }
    final ok = await ref
        .read(chatProvider.notifier)
        .attachEvidenceImage(widget.draftId!, picked);
    if (!mounted) return;
    if (!ok) {
      setState(() {
        _localFeedback = ref.read(chatProvider).errorBanner ??
            'Unable to upload evidence photo.';
      });
    } else {
      setState(() => _localFeedback = null);
    }
  }

  DraftLocation? _selectedLocation;
  Future<void> _fillGpsLocation() async {
    if (ref.read(chatProvider).isModifying || _isSubmittingLocal) return;
    final draft = _matchingDraft(ref.read(chatProvider));
    final currentText = _locationController.text.trim();
    final initialTaluka = _selectedLocation?.label == currentText
        ? _selectedLocation!.taluka
        : (draft != null && draft.location == currentText
            ? draft.broadLocationTaluka
            : '');
    final initialLocality = _selectedLocation?.label == currentText
        ? _selectedLocation!.locality
        : (draft != null &&
                draft.location == currentText &&
                draft.broadLocationLocality.isNotEmpty
            ? draft.broadLocationLocality
            : currentText);
    final selected = await chooseDraftLocation(
      context,
      ref.read(stringsProvider),
      ref.read(voiceHardwareServiceProvider),
      taluka: initialTaluka,
      locality: initialLocality,
    );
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
    final draft = _matchingDraft(chatState);

    if (!_syncedControllers && draft != null) {
      _initFromDraft(draft);
    }

    final categoriesList = <String>{
      for (final c in chatState.categories)
        if (c.category.isNotEmpty) c.category,
      if (_selectedCategory.isNotEmpty) _selectedCategory,
    }.toList(growable: false);

    final subcategoriesList = <String>{
      for (final c in chatState.categories)
        if (c.category == _selectedCategory && c.subcategory.isNotEmpty)
          c.subcategory,
      if (_selectedSubcategory.isNotEmpty) _selectedSubcategory,
    }.toList(growable: false);

    final isBusy = chatState.isModifying || _isSubmittingLocal;

    return PopScope(
      canPop: _allowPop || (!_hasUnsavedChanges && !isBusy),
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        final shouldDiscard = await _confirmDiscardIfDirty();
        if (shouldDiscard && mounted && context.mounted) {
          setState(() => _allowPop = true);
          Navigator.of(context).pop();
        }
      },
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
                  onPressed: isBusy
                      ? null
                      : () => unawaited(Navigator.of(context).maybePop()),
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
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: const EdgeInsets.fromLTRB(
                  AppSpacing.s20, AppSpacing.s20, AppSpacing.s20, 88),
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
                        IgnorePointer(
                          ignoring: isBusy,
                          child: _ModeToggleBar(
                            selected: _mode,
                            chatLabel: strings.modifyViaChat,
                            manualLabel: strings.editManually,
                            onChanged: (next) => setState(() => _mode = next),
                          ),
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
                        _buildChatModifySection(
                            colors, strings, chatState, draft)
                      else
                        _buildManualEditSection(
                          colors,
                          strings,
                          chatState,
                          categoriesList,
                          subcategoriesList,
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
                        isLoading: isBusy,
                        onPressed:
                            _mode == ModifyDraftMode.manual || _isNewManual
                                ? () => _saveManualChanges(popAfter: true)
                                : () => unawaited(
                                    Navigator.of(context).maybePop()),
                      ),
                      const SizedBox(height: AppSpacing.s8),
                      SecondaryButton(
                        label: strings.continueEditingButton,
                        onPressed: isBusy
                            ? null
                            : () =>
                                unawaited(Navigator.of(context).maybePop()),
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
                    onPressed: chatState.isModifying
                        ? null
                        : () => _submitPatchInstruction(
                            'Change location to Gate 4'),
                  ),
                  ActionChip(
                    label: Text(
                      strings.urgencyHigh,
                      style: context.appText.bodySmall,
                    ),
                    onPressed: chatState.isModifying
                        ? null
                        : () =>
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
            onRemovePhoto: (id) async {
              final ok = await ref
                  .read(chatProvider.notifier)
                  .removeAttachment(draft.draftId, id);
              if (!ok && mounted) {
                setState(() {
                  _localFeedback = ref.read(chatProvider).errorBanner ??
                      'Unable to remove photo.';
                });
              }
            },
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
    List<String> subcategoriesList,
  ) {
    final safeCategory = categoriesList.contains(_selectedCategory)
        ? _selectedCategory
        : null;
    final safeSubcategory = subcategoriesList.contains(_selectedSubcategory)
        ? _selectedSubcategory
        : null;
    final dropdownDecoration = InputDecoration(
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
    );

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
          if (chatState.isLoadingCategories && categoriesList.isEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            const LinearProgressIndicator(),
          ] else if (categoriesList.isEmpty) ...[
            Text(
              chatState.categoriesError ??
                  'No categories are available right now. You can retry or continue with an unclassified draft.',
              style: context.appText.bodySmall
                  ?.copyWith(color: colors.textSecondary),
            ),
            TextButton.icon(
              onPressed: chatState.isLoadingCategories
                  ? null
                  : () => ref.read(chatProvider.notifier).loadCategories(),
              icon: const Icon(LucideIcons.refreshCw, size: 16),
              label: const Text('Retry category load'),
            ),
          ] else if (chatState.categoriesError != null) ...[
            Text(
              chatState.categoriesError!,
              style: context.appText.bodySmall?.copyWith(color: colors.warning),
            ),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: chatState.isLoadingCategories
                    ? null
                    : () => ref.read(chatProvider.notifier).loadCategories(),
                icon: const Icon(LucideIcons.refreshCw, size: 14),
                label: const Text('Retry category load'),
              ),
            ),
          ],
          const SizedBox(height: AppSpacing.s8),
          DropdownButtonFormField<String>(
            key: ValueKey('cat_${safeCategory ?? ''}_${categoriesList.length}'),
            isExpanded: true,
            initialValue: safeCategory,
            hint: const Text('Select an available category'),
            decoration: dropdownDecoration,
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
                    if (val == null || val == _selectedCategory) return;
                    setState(() {
                      _selectedCategory = val;
                      _selectedSubcategory = '';
                      _selectedCategoryId = null;
                    });
                  },
          ),
          if (_selectedCategory.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s16),
            Text(
              strings.subcategoryField,
              style: context.appText.bodyMedium?.copyWith(
                color: colors.textPrimary,
                fontWeight: FontWeight.w600,
                fontSize: 13,
              ),
            ),
            const SizedBox(height: AppSpacing.s8),
            DropdownButtonFormField<String>(
              key: ValueKey(
                'sub_${_selectedCategory}_${safeSubcategory ?? ''}_${subcategoriesList.length}',
              ),
              isExpanded: true,
              initialValue: safeSubcategory,
              hint: const Text('Select a subcategory (optional)'),
              decoration: dropdownDecoration,
              items: subcategoriesList
                  .map(
                    (s) => DropdownMenuItem<String>(
                      value: s,
                      child: Text(s, overflow: TextOverflow.ellipsis),
                    ),
                  )
                  .toList(growable: false),
              onChanged: subcategoriesList.isEmpty
                  ? null
                  : (val) {
                      if (val == null) return;
                      String? matchedId;
                      for (final c in chatState.categories) {
                        if (c.category == _selectedCategory &&
                            c.subcategory == val &&
                            c.categoryId.isNotEmpty) {
                          matchedId = c.categoryId;
                          break;
                        }
                      }
                      setState(() {
                        _selectedSubcategory = val;
                        _selectedCategoryId = matchedId;
                      });
                    },
            ),
          ],
          const SizedBox(height: AppSpacing.s16),
          AppTextField(
            controller: _locationController,
            label: strings.locationField,
            errorText: _locationError,
            prefixIcon: LucideIcons.mapPin,
            onChanged: (value) {
              if (_selectedLocation != null &&
                  _selectedLocation!.label != value.trim()) {
                _selectedLocation = null;
              }
              if (_locationError != null) {
                setState(() => _locationError = null);
              }
            },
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
            onChanged: (_) {
              if (_affectedError != null) {
                setState(() => _affectedError = null);
              }
            },
            decoration: InputDecoration(
              hintText:
                  'e.g. 20 households, 3 persons, Complete colony, Complete school',
              errorText: _affectedError,
              prefixIcon: const Icon(LucideIcons.users, size: 18),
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
              DraftUrgency.critical,
            ].map((u) {
              final active = _selectedUrgency == u;
              final isSevere =
                  u == DraftUrgency.high || u == DraftUrgency.critical;
              final label = switch (u) {
                DraftUrgency.low => strings.urgencyLow,
                DraftUrgency.medium => strings.urgencyMedium,
                DraftUrgency.high => strings.urgencyHigh,
                DraftUrgency.critical => strings.urgencyCritical,
              };
              return Expanded(
                child: Padding(
                  padding: EdgeInsets.only(
                    right: u == DraftUrgency.critical ? 0 : AppSpacing.s4,
                  ),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    onTap: () => setState(() => _selectedUrgency = u),
                    child: Container(
                      constraints: const BoxConstraints(minHeight: 44),
                      padding: const EdgeInsets.symmetric(horizontal: 4),
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: active
                            ? (isSevere ? colors.dangerBg : colors.primaryLight)
                            : colors.surfaceAlt,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(
                          color: active
                              ? (isSevere ? colors.danger : colors.primary)
                              : colors.border,
                        ),
                      ),
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        child: Text(
                          label,
                          maxLines: 1,
                          style: context.appText.bodyMedium?.copyWith(
                            fontSize: 12.5,
                            fontWeight:
                                active ? FontWeight.w600 : FontWeight.w500,
                            color: active
                                ? (isSevere ? colors.danger : colors.primary)
                                : colors.textSecondary,
                          ),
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
            hintText: 'Describe the issue in Marathi, Hindi, or English',
            errorText: _descriptionError,
            textInputAction: TextInputAction.newline,
            minLines: 3,
            maxLines: 5,
            onChanged: (_) {
              if (_descriptionError != null) {
                setState(() => _descriptionError = null);
              }
            },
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
        _stagedPhotos
            .asMap()
            .entries
            .map(
              (entry) => DraftAttachment(
                attId: 'STAGED-${entry.key}',
                filename: entry.value.filename,
                localBytes: entry.value.bytes,
                assetPath: entry.value.assetPath,
                sizeBytes: entry.value.bytes.length,
              ),
            )
            .toList(growable: false);
    final activeIdx =
        photos.isEmpty ? 0 : _selectedPhotoIdx.clamp(0, photos.length - 1);
    final activePhoto = photos.isEmpty ? null : photos[activeIdx];
    final canAddMore =
        photos.length < _maxPhotos && !chatState.isUploadingPhoto && !chatState.isModifying;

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
                  '${strings.addEvidenceSection} (${photos.length}/$_maxPhotos)',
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
                onTap: canAddMore
                    ? () => _pickAndUploadImage(ImageSource.camera)
                    : null,
              ),
              const SizedBox(width: AppSpacing.s8),
              _CaptureSourceTile(
                icon: LucideIcons.image,
                label: strings.gallerySource,
                onTap: canAddMore
                    ? () => _pickAndUploadImage(ImageSource.gallery)
                    : null,
              ),
              const SizedBox(width: AppSpacing.s8),
              _CaptureSourceTile(
                icon: LucideIcons.mapPin,
                label: strings.gpsSource,
                onTap: chatState.isModifying ? null : _fillGpsLocation,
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
                    onTap: () async {
                      final ok = await ref
                          .read(chatProvider.notifier)
                          .removeAttachment(
                            draft.draftId,
                            activePhoto.attId,
                          );
                      if (!mounted) return;
                      if (!ok) {
                        setState(() {
                          _localFeedback = ref.read(chatProvider).errorBanner ??
                              'Unable to remove photo.';
                        });
                      } else {
                        setState(() => _selectedPhotoIdx = 0);
                      }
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
            ] else if (activePhoto != null && _stagedPhotos.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.s8),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton.icon(
                  onPressed: () {
                    setState(() {
                      final idx =
                          activeIdx.clamp(0, _stagedPhotos.length - 1);
                      _stagedPhotos.removeAt(idx);
                      _selectedPhotoIdx = _stagedPhotos.isEmpty
                          ? 0
                          : (_selectedPhotoIdx.clamp(
                              0, _stagedPhotos.length - 1));
                    });
                  },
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
                'subcategory' => draft.subcategory,
                'ward' => draft.ward,
                'affected_scope' => draft.affectedScope.isNotEmpty
                    ? draft.affectedScope
                    : draft.affectedPeopleDisplay,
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
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final enabled = onTap != null;
    return Expanded(
      child: Opacity(
        opacity: enabled ? 1.0 : 0.45,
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
