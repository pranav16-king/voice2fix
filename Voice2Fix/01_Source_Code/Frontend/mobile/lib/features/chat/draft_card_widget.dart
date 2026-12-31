import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/config/api_config.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import 'chat_models.dart';

/// Structured AI Draft Card (`DRF-... v1/v2/v3`) with bilingual toggle,
/// highlighted changed fields, evidence photo strip, and Citizen Confirm gate.
class DraftCardWidget extends ConsumerStatefulWidget {
  const DraftCardWidget({
    super.key,
    required this.draft,
    required this.strings,
    this.showActions = true,
    this.isConfirming = false,
    this.onConfirm,
    this.onModify,
    this.onCancel,
    this.onAddPhoto,
    this.onContinueWithoutPhoto,
    this.onRemovePhoto,
    this.onTapMissingDetail,
    this.onEnterLocation,
    this.onUseCurrentLocation,
  });

  final GrievanceDraft draft;
  final AppStrings strings;
  final bool showActions;
  final bool isConfirming;
  final VoidCallback? onConfirm;
  final VoidCallback? onModify;
  final VoidCallback? onCancel;
  final VoidCallback? onAddPhoto;
  final VoidCallback? onContinueWithoutPhoto;
  final ValueChanged<String>? onRemovePhoto;
  final ValueChanged<String>? onTapMissingDetail;
  final VoidCallback? onEnterLocation;
  final VoidCallback? onUseCurrentLocation;

  @override
  ConsumerState<DraftCardWidget> createState() => _DraftCardWidgetState();
}

class _DraftCardWidgetState extends ConsumerState<DraftCardWidget> {
  bool _showEnglish = false;
  bool _expandedDescription = false;
  bool _showVersionHistory = false;

  ({Color bg, Color fg, IconData icon}) _priorityStyle(DraftUrgency? p) {
    switch (p) {
      case DraftUrgency.low:
        return (
          bg: const Color(0xFFDBEAFE),
          fg: const Color(0xFF1E40AF),
          icon: LucideIcons.info,
        );
      case DraftUrgency.medium:
        return (
          bg: const Color(0xFFFEF3C7),
          fg: const Color(0xFF92400E),
          icon: LucideIcons.clock3,
        );
      case DraftUrgency.high:
        return (
          bg: const Color(0xFFFFEDD5),
          fg: const Color(0xFFC2410C),
          icon: LucideIcons.triangleAlert,
        );
      case DraftUrgency.critical:
        return (
          bg: const Color(0xFFFEE2E2),
          fg: const Color(0xFFB91C1C),
          icon: LucideIcons.shieldAlert,
        );
      case null:
        return (
          bg: HealthOsTokens.chipNeutralBg,
          fg: HealthOsTokens.ink600,
          icon: LucideIcons.circleDot,
        );
    }
  }

  String _priorityBadgeLabel(
    DraftUrgency? p,
    AppStrings strings,
    String draftLang,
  ) {
    final prefix = strings.draftFieldText('Priority', draftLang);
    final value = switch (p) {
      DraftUrgency.low => strings.draftFieldText('Low', draftLang),
      DraftUrgency.medium => strings.draftFieldText('Medium', draftLang),
      DraftUrgency.high => strings.draftFieldText('High', draftLang),
      DraftUrgency.critical => strings.draftFieldText('Critical', draftLang),
      null => strings.draftFieldText('Pending Assessment', draftLang),
    };
    return '$prefix: $value';
  }

