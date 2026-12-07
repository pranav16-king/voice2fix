import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../features/dashboard/dashboard_provider.dart';
import '../i18n/locale_provider.dart';
import '../theme/app_tokens.dart';
import 'common_widgets.dart';

/// Shared bottom sheet displaying citizen grievance notifications and updates.
Future<void> showNotificationsSheet(BuildContext context) async {
  final colors = context.appColors;
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: colors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
    ),
    builder: (ctx) => const _NotificationsSheetBody(),
  );
}

class _NotificationsSheetBody extends ConsumerWidget {
  const _NotificationsSheetBody();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final dashState = ref.watch(dashboardProvider);
    final items = dashState.notifications;

    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.78,
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.s20,
            AppSpacing.s12,
            AppSpacing.s20,
            AppSpacing.s20,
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
                    color: colors.border,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.s12),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      strings.notificationsTitle,
                      style: context.appText.titleLarge,
                    ),
                  ),
                  if (dashState.unreadCount > 0)
                    TextButton(
                      onPressed: () {
                        ref
                            .read(dashboardProvider.notifier)
                            .markAllNotificationsRead();
                      },
                      child: Text(
                        strings.markAllRead,
                        style: context.appText.labelSmall?.copyWith(
                          color: colors.primary,
                        ),
                      ),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.s12),
              if (items.isEmpty)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: AppSpacing.s24),
                  child: EmptyStateCard(
                    icon: LucideIcons.bell,
                    title: strings.noNotifications,
                  ),
                )
              else
                Flexible(
                  child: ListView.separated(
                    shrinkWrap: true,
                    itemCount: items.length,
                    separatorBuilder: (_, __) =>
                        const SizedBox(height: AppSpacing.s8),
                    itemBuilder: (ctx, idx) {
                      final item = items[idx];
                      return InkWell(
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        onTap: () {
                          ref
                              .read(dashboardProvider.notifier)
                              .markNotificationRead(item.id);
                          Navigator.of(ctx).pop();
                          if (item.ticketId != null &&
                              item.ticketId!.isNotEmpty) {
                            context.push('/complaint/${item.ticketId}');
                          }
                        },
                        child: Container(
                          padding: const EdgeInsets.all(AppSpacing.s12),
                          decoration: BoxDecoration(
                            color: colors.surfaceAlt,
                            borderRadius: BorderRadius.circular(AppRadius.md),
                            border: Border.all(
                              color:
                                  item.unread ? colors.primary : colors.border,
                            ),
                          ),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Padding(
                                padding: const EdgeInsets.only(top: 6),
                                child: Container(
                                  width: 8,
                                  height: 8,
                                  decoration: BoxDecoration(
                                    color: item.unread
                                        ? colors.danger
                                        : colors.textDisabled,
                                    shape: BoxShape.circle,
                                  ),
                                ),
                              ),
                              const SizedBox(width: AppSpacing.s12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    TranslatedText(
                                      item.title,
                                      style: context.appText.titleMedium,
                                    ),
                                    if (item.body.isNotEmpty) ...[
                                      const SizedBox(height: AppSpacing.s4),
                                      TranslatedText(
                                        item.body,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                        style: context.appText.bodySmall,
                                      ),
                                    ],
                                  ],
                                ),
                              ),
                              Icon(
                                LucideIcons.chevronRight,
                                size: 16,
                                color: colors.textSecondary,
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
