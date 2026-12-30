import 'package:flutter/material.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/storage/offline_grievance_store.dart';
import '../../core/theme/app_tokens.dart';

/// Subtle theme-aligned status chip for the 8 Extension 05 reliability states.
class OfflineStatusChip extends StatelessWidget {
  const OfflineStatusChip({
    super.key,
    required this.status,
  });

  final GrievanceReliabilityStatus status;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final ({Color bg, Color fg, IconData icon, bool spin}) style =
        switch (status) {
      GrievanceReliabilityStatus.draftSaved => (
          bg: colors.surfaceAlt,
          fg: colors.textSecondary,
          icon: LucideIcons.bookmarkCheck,
          spin: false,
        ),
      GrievanceReliabilityStatus.offline => (
          bg: colors.warningBg,
          fg: colors.amber700,
          icon: LucideIcons.wifiOff,
          spin: false,
        ),
      GrievanceReliabilityStatus.pendingSync => (
          bg: colors.warningBg,
          fg: colors.warning,
          icon: LucideIcons.clock3,
          spin: false,
        ),
      GrievanceReliabilityStatus.syncing => (
          bg: colors.infoBg,
          fg: colors.info,
          icon: LucideIcons.refreshCw,
          spin: true,
        ),
      GrievanceReliabilityStatus.submitted => (
          bg: colors.successBg,
          fg: colors.success,
          icon: LucideIcons.circleCheck,
          spin: false,
        ),
      GrievanceReliabilityStatus.awaitingReply => (
          bg: colors.accentSoft,
          fg: colors.accentInk,
          icon: LucideIcons.messageCircle,
          spin: false,
        ),
      GrievanceReliabilityStatus.reminderReceived => (
          bg: colors.warningBg,
          fg: colors.amber700,
          icon: LucideIcons.bellRing,
          spin: false,
        ),
      GrievanceReliabilityStatus.humanFollowupRequired => (
          bg: colors.dangerBg,
          fg: colors.danger,
          icon: LucideIcons.userRoundCheck,
          spin: false,
        ),
    };

    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.s8,
        vertical: 3,
      ),
      decoration: BoxDecoration(
        color: style.bg,
        borderRadius: BorderRadius.circular(AppRadius.full),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (style.spin)
            SizedBox(
              width: 11,
              height: 11,
              child: CircularProgressIndicator(
                strokeWidth: 1.6,
                valueColor: AlwaysStoppedAnimation<Color>(style.fg),
              ),
            )
          else
            Icon(style.icon, size: 12, color: style.fg),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              status.label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: context.appText.labelSmall?.copyWith(
                color: style.fg,
                fontSize: 11,
                fontWeight: FontWeight.w600,
                letterSpacing: 0.1,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