  String _draftLanguageLabel(String rawCode, AppStrings strings) {
    final code = rawCode.trim().toLowerCase();
    if (code.startsWith('mr')) return strings.languageDisplayName('mr');
    if (code.startsWith('hi')) return strings.languageDisplayName('hi');
    return strings.languageDisplayName('en');
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = widget.strings;
    final draft = widget.draft;
    final baseUrl = ref.watch(apiBaseUrlProvider);

    final hasBilingualDiff = draft.descriptionEn.trim().isNotEmpty &&
        draft.descriptionEn.trim() != draft.description.trim();
    final activeDescription = _showEnglish && hasBilingualDiff
        ? draft.descriptionEn
        : draft.description;

    final locationChanged = draft.changedFields.contains('location');
    final urgencyChanged = draft.changedFields.contains('urgency') ||
        draft.changedFields.contains('priority');
    final descChanged = draft.changedFields.contains('description');
    final categoryChanged = draft.changedFields.any(
      const {'category', 'department', 'category_id', 'subcategory'}.contains,
    );

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        boxShadow: AppShadows.shadow1,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Header: DRAFT ID + version + confirmed language badge + bilingual toggle
          Row(
            children: [
              Icon(LucideIcons.fileText, size: 18, color: colors.primary),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Wrap(
                  spacing: AppSpacing.s8,
                  runSpacing: AppSpacing.s4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      '${strings.draftLabel} ${draft.draftId}',
                      style: context.appText.titleMedium?.copyWith(
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.s8,
                        vertical: 2,
                      ),
                      decoration: BoxDecoration(
                        color: colors.primaryLight,
                        borderRadius: BorderRadius.circular(AppRadius.full),
                      ),
                      child: Text(
                        'v${draft.version}',
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.accentInk,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    Container(
                      key: const ValueKey('draft_language_badge'),
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.s8,
                        vertical: 2,
                      ),
                      decoration: BoxDecoration(
                        color: colors.primaryLight,
                        borderRadius: BorderRadius.circular(AppRadius.full),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            LucideIcons.globe,
                            size: 11,
                            color: colors.accentInk,
                          ),
                          const SizedBox(width: AppSpacing.s4),
                          Text(
                            _draftLanguageLabel(draft.language, strings),
                            style: context.appText.labelSmall?.copyWith(
                              color: colors.accentInk,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              if (hasBilingualDiff) ...[
                const SizedBox(width: AppSpacing.s8),
                InkWell(
                  key: const ValueKey('draft_bilingual_toggle'),
                  borderRadius: BorderRadius.circular(AppRadius.full),
                  onTap: () => setState(() => _showEnglish = !_showEnglish),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.s8,
                      vertical: AppSpacing.s4,
                    ),
                    decoration: BoxDecoration(
                      color: colors.surfaceAlt,
                      borderRadius: BorderRadius.circular(AppRadius.full),
                      border: Border.all(color: colors.border),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          LucideIcons.languages,
                          size: 12,
                          color: colors.primaryDark,
                        ),
                        const SizedBox(width: AppSpacing.s4),
                        Text(
                          _showEnglish
                              ? strings.bilingualOriginal
                              : strings.bilingualShowEn,
                          style: context.appText.labelSmall?.copyWith(
                            color: colors.primaryDark,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: AppSpacing.s4),
          Text(
            draft.isConfirmed
                ? strings.ticketCreatedTitle
                : strings.notSubmittedYet,
            style: context.appText.bodySmall,
          ),

          if (draft.changedFields.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            Container(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.s12,
                vertical: AppSpacing.s8,
              ),
              decoration: BoxDecoration(
                color: colors.warningBg,
                borderRadius: BorderRadius.circular(AppRadius.sm),
              ),
              child: Row(
                children: [
                  Icon(LucideIcons.check, size: 14, color: colors.warning),
                  const SizedBox(width: AppSpacing.s8),
                  Expanded(
                    child: Text(
                      '${strings.changedBadge}: ${draft.changedFields.join(', ')}',
                      style: context.appText.labelSmall?.copyWith(
                        color: colors.warning,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],

          if (draft.isPossiblySensitive) ...[
            const SizedBox(height: AppSpacing.s12),
            FeedbackBanner(
              message: strings.sensitiveNotice,
              type: FeedbackBannerType.info,
            ),
          ],

          const SizedBox(height: AppSpacing.s8),
          Divider(height: 1, color: colors.border),
          const SizedBox(height: AppSpacing.s8),

          // Category & Urgency row
          Container(
            padding: categoryChanged
                ? const EdgeInsets.all(AppSpacing.s8)
                : EdgeInsets.zero,
            decoration: categoryChanged
                ? BoxDecoration(
                    color: colors.warningBg.withValues(alpha: 0.45),
                    borderRadius: BorderRadius.circular(AppRadius.sm),
                  )
                : null,
            child: DraftRoutingDetails(
              draft: draft,
              strings: strings,
              urgency: () {
                final effPriority = draft.displayPriorityOrNull;
                final st = _priorityStyle(effPriority);
                final label =
                    _priorityBadgeLabel(effPriority, strings, draft.language);
                return Container(
                  decoration: urgencyChanged
                      ? BoxDecoration(
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          border: Border.all(color: colors.warning, width: 1.5),
                        )
                      : null,
                  child: Semantics(
                    label: label,
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: st.bg,
                        borderRadius: BorderRadius.circular(AppRadius.full),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(st.icon, size: 12, color: st.fg),
                          const SizedBox(width: 5),
                          Flexible(
                            child: Text(
                              label,
                              softWrap: true,
                              style: context.appText.labelMedium?.copyWith(
                                color: st.fg,
                                fontWeight: FontWeight.w600,
                                fontSize: 11.5,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              }(),
            ),
          ),

          const SizedBox(height: AppSpacing.s12),

          // Location (Taluka & Locality two-column compact view when available)
          Container(
            padding: locationChanged
                ? const EdgeInsets.symmetric(
                    horizontal: AppSpacing.s8,
                    vertical: AppSpacing.s4,
                  )
                : EdgeInsets.zero,
            decoration: locationChanged
                ? BoxDecoration(
                    color: colors.warningBg.withValues(alpha: 0.55),
                    borderRadius: BorderRadius.circular(AppRadius.sm),
                  )
                : null,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (draft.broadLocationTaluka.isNotEmpty ||
                    draft.broadLocationLocality.isNotEmpty)
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              strings.talukaField,
                              style: context.appText.bodySmall,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              draft.broadLocationTaluka.isNotEmpty
                                  ? draft.broadLocationTaluka
                                  : '—',
                              style: context.appText.bodyLarge?.copyWith(
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              strings.localityField,
                              style: context.appText.bodySmall,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              draft.broadLocationLocality.isNotEmpty
                                  ? draft.broadLocationLocality
                                  : (draft.location.isNotEmpty
                                      ? draft.location
                                      : '—'),
                              style: context.appText.bodyLarge?.copyWith(
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  )
                else
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Padding(
                        padding: const EdgeInsets.only(top: 2),
                        child: Icon(
                          LucideIcons.mapPin,
                          size: 16,
                          color:
                              locationChanged ? colors.warning : colors.primary,
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              draft.location.isNotEmpty
                                  ? draft.location
                                  : strings.locationField,
                              style: context.appText.bodyLarge?.copyWith(
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                            if (draft.ward.isNotEmpty)
                              Text(
                                draft.ward,
                                style: context.appText.bodySmall,
                              ),
                          ],
                        ),
                      ),
                    ],
                  ),
              ],
            ),
          ),

          const SizedBox(height: AppSpacing.s12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      strings.draftFieldText('Issue Duration', draft.language),
                      style: context.appText.bodySmall,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      draft.durationText.isNotEmpty
                          ? draft.durationText
                          : strings.draftFieldText(
                              'Not specified',
                              draft.language,
                            ),
                      style: context.appText.bodyLarge?.copyWith(
                        fontWeight: FontWeight.w500,
                        color: draft.durationText.isNotEmpty
                            ? colors.textPrimary
                            : colors.textSecondary,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.s12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      strings.draftFieldText('People Affected', draft.language),
                      style: context.appText.bodySmall,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      draft.affectedPeopleDisplay.isNotEmpty
                          ? draft.affectedPeopleDisplay
                          : strings.draftFieldText(
                              'Not specified',
                              draft.language,
                            ),
                      style: context.appText.bodyLarge?.copyWith(
                        fontWeight: FontWeight.w500,
                        color: draft.affectedPeopleDisplay.isNotEmpty
                            ? colors.textPrimary
                            : colors.textSecondary,
                      ),
                    ),
                    if (draft.affectedPeopleDisplay.isEmpty &&
                        draft.affectedHouseholdsCount != null &&
                        draft.affectedHouseholdsCount! > 0) ...[
                      const SizedBox(height: 2),
                      Text(
                        '${draft.affectedHouseholdsCount} ${draft.affectedHouseholdsUnit.isNotEmpty ? draft.affectedHouseholdsUnit : 'households'} reported',
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.textSecondary,
                        ),
                      ),
                    ] else if (draft.affectedPeopleDisplay.isEmpty &&
                        draft.affectedScope.isNotEmpty) ...[
                      const SizedBox(height: 2),
                      Text(
                        draft.affectedScope,
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.textSecondary,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ),

          if (draft.district.isNotEmpty || draft.landmark.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            Wrap(
              spacing: AppSpacing.s12,
              runSpacing: AppSpacing.s4,
              children: [
                if (draft.district.isNotEmpty)
                  Text(
                    'District: ${draft.district}',
                    style: context.appText.bodySmall,
                  ),
                if (draft.landmark.isNotEmpty)
                  Text(
                    'Landmark: ${draft.landmark}',
                    style: context.appText.bodySmall,
                  ),
              ],
            ),
          ],

          const SizedBox(height: AppSpacing.s12),

          if (draft.latitude != null && draft.longitude != null)
            Text(
                'GPS · ${draft.latitude!.toStringAsFixed(5)}, ${draft.longitude!.toStringAsFixed(5)}',
                style: context.appText.bodySmall),
          if (widget.showActions &&
              !draft.isCancelled &&
              !draft.isConfirmed &&
              draft.status != 'SUBMITTED')
            Wrap(spacing: 8, children: [
              if (widget.onUseCurrentLocation != null)
                OutlinedButton.icon(
                    onPressed: widget.isConfirming
                        ? null
                        : widget.onUseCurrentLocation,
                    icon: const Icon(Icons.my_location, size: 16),
                    label: Text(strings.useGpsTooltip)),
              if (widget.onEnterLocation != null)
                TextButton.icon(
                    onPressed:
                        widget.isConfirming ? null : widget.onEnterLocation,
                    icon:
                        const Icon(Icons.edit_location_alt_outlined, size: 16),
                    label: Text(strings.locationField)),
            ]),

          // Description
          Container(
            padding: descChanged
                ? const EdgeInsets.all(AppSpacing.s8)
                : EdgeInsets.zero,
            decoration: descChanged
                ? BoxDecoration(
                    color: colors.warningBg.withValues(alpha: 0.45),
                    borderRadius: BorderRadius.circular(AppRadius.sm),
                  )
                : null,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  strings.descriptionField,
                  style: context.appText.bodySmall,
                ),
                const SizedBox(height: AppSpacing.s4),
                Text(
                  activeDescription,
                  maxLines: _expandedDescription ? null : 3,
                  overflow: _expandedDescription
                      ? TextOverflow.visible
                      : TextOverflow.ellipsis,
                  style: context.appText.bodyLarge,
                ),
                if (activeDescription.length > 120)
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton(
                      style: TextButton.styleFrom(
                        padding: const EdgeInsets.symmetric(
                          vertical: AppSpacing.s4,
                        ),
                        minimumSize: const Size(48, 36),
                      ),
                      onPressed: () => setState(
                        () => _expandedDescription = !_expandedDescription,
                      ),
                      child: Text(
                        _expandedDescription
                            ? strings.showLess
                            : strings.readMore,
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.primary,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),

          // Missing details chips
          if (draft.missingDetails.isNotEmpty &&
              !draft.isCancelled &&
              !draft.isConfirmed) ...[
            const SizedBox(height: AppSpacing.s12),
            Text(
              strings.missingDetailsField,
              style: context.appText.bodySmall,
            ),
            const SizedBox(height: AppSpacing.s8),
            Wrap(
              spacing: AppSpacing.s8,
              runSpacing: AppSpacing.s8,
              children: draft.missingDetails.map((item) {
                return ActionChip(
                  avatar: Icon(
                    LucideIcons.plus,
                    size: 14,
                    color: colors.primary,
                  ),
                  label: Text(
                    strings.missingDetailLabel(item),
                    style: context.appText.bodySmall?.copyWith(
                      color: colors.textPrimary,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  backgroundColor: colors.surfaceAlt,
                  side: BorderSide(color: colors.border),
                  onPressed: (!widget.isConfirming &&
                          widget.onTapMissingDetail != null)
                      ? () => widget.onTapMissingDetail!(item)
                      : null,
                );
              }).toList(growable: false),
            ),
          ],
          // Photos strip: only show thumbnails when images exist, plus compact optional prompt when open & undecided.
          if (draft.attachments.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s12),
            Row(
              children: [
                Text(
                  '${strings.photosField} (${draft.attachments.length})',
                  style: context.appText.bodySmall?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.s8),
            SizedBox(
              height: 76,
              child: ListView(
                scrollDirection: Axis.horizontal,
                children: [
                  ...draft.attachments.map((att) {
                    return Padding(
                      padding: const EdgeInsets.only(right: AppSpacing.s8),
                      child: Stack(
                        children: [
                          ClipRRect(
                            borderRadius: BorderRadius.circular(AppRadius.md),
                            child: Container(
                              width: 72,
                              height: 72,
                              color: colors.surfaceAlt,
                              child: _AttachmentThumbImage(
                                attachment: att,
                                baseUrl: baseUrl,
                              ),
                            ),
                          ),
                          if (widget.onRemovePhoto != null &&
                              !draft.isConfirmed &&
                              !widget.isConfirming)
                            Positioned(
                              top: 2,
                              right: 2,
                              child: InkWell(
                                onTap: () => widget.onRemovePhoto!(att.attId),
                                child: Container(
                                  width: 22,
                                  height: 22,
                                  decoration: BoxDecoration(
                                    color: colors.textPrimary
                                        .withValues(alpha: 0.78),
                                    shape: BoxShape.circle,
                                  ),
                                  child: Icon(
                                    LucideIcons.x,
                                    size: 12,
                                    color: colors.surface,
                                  ),
                                ),
                              ),
                            ),
                        ],
                      ),
                    );
                  }),
                  if (widget.onAddPhoto != null &&
                      !draft.isConfirmed &&
                      !draft.isCancelled &&
                      draft.attachments.length < 3)
                    InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.md),
                      onTap: widget.isConfirming ? null : widget.onAddPhoto,
                      child: Container(
                        width: 76,
                        height: 72,
                        padding: const EdgeInsets.all(AppSpacing.s4),
                        decoration: BoxDecoration(
                          color: colors.surfaceAlt,
                          borderRadius: BorderRadius.circular(AppRadius.md),
                          border: Border.all(
                            color: colors.primary.withValues(alpha: 0.45),
                          ),
                        ),
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              LucideIcons.plus,
                              size: 18,
                              color: colors.primary,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              strings.addPhotoLabel,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              textAlign: TextAlign.center,
                              style: context.appText.labelSmall?.copyWith(
                                color: colors.primary,
                                fontSize: 10,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ] else if (widget.showActions &&
              !draft.isConfirmed &&
              !draft.isCancelled &&
              !draft.photoDeclined &&
              widget.onAddPhoto != null) ...[
            const SizedBox(height: AppSpacing.s8),
            Container(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.s12,
                vertical: AppSpacing.s8,
              ),
              decoration: BoxDecoration(
                color: HealthOsTokens.bgScreen,
                borderRadius: BorderRadius.circular(AppRadius.md),
                border: Border.all(color: colors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(strings.optionalPhotoPrompt, style: context.appText.bodySmall),
                  const SizedBox(height: AppSpacing.s8),
                  Wrap(
                    spacing: AppSpacing.s8,
                    runSpacing: AppSpacing.s8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      HealthOsChip(
                        leadingIcon: LucideIcons.camera,
                        label: strings.addPhotoLabel,
                        variant: HealthOsChipVariant.softAccent,
                        onTap: widget.isConfirming ? null : widget.onAddPhoto,
                      ),
                      if (widget.onContinueWithoutPhoto != null)
                        HealthOsChip(
                          label: strings.continueWithoutPhotoLabel,
                          variant: HealthOsChipVariant.outline,
                          onTap: widget.isConfirming
                              ? null
                              : widget.onContinueWithoutPhoto,
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ],

          const SizedBox(height: AppSpacing.s12),
          AiDraftDisclaimerPill(
            label: strings.aiDraftBadge,
            confidence: null,
            confidenceLabel: strings.aiConfidenceLabel,
          ),

          if (draft.versions.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            TextButton.icon(
              onPressed: () =>
                  setState(() => _showVersionHistory = !_showVersionHistory),
              icon: Icon(
                _showVersionHistory
                    ? LucideIcons.chevronUp
                    : LucideIcons.history,
                size: 16,
              ),
              label: Text(strings.draftHistoryLabel(draft.versions.length)),
              style: TextButton.styleFrom(
                alignment: Alignment.centerLeft,
                padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s4),
              ),
            ),
            if (_showVersionHistory)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(AppSpacing.s12),
                decoration: BoxDecoration(
                  color: colors.surfaceAlt.withValues(alpha: 0.55),
                  borderRadius: BorderRadius.circular(AppRadius.md),
                  border: Border.all(color: colors.border),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: draft.versions.map((version) {
                    final timestamp = version.timestamp?.toLocal();
                    final stamp = timestamp == null
                        ? null
                        : '${timestamp.year.toString().padLeft(4, '0')}-${timestamp.month.toString().padLeft(2, '0')}-${timestamp.day.toString().padLeft(2, '0')} ${timestamp.hour.toString().padLeft(2, '0')}:${timestamp.minute.toString().padLeft(2, '0')}';
                    return Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.s8),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Padding(
                            padding: const EdgeInsets.only(top: 3),
                            child: Icon(LucideIcons.gitCommitHorizontal,
                                size: 15, color: colors.primary),
                          ),
                          const SizedBox(width: AppSpacing.s8),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                    'v${version.version} · ${version.changeSource}',
                                    style: context.appText.labelMedium
                                        ?.copyWith(
                                            fontWeight: FontWeight.w700)),
                                const SizedBox(height: 2),
                                Text(version.summary,
                                    style: context.appText.bodySmall),
                                if (version.changedFields.isNotEmpty)
                                  Text(version.changedFields.join(', '),
                                      style: context.appText.labelSmall
                                          ?.copyWith(
                                              color: colors.textSecondary)),
                                if (stamp != null)
                                  Text(stamp,
                                      style: context.appText.labelSmall
                                          ?.copyWith(
                                              color: colors.textSecondary)),
                              ],
                            ),
                          ),
                        ],
                      ),
                    );
                  }).toList(growable: false),
                ),
              ),
          ],

          if (widget.showActions &&
              !draft.isConfirmed &&
              !draft.isCancelled) ...[
            const SizedBox(height: AppSpacing.s12),
            Row(
              children: [
                if (widget.onModify != null) ...[
                  Expanded(
                    flex: 2,
                    child: SizedBox(
                      height: 40,
                      child: OutlinedButton.icon(
                        onPressed:
                            widget.isConfirming ? null : widget.onModify,
                        style: OutlinedButton.styleFrom(
                          foregroundColor: colors.textPrimary,
                          side: BorderSide(color: colors.border),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(AppRadius.full),
                          ),
                          padding: const EdgeInsets.symmetric(horizontal: 10),
                        ),
                        icon: const Icon(LucideIcons.pencil, size: 14),
                        label: Text(
                          strings.editModifyDraft,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: context.appText.labelMedium?.copyWith(
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.s8),
                ],
                Expanded(
                  flex: 3,
                  child: SizedBox(
                    height: 40,
                    child: FilledButton.icon(
                      onPressed: (widget.isConfirming || !draft.canSubmit)
                          ? null
                          : widget.onConfirm,
                      style: FilledButton.styleFrom(
                        backgroundColor: HealthOsTokens.ink800,
                        foregroundColor: HealthOsTokens.onDark,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(AppRadius.full),
                        ),
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                      ),
                      icon: widget.isConfirming
                          ? const SizedBox(
                              width: 14,
                              height: 14,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: HealthOsTokens.onDark,
                              ),
                            )
                          : const Icon(LucideIcons.circleCheck, size: 15),
                      label: Text(
                        strings.confirmSubmitDraft,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.labelMedium?.copyWith(
                          color: HealthOsTokens.onDark,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ),
                ),
                if (widget.onCancel != null) ...[
                  const SizedBox(width: 4),
                  IconButton(
                    tooltip: strings.cancelDraft,
                    onPressed: widget.isConfirming ? null : widget.onCancel,
                    icon: Icon(
                      LucideIcons.x,
                      size: 16,
                      color: colors.textMuted,
                    ),
                    constraints: const BoxConstraints.tightFor(
                      width: 34,
                      height: 34,
                    ),
                    padding: EdgeInsets.zero,
                  ),
                ],
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class DraftRoutingDetails extends StatelessWidget {
  const DraftRoutingDetails({
    super.key,
    required this.draft,
    required this.strings,
    this.urgency,
  });

  final GrievanceDraft draft;
  final AppStrings strings;
  final Widget? urgency;

  @override
  Widget build(BuildContext context) {
    final fields = [
      (strings.departmentLabel, draft.department),
      (strings.mainCategoryField, draft.category),
      (strings.subcategoryField, draft.subcategory),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (index, field) in fields.indexed) ...[
          if (index > 0) const SizedBox(height: AppSpacing.s12),
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: AppSpacing.s8,
            runSpacing: AppSpacing.s4,
            children: [
              Text(field.$1, style: context.appText.bodySmall),
              if (index == 0 && urgency != null) urgency!,
            ],
          ),
          const SizedBox(height: 2),
          if (field.$2.trim().isEmpty)
            Text(strings.pendingReviewField, style: context.appText.bodyMedium)
          else
            TranslatedText(
              field.$2,
              sourceLang: 'en',
              style: context.appText.titleMedium,
            ),
        ],
      ],
    );
  }
}

class _AttachmentThumbImage extends StatelessWidget {
  const _AttachmentThumbImage({
    required this.attachment,
    required this.baseUrl,
  });

  final DraftAttachment attachment;
  final String baseUrl;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    Widget child;
    if (attachment.localBytes != null) {
      child = Image.memory(attachment.localBytes!, fit: BoxFit.cover);
    } else if (attachment.assetPath != null) {
      child = Image.asset(attachment.assetPath!, fit: BoxFit.cover);
    } else {
      final rawUrl = attachment.thumbnailUri.isNotEmpty
          ? attachment.thumbnailUri
          : attachment.fileUri;
      if (rawUrl.isNotEmpty) {
        final resolved = ApiConfig.resolveMediaUrl(baseUrl, rawUrl);
        child = Image.network(
          resolved,
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => Center(
            child: Icon(
              LucideIcons.image,
              size: 22,
              color: colors.textSecondary,
            ),
          ),
        );
      } else {
        child = Center(
          child: Icon(
            LucideIcons.image,
            size: 22,
            color: colors.textSecondary,
          ),
        );
      }
    }

    if (attachment.rotationDeg != 0) {
      child = RotatedBox(
        quarterTurns: (attachment.rotationDeg ~/ 90) % 4,
        child: child,
      );
    }
    return child;
  }
}
