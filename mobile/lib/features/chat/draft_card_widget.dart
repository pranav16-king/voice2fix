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
    this.onRemovePhoto,
    this.onTapMissingDetail,
  });

  final GrievanceDraft draft;
  final AppStrings strings;
  final bool showActions;
  final bool isConfirming;
  final VoidCallback? onConfirm;
  final VoidCallback? onModify;
  final VoidCallback? onCancel;
  final VoidCallback? onAddPhoto;
  final ValueChanged<String>? onRemovePhoto;
  final ValueChanged<String>? onTapMissingDetail;

  @override
  ConsumerState<DraftCardWidget> createState() => _DraftCardWidgetState();
}

class _DraftCardWidgetState extends ConsumerState<DraftCardWidget> {
  bool _showEnglish = false;
  bool _expandedDescription = false;

  StatusChipVariant _urgencyVariant(DraftUrgency u) {
    switch (u) {
      case DraftUrgency.low:
        return StatusChipVariant.neutral;
      case DraftUrgency.medium:
        return StatusChipVariant.pending;
      case DraftUrgency.high:
      case DraftUrgency.critical:
        return StatusChipVariant.severe;
    }
  }

  String _urgencyLabel(DraftUrgency u, AppStrings strings) {
    switch (u) {
      case DraftUrgency.low:
        return strings.urgencyLow;
      case DraftUrgency.medium:
        return strings.urgencyMedium;
      case DraftUrgency.high:
        return strings.urgencyHigh;
      case DraftUrgency.critical:
        return strings.urgencyCritical;
    }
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
    final urgencyChanged = draft.changedFields.contains('urgency');
    final descChanged = draft.changedFields.contains('description');
    final categoryChanged = draft.changedFields.contains('category');

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(
          color: draft.changedFields.isNotEmpty
              ? colors.primary.withValues(alpha: 0.45)
              : colors.border,
          width: draft.changedFields.isNotEmpty ? 1.5 : 1,
        ),
        boxShadow: AppShadows.card(colors),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Header: DRAFT ID + version + bilingual switch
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
                          color: colors.primary,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              if (hasBilingualDiff)
                InkWell(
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
                    child: Text(
                      _showEnglish
                          ? strings.bilingualOriginal
                          : strings.bilingualEnglish,
                      style: context.appText.labelSmall?.copyWith(
                        color: colors.primary,
                      ),
                    ),
                  ),
                ),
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

          const SizedBox(height: AppSpacing.s12),
          Divider(height: 1, color: colors.border),
          const SizedBox(height: AppSpacing.s12),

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
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        strings.categoryField,
                        style: context.appText.bodySmall,
                      ),
                      const SizedBox(height: 2),
                      TranslatedText(
                        draft.categoryDisplay,
                        sourceLang: 'en',
                        style: context.appText.titleMedium,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Container(
                  decoration: urgencyChanged
                      ? BoxDecoration(
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          border: Border.all(color: colors.warning, width: 1.5),
                        )
                      : null,
                  child: StatusChip(
                    label: _urgencyLabel(draft.urgency, strings),
                    variant: _urgencyVariant(draft.urgency),
                  ),
                ),
              ],
            ),
          ),

          const SizedBox(height: AppSpacing.s12),

          // Location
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
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Icon(
                    LucideIcons.mapPin,
                    size: 16,
                    color: locationChanged ? colors.warning : colors.primary,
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
          ),

          const SizedBox(height: AppSpacing.s12),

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
                  onPressed: widget.onTapMissingDetail != null
                      ? () => widget.onTapMissingDetail!(item)
                      : null,
                );
              }).toList(growable: false),
            ),
          ],

          // Photos strip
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
                        if (widget.onRemovePhoto != null && !draft.isConfirmed)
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
                    !draft.isCancelled)
                  InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    onTap: widget.onAddPhoto,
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

          const SizedBox(height: AppSpacing.s12),
          AiDraftDisclaimerPill(
            label: strings.aiDraftBadge,
            confidence: draft.confidence > 0 ? draft.confidence : null,
            confidenceLabel: strings.aiConfidenceLabel,
          ),

          if (widget.showActions &&
              !draft.isConfirmed &&
              !draft.isCancelled) ...[
            const SizedBox(height: AppSpacing.s16),
            PrimaryButton(
              label: strings.confirmSubmitDraft,
              leadingIcon: LucideIcons.circleCheck,
              isLoading: widget.isConfirming,
              onPressed: widget.onConfirm,
            ),
            const SizedBox(height: AppSpacing.s8),
            Row(
              children: [
                Expanded(
                  child: SecondaryButton(
                    label: strings.editModifyDraft,
                    leadingIcon: LucideIcons.pencil,
                    onPressed: widget.onModify,
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                SizedBox(
                  height: AppSpacing.s48,
                  child: TextButton(
                    onPressed: widget.onCancel,
                    child: Text(
                      strings.cancelDraft,
                      style: context.appText.labelLarge?.copyWith(
                        color: colors.danger,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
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
