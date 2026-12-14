import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../features/dashboard/dashboard_provider.dart';
import '../i18n/locale_provider.dart';
import '../theme/app_tokens.dart';
import 'common_widgets.dart';

/// Opens the HealthOS lavender-tinted Notifications & AI updates modal sheet.
Future<void> showNotificationsSheet(BuildContext context) async {
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
    builder: (ctx) => const _NotificationsSheet(),
  );
}

class _NotificationsSheet extends ConsumerWidget {
  const _NotificationsSheet();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = ref.watch(stringsProvider);
    final dashState = ref.watch(dashboardProvider);
    final items = dashState.notifications;
    final hasUnread = items.any((n) => n.unread);

    return ConstrainedBox(
      constraints: BoxConstraints(
        maxHeight: MediaQuery.of(context).size.height * 0.78,
      ),
      child: HealthOsBottomSheetFrame(
        accent: AppScreenAccent.lavender,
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
                        strings.notificationsTitle.toUpperCase(),
                        style: context.appText.labelSmall?.copyWith(
                          color: HealthOsTokens.amber700,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        strings.notificationsTitle,
                        style: context.appText.headlineMedium?.copyWith(
                          color: HealthOsTokens.plum900,
                        ),
                      ),
                    ],
                  ),
                ),
                if (hasUnread)
                  HealthOsChip(
                    label: strings.markAllRead,
                    variant: HealthOsChipVariant.statusLavender,
                    onTap: () {
                      ref
                          .read(dashboardProvider.notifier)
                          .markAllNotificationsRead();
                    },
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
            if (items.isEmpty)
              EmptyStateCard(
                icon: LucideIcons.bellOff,
                title: strings.noNotifications,
              )
            else
              Flexible(
                child: ListView.separated(
                  shrinkWrap: true,
                  itemCount: items.length,
                  separatorBuilder: (_, __) =>
                      const SizedBox(height: AppSpacing.s12),
                  itemBuilder: (context, index) {
                    final item = items[index];
                    return HealthOsCard(
                      radius: AppRadius.md,
                      color: item.unread
                          ? HealthOsTokens.bgSurface
                          : HealthOsTokens.bgSurfaceMuted,
                      padding: const EdgeInsets.all(AppSpacing.s16),
                      onTap: () {
                        ref
                            .read(dashboardProvider.notifier)
                            .markNotificationRead(item.id);
                        Navigator.of(context).pop();
                        if (item.ticketId != null &&
                            item.ticketId!.trim().isNotEmpty) {
                          context.push('/complaint/${item.ticketId}');
                        }
                      },
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            width: 36,
                            height: 36,
                            decoration: BoxDecoration(
                              color: item.unread
                                  ? HealthOsTokens.lav100
                                  : HealthOsTokens.bgSurfacePressed,
                              shape: BoxShape.circle,
                            ),
                            child: Icon(
                              item.unread
                                  ? LucideIcons.sparkles
                                  : LucideIcons.bell,
                              size: 16,
                              color: item.unread
                                  ? HealthOsTokens.lav700
                                  : HealthOsTokens.ink500,
                            ),
                          ),
                          const SizedBox(width: AppSpacing.s12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Expanded(
                                      child: TranslatedText(
                                        item.title,
                                        style: context.appText.titleMedium
                                            ?.copyWith(
                                          fontWeight: item.unread
                                              ? FontWeight.w600
                                              : FontWeight.w500,
                                        ),
                                      ),
                                    ),
                                    if (item.unread)
                                      Container(
                                        width: 8,
                                        height: 8,
                                        margin: const EdgeInsets.only(left: 8),
                                        decoration: const BoxDecoration(
                                          color: HealthOsTokens.orangeNotify,
                                          shape: BoxShape.circle,
                                        ),
                                      ),
                                  ],
                                ),
                                if (item.body.isNotEmpty) ...[
                                  const SizedBox(height: AppSpacing.s4),
                                  TranslatedText(
                                    item.body,
                                    style: context.appText.bodyMedium,
                                  ),
                                ],
                              ],
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }
}
