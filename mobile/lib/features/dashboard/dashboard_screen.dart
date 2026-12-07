import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/storage/session_storage.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/notifications_sheet.dart';
import '../auth/auth_provider.dart';
import '../chat/chat_provider.dart';
import '../shell/main_shell_screen.dart';
import 'dashboard_models.dart';
import 'dashboard_provider.dart';

/// Tab 0: Voice2Fix Citizen Dashboard (NyayNet visual architecture):
/// Logo header, greeting card, 3-column stat row, blue & orange hero action cards,
/// lazy-loaded Discover & Learn carousel, and Recent Reports with View All sheet.
class DashboardScreen extends ConsumerStatefulWidget {
  const DashboardScreen({super.key});

  @override
  ConsumerState<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends ConsumerState<DashboardScreen> {
  final ScrollController _scrollController = ScrollController();
  bool _stage2Ready = false;
  bool _isScrolled = false;

  @override
  void initState() {
    super.initState();
    _scrollController.addListener(_onScroll);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      setState(() => _stage2Ready = true);
      ref.read(dashboardProvider.notifier).ensureLoaded();
    });
  }

  @override
  void dispose() {
    _scrollController.removeListener(_onScroll);
    _scrollController.dispose();
    super.dispose();
  }

  void _onScroll() {
    final scrolled = _scrollController.hasClients && _scrollController.offset > 6;
    if (scrolled != _isScrolled && mounted) {
      setState(() => _isScrolled = scrolled);
    }
  }

  void _startNewComplaint() {
    HapticFeedback.mediumImpact();
    ref.read(chatProvider.notifier).startNewSession();
    ref.read(shellTabIndexProvider.notifier).setTab(1);
  }

  void _openProfileTab() {
    HapticFeedback.selectionClick();
    ref.read(shellTabIndexProvider.notifier).setTab(2);
  }

  String _firstName(String? fullName) {
    final clean = (fullName ?? '').trim();
    if (clean.isEmpty) return '';
    return clean.split(RegExp(r'\s+')).first;
  }

  Future<void> _openLearnGuide({
    required IconData icon,
    required Color iconColor,
    required Color iconBg,
    required String title,
    required String subtitle,
    required String body,
  }) async {
    final colors = context.appColors;
    await showModalBottomSheet<void>(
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
              crossAxisAlignment: CrossAxisAlignment.start,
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
                Row(
                  children: [
                    Container(
                      width: 44,
                      height: 44,
                      decoration: BoxDecoration(
                        color: iconBg,
                        shape: BoxShape.circle,
                      ),
                      child: Icon(icon, size: 22, color: iconColor),
                    ),
                    const SizedBox(width: AppSpacing.s12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(title, style: ctx.appText.titleLarge),
                          Text(subtitle, style: ctx.appText.bodySmall),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: AppSpacing.s16),
                Text(body, style: ctx.appText.bodyLarge),
                const SizedBox(height: AppSpacing.s20),
                PrimaryButton(
                  label: ref.read(stringsProvider).fileNewReportTitle,
                  leadingIcon: LucideIcons.mic,
                  onPressed: () {
                    Navigator.of(ctx).pop();
                    _startNewComplaint();
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Future<void> _openTrackReportsSheet(DashboardFilter initialFilter) async {
    final colors = context.appColors;
    final strings = ref.read(stringsProvider);
    final tickets = ref.read(dashboardProvider).tickets;
    var activeFilter = initialFilter;

    List<GrievanceTicket> applyFilter(DashboardFilter f) {
      return tickets.where((t) {
        final s = t.normalizedStatus;
        switch (f) {
          case DashboardFilter.all:
            return true;
          case DashboardFilter.pending:
            return s == 'received' ||
                s == 'pending' ||
                s == 'submitted' ||
                s == 'assigned' ||
                s == 'with_officer' ||
                s == 'in_review' ||
                s == 'human_review' ||
                s == 'human_review_restricted' ||
                s == 'reopened' ||
                s == 'reopened_disputed' ||
                s == 'in_progress' ||
                s == 'in progress';
          case DashboardFilter.inProgress:
            return s == 'in_progress' ||
                s == 'in progress' ||
                s == 'assigned' ||
                s == 'with_officer';
          case DashboardFilter.resolved:
            return t.isResolvedStage || t.isClosed;
        }
      }).toList(growable: false);
    }

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setSheetState) {
            final filtered = applyFilter(activeFilter);
            return DraggableScrollableSheet(
              expand: false,
              initialChildSize: 0.78,
              minChildSize: 0.45,
              maxChildSize: 0.9,
              builder: (_, scrollCtrl) {
                return SafeArea(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const SizedBox(height: AppSpacing.s12),
                      Center(
                        child: Container(
                          width: 36,
                          height: 4,
                          decoration: BoxDecoration(
                            color: ctx.appColors.border,
                            borderRadius: BorderRadius.circular(AppRadius.full),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.fromLTRB(
                          AppSpacing.s16,
                          AppSpacing.s16,
                          AppSpacing.s16,
                          AppSpacing.s8,
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                strings.myReportsTitle,
                                style: ctx.appText.headlineSmall,
                              ),
                            ),
                            Text(
                              '${filtered.length}',
                              style: ctx.appText.titleMedium?.copyWith(
                                color: ctx.appColors.primary,
                              ),
                            ),
                          ],
                        ),
                      ),
                      SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        padding: const EdgeInsets.symmetric(
                          horizontal: AppSpacing.s16,
                          vertical: AppSpacing.s4,
                        ),
                        child: Row(
                          children: [
                            _FilterChipPill(
                              label: strings.filterAll,
                              selected: activeFilter == DashboardFilter.all,
                              onTap: () => setSheetState(
                                () => activeFilter = DashboardFilter.all,
                              ),
                            ),
                            const SizedBox(width: AppSpacing.s8),
                            _FilterChipPill(
                              label: strings.underReviewLabel,
                              selected: activeFilter == DashboardFilter.pending,
                              onTap: () => setSheetState(
                                () => activeFilter = DashboardFilter.pending,
                              ),
                            ),
                            const SizedBox(width: AppSpacing.s8),
                            _FilterChipPill(
                              label: strings.statusInProgress,
                              selected:
                                  activeFilter == DashboardFilter.inProgress,
                              onTap: () => setSheetState(
                                () => activeFilter = DashboardFilter.inProgress,
                              ),
                            ),
                            const SizedBox(width: AppSpacing.s8),
                            _FilterChipPill(
                              label: strings.statusResolved,
                              selected: activeFilter == DashboardFilter.resolved,
                              onTap: () => setSheetState(
                                () => activeFilter = DashboardFilter.resolved,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: AppSpacing.s8),
                      Expanded(
                        child: filtered.isEmpty
                            ? Padding(
                                padding: const EdgeInsets.all(AppSpacing.s16),
                                child: EmptyStateCard(
                                  icon: LucideIcons.fileText,
                                  title: strings.noComplaintsYet,
                                  actionLabel: strings.fileNewReportTitle,
                                  onAction: () {
                                    Navigator.of(ctx).pop();
                                    _startNewComplaint();
                                  },
                                ),
                              )
                            : ListView.separated(
                                controller: scrollCtrl,
                                padding: const EdgeInsets.fromLTRB(
                                  AppSpacing.s16,
                                  AppSpacing.s4,
                                  AppSpacing.s16,
                                  AppSpacing.s24,
                                ),
                                itemCount: filtered.length,
                                separatorBuilder: (_, __) =>
                                    const SizedBox(height: AppSpacing.s12),
                                itemBuilder: (_, i) {
                                  final ticket = filtered[i];
                                  return GrievanceListCard(
                                    ticket: ticket,
                                    strings: strings,
                                    onTap: () {
                                      Navigator.of(ctx).pop();
                                      context.push(
                                        '/complaint/${ticket.ticketId}',
                                      );
                                    },
                                  );
                                },
                              ),
                      ),
                    ],
                  ),
                );
              },
            );
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final user = ref.watch(authProvider).user;
    final dashState = ref.watch(dashboardProvider);
    final summary = dashState.summary;

    return SafeArea(
      bottom: false,
      child: Column(
        children: [
          // Compact 58px Header Bar: Logo + Voice2Fix Wordmark & Tagline + Language + Bell
          AnimatedContainer(
            duration: AppMotion.fast,
            height: 58,
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.s16,
              AppSpacing.s4,
              AppSpacing.s12,
              AppSpacing.s4,
            ),
            decoration: BoxDecoration(
              color: colors.background,
              boxShadow: _isScrolled ? AppShadows.card(colors) : const [],
              border: _isScrolled
                  ? Border(bottom: BorderSide(color: colors.border))
                  : null,
            ),
            child: Row(
              children: [
                const Voice2FixLogoMark(
                  size: 36,
                  radius: AppRadius.md,
                ),
                const SizedBox(width: AppSpacing.s8),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Voice2FixWordmark(fontSize: 19),
                      Text(
                        strings.tagline,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.bodySmall?.copyWith(
                          fontSize: 10.5,
                          height: 1.15,
                        ),
                      ),
                    ],
                  ),
                ),
                const HeaderLanguagePill(),
                const SizedBox(width: AppSpacing.s4),
                NotificationBellButton(
                  unreadCount: dashState.unreadCount,
                  tooltip: strings.notificationsTitle,
                  onPressed: () => showNotificationsSheet(context),
                ),
              ],
            ),
          ),

          Expanded(
            child: RefreshIndicator(
              color: colors.primary,
              onRefresh: () => ref.read(dashboardProvider.notifier).refresh(),
              child: ListView(
                controller: _scrollController,
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.s16,
                  AppSpacing.s4,
                  AppSpacing.s16,
                  AppSpacing.s24,
                ),
                children: [
                  Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(
                        maxWidth: AppSpacing.maxTabletContentWidth,
                      ),
                      child: _buildBody(
                        context,
                        user,
                        dashState,
                        summary,
                        strings,
                      ),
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

  Widget _buildBody(
    BuildContext context,
    UserProfile? user,
    DashboardState dashState,
    DashboardSummary? summary,
    AppStrings strings,
  ) {
    final colors = context.appColors;

    if (dashState.isLoading && !dashState.hasLoadedOnce) {
      return const DashboardSkeleton();
    }

    if (dashState.errorMessage != null &&
        dashState.tickets.isEmpty &&
        summary == null) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ErrorRetryCard(
            message: dashState.errorMessage!,
            retryLabel: strings.retryLabel,
            onRetry: () => ref.read(dashboardProvider.notifier).refresh(),
          ),
          const SizedBox(height: AppSpacing.s16),
          PrimaryButton(
            label: strings.fileNewReportTitle,
            leadingIcon: LucideIcons.mic,
            onPressed: _startNewComplaint,
          ),
        ],
      );
    }

    final totalCount = summary?.total ?? dashState.tickets.length;
    final pendingCount = summary?.pending ?? 0;
    final inProgressCount = summary?.inProgress ?? 0;
    final underReviewCount = pendingCount + inProgressCount;
    final resolvedCount = summary?.resolved ?? 0;
    final filteredTickets = dashState.filteredTickets;
    final recentSlice = filteredTickets.take(3).toList(growable: false);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (dashState.errorMessage != null) ...[
          FeedbackBanner(
            message: dashState.errorMessage!,
            type: FeedbackBannerType.info,
          ),
          const SizedBox(height: AppSpacing.s8),
        ],

        // B. Welcome Card: compact rounded white card with initials avatar + chevron
        InkWell(
          onTap: _openProfileTab,
          borderRadius: BorderRadius.circular(AppRadius.lg),
          child: Container(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.s12,
              vertical: 10,
            ),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              border: Border.all(color: colors.border),
              boxShadow: AppShadows.card(colors),
            ),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 21,
                  backgroundColor: colors.primaryLight,
                  child: Text(
                    user?.initials ?? 'C',
                    style: context.appText.titleMedium?.copyWith(
                      color: colors.primary,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.s12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        strings.greetingForHour(
                          DateTime.now().hour,
                          _firstName(user?.fullName),
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.titleLarge?.copyWith(
                          fontSize: 17.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        strings.dashboardSubtitle,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.bodySmall,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Icon(
                  LucideIcons.chevronRight,
                  size: 18,
                  color: colors.textSecondary,
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 10),

        // C. Grievance Statistics: 3 equal horizontal cards
        Row(
          children: [
            Expanded(
              child: _StatGridTile(
                icon: LucideIcons.fileText,
                label: strings.reportsFiledLabel,
                count: totalCount,
                iconColor: colors.primary,
                iconBg: colors.primaryLight,
                selected: false,
                onTap: () {
                  ref
                      .read(dashboardProvider.notifier)
                      .setFilter(DashboardFilter.all);
                  _openTrackReportsSheet(DashboardFilter.all);
                },
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _StatGridTile(
                icon: LucideIcons.hourglass,
                label: strings.underReviewLabel,
                count: underReviewCount,
                iconColor: colors.warning,
                iconBg: colors.warningBg,
                selected: dashState.filter == DashboardFilter.pending ||
                    dashState.filter == DashboardFilter.inProgress,
                onTap: () {
                  ref
                      .read(dashboardProvider.notifier)
                      .setFilter(DashboardFilter.pending);
                  _openTrackReportsSheet(DashboardFilter.pending);
                },
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _StatGridTile(
                icon: LucideIcons.circleCheck,
                label: strings.statusResolved,
                count: resolvedCount,
                iconColor: colors.success,
                iconBg: colors.successBg,
                selected: dashState.filter == DashboardFilter.resolved,
                onTap: () {
                  ref
                      .read(dashboardProvider.notifier)
                      .setFilter(DashboardFilter.resolved);
                  _openTrackReportsSheet(DashboardFilter.resolved);
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),

        // D. Primary Action Cards: Blue ("File New Report") & Orange ("Track Existing Reports")
        _HeroActionCard(
          gradient: colors.brandGradient,
          accentIconColor: colors.primary,
          title: strings.fileNewReportTitle,
          subtitle: strings.fileNewReportSubtitle,
          icon: LucideIcons.mic,
          onTap: _startNewComplaint,
        ),
        const SizedBox(height: 10),
        _HeroActionCard(
          gradient: colors.secondaryGradient,
          accentIconColor: colors.secondary,
          title: strings.trackExistingReportsTitle,
          subtitle: strings.trackExistingReportsSubtitle,
          icon: LucideIcons.search,
          onTap: () => _openTrackReportsSheet(dashState.filter),
        ),

        // E. Discover & Learn: 3 equal compact side-by-side service cards (no overflow/scroll)
        if (_stage2Ready) ...[
          const SizedBox(height: AppSpacing.s16),
          Row(
            children: [
              Expanded(
                child: _SectionAccentHeader(
                  title: strings.discoverAndLearn,
                  accentColor: colors.primary,
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              InkWell(
                onTap: () => _openLearnGuide(
                  icon: LucideIcons.bookOpen,
                  iconColor: colors.primary,
                  iconBg: colors.primaryLight,
                  title: strings.learnSlaTitle,
                  subtitle: strings.learnSlaSubtitle,
                  body: strings.learnSlaBody,
                ),
                borderRadius: BorderRadius.circular(AppRadius.sm),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.s4,
                    vertical: 2,
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        strings.viewAllLabel,
                        style: context.appText.labelSmall?.copyWith(
                          fontSize: 12,
                          color: colors.primary,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(width: 2),
                      Icon(
                        LucideIcons.arrowRight,
                        size: 13,
                        color: colors.primary,
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.s8),
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(
                  child: _LearnGuideCard(
                    icon: LucideIcons.filePlus2,
                    iconColor: colors.primary,
                    iconBg: colors.primaryLight,
                    title: strings.learnDraftTitle,
                    caption: strings.learnDraftSubtitle,
                    onTap: () => _openLearnGuide(
                      icon: LucideIcons.filePlus2,
                      iconColor: colors.primary,
                      iconBg: colors.primaryLight,
                      title: strings.learnDraftTitle,
                      subtitle: strings.learnDraftSubtitle,
                      body: strings.learnDraftBody,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Expanded(
                  child: _LearnGuideCard(
                    icon: LucideIcons.info,
                    iconColor: colors.secondary,
                    iconBg: colors.secondarySoft,
                    title: strings.learnVoiceTitle,
                    caption: strings.learnVoiceSubtitle,
                    onTap: () => _openLearnGuide(
                      icon: LucideIcons.info,
                      iconColor: colors.secondary,
                      iconBg: colors.secondarySoft,
                      title: strings.learnVoiceTitle,
                      subtitle: strings.learnVoiceSubtitle,
                      body: strings.learnVoiceBody,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Expanded(
                  child: _LearnGuideCard(
                    icon: LucideIcons.bookOpen,
                    iconColor: colors.primary,
                    iconBg: colors.primaryLight,
                    title: strings.learnSlaTitle,
                    caption: strings.learnSlaSubtitle,
                    onTap: () => _openLearnGuide(
                      icon: LucideIcons.bookOpen,
                      iconColor: colors.primary,
                      iconBg: colors.primaryLight,
                      title: strings.learnSlaTitle,
                      subtitle: strings.learnSlaSubtitle,
                      body: strings.learnSlaBody,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],

        // F. Recent Complaints (latest 2-3 inside a grouped white card + View All link)
        const SizedBox(height: AppSpacing.s16),
        Row(
          children: [
            Expanded(
              child: _SectionAccentHeader(
                title: strings.recentComplaints,
                accentColor: colors.primary,
              ),
            ),
            const SizedBox(width: AppSpacing.s8),
            InkWell(
              onTap: () => _openTrackReportsSheet(dashState.filter),
              borderRadius: BorderRadius.circular(AppRadius.sm),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s4,
                  vertical: 2,
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      strings.viewAllLabel,
                      style: context.appText.labelSmall?.copyWith(
                        fontSize: 12,
                        color: colors.primary,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(width: 2),
                    Icon(
                      LucideIcons.arrowRight,
                      size: 13,
                      color: colors.primary,
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.s8),

        if (recentSlice.isEmpty)
          Container(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.s16,
              vertical: AppSpacing.s12,
            ),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              border: Border.all(color: colors.border),
              boxShadow: AppShadows.card(colors),
            ),
            child: Row(
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: colors.primaryLight,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(
                    LucideIcons.fileText,
                    size: 18,
                    color: colors.primary,
                  ),
                ),
                const SizedBox(width: AppSpacing.s12),
                Expanded(
                  child: Text(
                    strings.noComplaintsYet,
                    style: context.appText.bodyMedium?.copyWith(
                      color: colors.textPrimary,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
                TextButton(
                  onPressed: _startNewComplaint,
                  child: Text(strings.startComplaintCta),
                ),
              ],
            ),
          )
        else
          Container(
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              border: Border.all(color: colors.border),
              boxShadow: AppShadows.card(colors),
            ),
            clipBehavior: Clip.antiAlias,
            child: Column(
              children: [
                for (var i = 0; i < recentSlice.length; i++) ...[
                  if (i > 0) Divider(height: 1, thickness: 1, color: colors.border),
                  _CompactRecentComplaintRow(
                    ticket: recentSlice[i],
                    strings: strings,
                    onTap: () =>
                        context.push('/complaint/${recentSlice[i].ticketId}'),
                  ),
                ],
              ],
            ),
          ),
      ],
    );
  }
}

class _SectionAccentHeader extends StatelessWidget {
  const _SectionAccentHeader({
    required this.title,
    required this.accentColor,
  });

  final String title;
  final Color accentColor;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 3,
          height: 16,
          decoration: BoxDecoration(
            color: accentColor,
            borderRadius: BorderRadius.circular(2),
          ),
        ),
        const SizedBox(width: AppSpacing.s8),
        Flexible(
          child: Text(
            title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: context.appText.titleLarge?.copyWith(
              fontSize: 16.5,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
      ],
    );
  }
}

class _CompactRecentComplaintRow extends StatelessWidget {
  const _CompactRecentComplaintRow({
    required this.ticket,
    required this.strings,
    required this.onTap,
  });

  final GrievanceTicket ticket;
  final AppStrings strings;
  final VoidCallback onTap;

  IconData _categoryIcon() {
    final c = ticket.category.toLowerCase();
    if (c.contains('water') || c.contains('drain')) return LucideIcons.droplet;
    if (c.contains('health') || c.contains('sanitation') || c.contains('waste')) {
      return LucideIcons.users;
    }
    if (c.contains('road') || c.contains('pothole')) return LucideIcons.scale;
    return ticket.sensitive ? LucideIcons.shieldAlert : LucideIcons.fileCheck2;
  }

  String _formattedDate() {
    final dt = ticket.createdAt ?? ticket.updatedAt;
    if (dt == null) return '';
    return DateFormat('d MMM yyyy').format(dt.toLocal());
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final dateText = _formattedDate();
    final metaLine =
        dateText.isEmpty ? ticket.category : '${ticket.category} · $dateText';

    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.s12,
          vertical: 10,
        ),
        child: Row(
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(
                color: colors.primaryLight,
                shape: BoxShape.circle,
              ),
              child: Icon(_categoryIcon(), size: 17, color: colors.primary),
            ),
            const SizedBox(width: AppSpacing.s12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    ticket.ticketId,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.appText.titleMedium?.copyWith(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w700,
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                  ),
                  const SizedBox(height: 1),
                  Text(
                    metaLine,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.appText.bodySmall?.copyWith(fontSize: 12),
                  ),
                ],
              ),
            ),
            const SizedBox(width: AppSpacing.s8),
            StatusChip.fromStatus(ticket.status, strings),
            const SizedBox(width: AppSpacing.s4),
            Icon(
              LucideIcons.chevronRight,
              size: 16,
              color: colors.textSecondary,
            ),
          ],
        ),
      ),
    );
  }
}

class _HeroActionCard extends StatefulWidget {
  const _HeroActionCard({
    required this.gradient,
    required this.accentIconColor,
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.onTap,
  });

  final Gradient gradient;
  final Color accentIconColor;
  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback onTap;

  @override
  State<_HeroActionCard> createState() => _HeroActionCardState();
}

class _HeroActionCardState extends State<_HeroActionCard> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);

    return AnimatedScale(
      scale: _pressed && !disableAnim ? 0.98 : 1.0,
      duration: AppMotion.press,
      curve: Curves.easeInOut,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Material(
          color: Colors.transparent,
          child: Ink(
            decoration: BoxDecoration(
              gradient: widget.gradient,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              boxShadow: AppShadows.card(colors),
            ),
            child: InkWell(
              onTap: widget.onTap,
              onHighlightChanged: (active) {
                if (_pressed != active) {
                  setState(() => _pressed = active);
                }
              },
              borderRadius: BorderRadius.circular(AppRadius.lg),
              child: Stack(
                children: [
                  Positioned(
                    right: -20,
                    top: -24,
                    child: Container(
                      width: 96,
                      height: 96,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: colors.onPrimary.withValues(alpha: 0.08),
                      ),
                    ),
                  ),
                  ConstrainedBox(
                    constraints: const BoxConstraints(minHeight: 72),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.s16,
                        vertical: AppSpacing.s12,
                      ),
                      child: Row(
                        children: [
                          Container(
                            width: 42,
                            height: 42,
                            decoration: BoxDecoration(
                              color: colors.onPrimary.withValues(alpha: 0.2),
                              shape: BoxShape.circle,
                            ),
                            child: Icon(
                              widget.icon,
                              size: 20,
                              color: colors.onPrimary,
                            ),
                          ),
                          const SizedBox(width: AppSpacing.s12),
                          Container(
                            width: 1,
                            height: 32,
                            color: colors.onPrimary.withValues(alpha: 0.2),
                          ),
                          const SizedBox(width: AppSpacing.s12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Text(
                                  widget.title,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.appText.titleLarge?.copyWith(
                                    fontSize: 16.5,
                                    color: colors.onPrimary,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  widget.subtitle,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.appText.bodySmall?.copyWith(
                                    fontSize: 12.5,
                                    color: colors.onPrimary.withValues(alpha: 0.94),
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: AppSpacing.s8),
                          Container(
                            width: 28,
                            height: 28,
                            decoration: BoxDecoration(
                              color: colors.onPrimary,
                              shape: BoxShape.circle,
                            ),
                            child: Icon(
                              LucideIcons.chevronRight,
                              size: 16,
                              color: widget.accentIconColor,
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
      ),
    );
  }
}

class _LearnGuideCard extends StatelessWidget {
  const _LearnGuideCard({
    required this.icon,
    required this.iconColor,
    required this.iconBg,
    required this.title,
    required this.caption,
    required this.onTap,
  });

  final IconData icon;
  final Color iconColor;
  final Color iconBg;
  final String title;
  final String caption;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Material(
      color: colors.surface,
      borderRadius: BorderRadius.circular(AppRadius.lg),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Container(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.s8,
            vertical: 10,
          ),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.lg),
            border: Border.all(color: colors.border),
            boxShadow: AppShadows.card(colors),
          ),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 32,
                height: 32,
                decoration: BoxDecoration(
                  color: iconBg,
                  shape: BoxShape.circle,
                ),
                child: Icon(icon, size: 17, color: iconColor),
              ),
              const SizedBox(height: 6),
              Text(
                title,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: context.appText.titleMedium?.copyWith(
                  fontSize: 12.5,
                  height: 1.25,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 3),
              Text(
                caption,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: context.appText.bodySmall?.copyWith(
                  fontSize: 10.5,
                  height: 1.25,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatGridTile extends StatelessWidget {
  const _StatGridTile({
    required this.icon,
    required this.label,
    required this.count,
    required this.iconColor,
    required this.iconBg,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final int count;
  final Color iconColor;
  final Color iconBg;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

    return Material(
      color: colors.surface,
      borderRadius: BorderRadius.circular(AppRadius.lg),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Container(
          constraints: const BoxConstraints(minHeight: 84),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.s8,
            vertical: 10,
          ),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.lg),
            border: Border.all(
              color: selected ? colors.primary : colors.border,
              width: selected ? 1.5 : 1,
            ),
            boxShadow: AppShadows.card(colors),
          ),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 30,
                height: 30,
                decoration: BoxDecoration(
                  color: iconBg,
                  shape: BoxShape.circle,
                ),
                child: Icon(icon, size: 16, color: iconColor),
              ),
              const SizedBox(height: 6),
              Text(
                '$count',
                style: context.appText.displaySmall?.copyWith(
                  fontSize: 22,
                  height: 1.15,
                  fontWeight: FontWeight.w700,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
              const SizedBox(height: 2),
              Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: context.appText.labelSmall?.copyWith(
                  fontSize: 11,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _FilterChipPill extends StatelessWidget {
  const _FilterChipPill({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppRadius.full),
      child: AnimatedContainer(
        duration: AppMotion.fast,
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.s16,
          vertical: AppSpacing.s8,
        ),
        decoration: BoxDecoration(
          color: selected ? colors.primaryStrong : colors.surface,
          borderRadius: BorderRadius.circular(AppRadius.full),
          border: Border.all(
            color: selected ? colors.primaryStrong : colors.border,
          ),
        ),
        child: Text(
          label,
          style: context.appText.labelSmall?.copyWith(
            fontSize: 13,
            color: selected ? colors.onPrimary : colors.textSecondary,
          ),
        ),
      ),
    );
  }
}

/// Reusable grievance summary card shared between Dashboard & Profile History.
class GrievanceListCard extends StatelessWidget {
  const GrievanceListCard({
    super.key,
    required this.ticket,
    required this.strings,
    required this.onTap,
  });

  final GrievanceTicket ticket;
  final AppStrings strings;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

    return Material(
      color: colors.surface,
      borderRadius: BorderRadius.circular(AppRadius.lg),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: Container(
          padding: const EdgeInsets.all(AppSpacing.s16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.lg),
            border: Border.all(color: colors.border),
            boxShadow: AppShadows.card(colors),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: colors.primaryLight,
                  borderRadius: BorderRadius.circular(AppRadius.md),
                ),
                child: Icon(
                  ticket.sensitive
                      ? LucideIcons.shieldAlert
                      : LucideIcons.fileCheck2,
                  size: 20,
                  color: colors.primary,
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
                          child: Text(
                            ticket.ticketId,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: context.appText.labelSmall?.copyWith(
                              color: colors.primary,
                              fontWeight: FontWeight.w700,
                              fontFeatures: const [
                                FontFeature.tabularFigures(),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(width: AppSpacing.s8),
                        StatusChip.fromStatus(
                          ticket.status,
                          strings,
                        ),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.s4),
                    TranslatedText(
                      ticket.displayTitle,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.titleMedium,
                    ),
                    const SizedBox(height: AppSpacing.s4),
                    Wrap(
                      spacing: AppSpacing.s12,
                      runSpacing: AppSpacing.s4,
                      children: [
                        _MetaTag(
                          icon: LucideIcons.tag,
                          text: ticket.category,
                        ),
                        if (ticket.location.trim().isNotEmpty)
                          _MetaTag(
                            icon: LucideIcons.mapPin,
                            text: ticket.location,
                          ),
                        if (ticket.wasDisputed)
                          _MetaTag(
                            icon: LucideIcons.rotateCcw,
                            text: strings.statusReopened,
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              Icon(
                LucideIcons.chevronRight,
                size: 18,
                color: colors.textSecondary,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MetaTag extends StatelessWidget {
  const _MetaTag({
    required this.icon,
    required this.text,
  });

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 12, color: colors.textSecondary),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            text,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: context.appText.bodySmall,
          ),
        ),
      ],
    );
  }
}
