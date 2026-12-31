import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/network/submission_sync_service.dart';
import '../../core/storage/offline_grievance_store.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import 'chat_provider.dart';
import 'offline_status_chip.dart';

/// Displays `Pending Submissions` (when queued entries exist) and `Saved Drafts`
/// matching the existing `HealthOsCard` styling without altering screen chrome.
class OfflineDraftsSection extends ConsumerWidget {
  const OfflineDraftsSection({
    super.key,
    required this.onContinueDraft,
    this.showWhenEmpty = true,
  });

  final ValueChanged<OfflineDraftRecord> onContinueDraft;
  final bool showWhenEmpty;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final reliability = ref.watch(offlineReliabilityProvider);
    final drafts = reliability.drafts;
    final pending = reliability.pendingSubmissions;

    if (!showWhenEmpty &&
        drafts.isEmpty &&
        pending.isEmpty &&
        (reliability.deleteMessage == null ||
            reliability.deleteMessage!.trim().isEmpty) &&
        (reliability.statusMessage == null ||
            reliability.statusMessage!.trim().isEmpty)) {
      return const SizedBox.shrink();
    }

    final colors = context.appColors;
    final dateFmt = DateFormat.MMMd().add_jm();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (reliability.deleteMessage != null &&
            reliability.deleteMessage!.trim().isNotEmpty) ...[
          FeedbackBanner(
            message: reliability.deleteMessage!,
            type: FeedbackBannerType.info,
          ),
          const SizedBox(height: AppSpacing.s12),
        ],
        if (pending.isEmpty &&
            reliability.connectionStatus == ConnectionStatus.online &&
            reliability.statusMessage != null &&
            reliability.statusMessage!.trim().isNotEmpty) ...[
          FeedbackBanner(
            message: reliability.statusMessage!,
            type: FeedbackBannerType.success,
          ),
          const SizedBox(height: AppSpacing.s12),
        ],
        if (pending.isNotEmpty) ...[
          Row(
            children: [
              Expanded(
                child: Text(
                  'Pending Submissions',
                  style: context.appText.titleMedium,
                ),
              ),
              Text(
                '${pending.length}',
                style: context.appText.bodySmall?.copyWith(
                  color: colors.textMuted,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.s8),
          if (reliability.statusMessage != null &&
              reliability.statusMessage!.trim().isNotEmpty) ...[
            FeedbackBanner(
              message: reliability.statusMessage!,
              type: FeedbackBannerType.info,
            ),
            const SizedBox(height: AppSpacing.s8),
          ],
          for (final entry in pending) ...[
            _PendingSubmissionCard(
              entry: entry,
              isRetrying:
                  reliability.retryingKeys.contains(entry.idempotencyKey),
              dateFmt: dateFmt,
              onRetry: () => ref
                  .read(offlineReliabilityProvider.notifier)
                  .retrySubmission(entry.idempotencyKey),
            ),
            const SizedBox(height: AppSpacing.s12),
          ],
          const SizedBox(height: AppSpacing.s8),
        ],
        if (drafts.isNotEmpty || showWhenEmpty) ...[
          Row(
            children: [
              Expanded(
                child: Text(
                  'Saved Drafts',
                  style: context.appText.titleMedium,
                ),
              ),
              if (drafts.isNotEmpty)
                Text(
                  '${drafts.length}',
                  style: context.appText.bodySmall?.copyWith(
                    color: colors.textMuted,
                  ),
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.s8),
          if (drafts.isEmpty)
            const EmptyStateCard(
              icon: LucideIcons.fileText,
              title: 'No saved drafts yet.',
            )
          else
            for (final draft in drafts) ...[
              Builder(
                builder: (context) {
                  final hasInFlightPending = pending.any(
                    (p) =>
                        p.draftId == draft.draftId &&
                        reliability.retryingKeys.contains(p.idempotencyKey),
                  );
                  final isDeleting =
                      reliability.deletingDraftIds.contains(draft.draftId);
                  return _SavedDraftCard(
                    draft: draft,
                    dateFmt: dateFmt,
                    isDeleting: isDeleting,
                    disableDelete: isDeleting || hasInFlightPending,
                    onContinue: () => onContinueDraft(draft),
                    onDelete: () async {
                      final res = await ref
                          .read(offlineReliabilityProvider.notifier)
                          .deleteDraft(draft.draftId);
                      if (res.deleted) {
                        ref
                            .read(chatProvider.notifier)
                            .clearActiveDraftIfMatches(draft.draftId);
                      }
                    },
                  );
                },
              ),
              const SizedBox(height: AppSpacing.s12),
            ],
          const SizedBox(height: AppSpacing.s8),
        ],
      ],
    );
  }
}

class _PendingSubmissionCard extends StatelessWidget {
  const _PendingSubmissionCard({
    required this.entry,
    required this.isRetrying,
    required this.dateFmt,
    required this.onRetry,
  });

  final PendingSubmissionRecord entry;
  final bool isRetrying;
  final DateFormat dateFmt;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final category = (entry.payload['category']?.toString() ?? '').trim();
    final description = (entry.payload['description']?.toString() ?? '').trim();
    final lastRetry = entry.lastRetryAt != null
        ? 'Last retry: ${dateFmt.format(entry.lastRetryAt!.toLocal())}'
        : 'Waiting for first retry';

    return HealthOsCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  category.isNotEmpty ? category : 'Grievance Submission',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.titleMedium,
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              OfflineStatusChip(
                status: isRetrying
                    ? GrievanceReliabilityStatus.syncing
                    : entry.status,
              ),
            ],
          ),
          if (description.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s4),
            Text(
              description,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: context.appText.bodyMedium,
            ),
          ],
          const SizedBox(height: AppSpacing.s8),
          Text(
            '$lastRetry · Attempts: ${entry.attemptCount}',
            style: context.appText.bodySmall,
          ),
          if (entry.lastError != null && entry.lastError!.trim().isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s4),
            Text(
              entry.lastError!,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: context.appText.bodySmall?.copyWith(color: colors.danger),
            ),
          ],
          const SizedBox(height: AppSpacing.s12),
          Align(
            alignment: Alignment.centerRight,
            child: OutlinedButton.icon(
              onPressed: isRetrying ? null : onRetry,
              icon: isRetrying
                  ? const SizedBox(
                      width: 14,
                      height: 14,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(LucideIcons.refreshCw, size: 15),
              label: Text(isRetrying ? 'Synchronizing...' : 'Retry Now'),
              style: OutlinedButton.styleFrom(
                foregroundColor: colors.primaryDark,
                side: BorderSide(color: colors.border),
                shape: const StadiumBorder(),
                minimumSize: const Size(0, 38),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _SavedDraftCard extends StatelessWidget {
  const _SavedDraftCard({
    required this.draft,
    required this.dateFmt,
    required this.isDeleting,
    required this.disableDelete,
    required this.onContinue,
    required this.onDelete,
  });

  final OfflineDraftRecord draft;
  final DateFormat dateFmt;
  final bool isDeleting;
  final bool disableDelete;
  final VoidCallback onContinue;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final title = draft.category.trim().isNotEmpty
        ? (draft.subcategory.trim().isNotEmpty
            ? '${draft.category} · ${draft.subcategory}'
            : draft.category)
        : 'Uncategorized Draft';
    final description = draft.description.trim().isNotEmpty
        ? draft.description.trim()
        : 'No description entered yet.';
    final savedAt = dateFmt.format(draft.updatedAt.toLocal());

    return HealthOsCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.titleMedium,
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              OfflineStatusChip(status: draft.submissionStatus),
            ],
          ),
          const SizedBox(height: AppSpacing.s4),
          Text(
            description,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: context.appText.bodyMedium,
          ),
          const SizedBox(height: AppSpacing.s8),
          Wrap(
            spacing: AppSpacing.s12,
            runSpacing: AppSpacing.s4,
            children: [
              Text(
                'Saved $savedAt',
                style: context.appText.bodySmall,
              ),
              Text(
                draft.completionStatus,
                style: context.appText.bodySmall?.copyWith(
                  color: draft.isComplete ? colors.success : colors.textSecondary,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.s12),
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: onContinue,
                  icon: const Icon(LucideIcons.arrowRight, size: 15),
                  label: const Text('Continue Draft'),
                  style: FilledButton.styleFrom(
                    backgroundColor: colors.emphasis,
                    foregroundColor: HealthOsTokens.onDark,
                    shape: const StadiumBorder(),
                    minimumSize: const Size(0, 40),
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                  ),
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              OutlinedButton.icon(
                onPressed: disableDelete ? null : onDelete,
                icon: isDeleting
                    ? const SizedBox(
                        width: 14,
                        height: 14,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : Icon(LucideIcons.trash2, size: 15, color: colors.danger),
                label: Text(
                  isDeleting ? 'Deleting...' : 'Delete Draft',
                  style: TextStyle(
                    color: disableDelete ? colors.textMuted : colors.danger,
                  ),
                ),
                style: OutlinedButton.styleFrom(
                  side: BorderSide(color: colors.danger.withValues(alpha: 0.4)),
                  shape: const StadiumBorder(),
                  minimumSize: const Size(0, 40),
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
