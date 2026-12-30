import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/network/submission_sync_service.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/notifications_sheet.dart';
import '../auth/auth_provider.dart';
import '../chat/chat_provider.dart';
import '../chat/modify_draft_screen.dart';
import '../chat/offline_drafts_section.dart';
import '../shell/main_shell_screen.dart';
import 'dashboard_models.dart';
import 'dashboard_provider.dart';
import 'speak_home_section.dart';

enum DashboardViewMode { overview, reportsPlan }

/// HealthOS-styled Dashboard screen supporting two modes:
/// - `overview` (Tab 0, Blue accent `#EEF2FD`): Hero glow orb, metric trio card,
///   voice check-in streak card, and latest grievances.
/// - `reportsPlan` (Tab 1, Lavender accent `#F0EAF6`): Segmented roadmap plan
///   with numbered amber step circles, status filter pills, and full tickets.
class DashboardScreen extends ConsumerStatefulWidget {
  const DashboardScreen({
    super.key,
    this.mode = DashboardViewMode.overview,
  });

  final DashboardViewMode mode;

  @override
  ConsumerState<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends ConsumerState<DashboardScreen> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      if (mounted) {
        ref.read(dashboardProvider.notifier).ensureLoaded();
      }
    });
  }

  Future<void> _onRefresh() async {
    await Future.wait<Object?>([
      ref.read(dashboardProvider.notifier).refresh(),
      ref.read(offlineReliabilityProvider.notifier).refresh(),
    ]);
  }

  void _goToVoiceIntake() {
    HapticFeedback.mediumImpact();
    ref.read(chatProvider.notifier).startNewSession();
    ref.read(shellTabIndexProvider.notifier).setTab(2);
  }

  void _openTextReport() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => const ModifyDraftScreen(
          draftId: null,
          initialMode: ModifyDraftMode.manual,
        ),
      ),
    );
  }

  void _goToReportsPlan(DashboardFilter filter) {
    HapticFeedback.selectionClick();
    ref.read(dashboardProvider.notifier).setFilter(filter);
    ref.read(shellTabIndexProvider.notifier).setTab(1);
  }

  Future<void> _openLearnGuide({
    required IconData icon,
    required String overline,
    required String title,
    required String body,
    required String ctaLabel,
  }) async {
    HapticFeedback.selectionClick();
    final strings = ref.read(stringsProvider);
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (sheetCtx) {
        return HealthOsBottomSheetFrame(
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
                  Container(
                    width: 40,
                    height: 40,
                    decoration: const BoxDecoration(
                      color: HealthOsTokens.lav100,
                      shape: BoxShape.circle,
                    ),
                    child: Icon(icon, size: 20, color: HealthOsTokens.lav700),
                  ),
                  const SizedBox(width: AppSpacing.s12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          overline.toUpperCase(),
                          style: sheetCtx.appText.labelSmall,
                        ),
                        const SizedBox(height: 2),
                        Text(
                          title,
                          style: sheetCtx.appText.titleLarge?.copyWith(
                            color: HealthOsTokens.plum900,
                          ),
                        ),
                      ],
                    ),
                  ),
                  HealthOsCircleIconButton(
                    icon: LucideIcons.x,
                    tooltip: strings.closeLabel,
                    onPressed: () => Navigator.of(sheetCtx).pop(),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.s16),
              HealthOsCard(
                radius: AppRadius.md,
                child: Text(
                  body,
                  style: sheetCtx.appText.bodyLarge,
                ),
              ),
              const SizedBox(height: AppSpacing.s20),
              PrimaryButton(
                label: ctaLabel,
                leadingIcon: LucideIcons.mic,
                onPressed: () {
                  Navigator.of(sheetCtx).pop();
                  _goToVoiceIntake();
                },
              ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final user = ref.watch(authProvider.select((s) => s.user));
    final dashState = ref.watch(dashboardProvider);

    final isPlan = widget.mode == DashboardViewMode.reportsPlan;
    final accent = isPlan ? AppScreenAccent.lavender : AppScreenAccent.blue;

    return HealthOsScreenBackground(
      accent: accent,
      child: SafeArea(
        bottom: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(
              maxWidth: AppSpacing.maxMobileWidth,
            ),
            child: RefreshIndicator(
              onRefresh: _onRefresh,
              notificationPredicate: (notification) => notification.depth <= 1,
              color: isPlan ? HealthOsTokens.lav700 : HealthOsTokens.blue600,
              backgroundColor: HealthOsTokens.bgSurface,
              child: isPlan
                  ? _buildReportsPlanView(context, strings, dashState)
                  : _buildOverviewView(context, strings, user, dashState),
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildOverviewView(
    BuildContext context,
    AppStrings strings,
    dynamic user,
    DashboardState dashState,
  ) {
    final firstName = (user?.fullName ?? '').toString().trim().isNotEmpty
        ? (user!.fullName as String).trim().split(RegExp(r'\s+')).first
        : 'Citizen';
    final greeting = strings.greetingForHour(DateTime.now().hour, firstName);

    final summary = dashState.summary ??
        DashboardSummary(
          total: dashState.tickets.length,
          pending: dashState.tickets
              .where((t) =>
                  t.normalizedStatus == 'received' ||
                  t.normalizedStatus == 'pending')
              .length,
          inProgress: dashState.tickets
              .where((t) =>
                  t.normalizedStatus == 'assigned' ||
                  t.normalizedStatus == 'in_progress' ||
                  t.normalizedStatus == 'with_officer')
              .length,
          resolved: dashState.tickets
              .where((t) => t.isResolvedStage || t.isClosed)
              .length,
          severe: dashState.tickets.where((t) => t.isSevere).length,
          recentTickets: dashState.tickets,
          notifications: dashState.notifications,
        );

    final total = summary.total;
    final activeCount = summary.pending + summary.inProgress;
    final resolved = summary.resolved;

    final safeBottom = MediaQuery.of(context).padding.bottom;
    final isInitialLoading = dashState.isLoading && !dashState.hasLoadedOnce;

    if (isInitialLoading) {
      return const DashboardSkeleton();
    }

    if (dashState.errorMessage != null && !dashState.hasLoadedOnce) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.fromLTRB(
          AppSpacing.s20,
          AppSpacing.s24,
          AppSpacing.s20,
          AppSpacing.dockClearance + 64 + safeBottom,
        ),
        children: [
          _OverviewHeader(
            greeting: greeting,
            unreadCount: dashState.unreadCount,
            bellTooltip: strings.notificationsTitle,
          ),
          const SizedBox(height: AppSpacing.s24),
          ErrorRetryCard(
            message: dashState.errorMessage!,
            retryLabel: strings.retryLabel,
            onRetry: _onRefresh,
          ),
        ],
      );
    }

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.s20,
            AppSpacing.s12,
            AppSpacing.s20,
            AppSpacing.s12,
          ),
          child: _OverviewHeader(
            greeting: greeting,
            unreadCount: dashState.unreadCount,
            bellTooltip: strings.notificationsTitle,
          ),
        ),
        Expanded(
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: EdgeInsets.fromLTRB(
              AppSpacing.s20,
              0,
              AppSpacing.s20,
              AppSpacing.dockClearance + 64 + safeBottom,
            ),
            children: [

        // 2. One primary action, then every submission channel
        SpeakHero(strings: strings, onTap: _goToVoiceIntake),
        const SizedBox(height: AppSpacing.s12),
        ChannelGrid(
          strings: strings,
          onVoice: _goToVoiceIntake,
          onPhoto: () {
            _goToVoiceIntake();
            ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(content: Text(strings.photoNeedsDraft)),
            );
          },
          onText: _openTextReport,
        ),
        const SizedBox(height: AppSpacing.s24),

        // 3. Metric Trio Card (borderless white card with 4px blue progress bars)
        _MetricTrioCard(
          filedCount: total,
          activeCount: activeCount,
          resolvedCount: resolved,
          strings: strings,
          onTapMetric: _goToReportsPlan,
        ),
        const SizedBox(height: AppSpacing.s24),

        // 5. Recent Complaints preview
        Row(
          children: [
            Expanded(
              child: Text(
                strings.recentComplaints,
                style: context.appText.titleMedium,
              ),
            ),
            if (dashState.tickets.isNotEmpty)
              HealthOsChip(
                label: strings.viewAllLabel,
                variant: HealthOsChipVariant.outline,
                trailingIcon: LucideIcons.chevronRight,
                onTap: () => _goToReportsPlan(DashboardFilter.all),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.s12),
        if (dashState.tickets.isEmpty)
          EmptyStateCard(
            icon: LucideIcons.mic,
            title: strings.noComplaintsYet,
            actionLabel: strings.startComplaintCta,
            onAction: _goToVoiceIntake,
          )
        else
          for (final ticket in dashState.tickets.take(3)) ...[
            GrievanceListCard(
              ticket: ticket,
              strings: strings,
              onTap: () => context.push('/complaint/${ticket.ticketId}'),
            ),
            const SizedBox(height: AppSpacing.s12),
          ],
        const SizedBox(height: AppSpacing.s12),

        // 4. Help: the same plain-language guide as the reports tab
        HealthOsCard(
          radius: AppRadius.md,
          onTap: () => _openLearnGuide(
            icon: LucideIcons.info,
            overline: strings.aiVoiceAssistantLabel,
            title: strings.learnVoiceTitle,
            body: strings.learnVoiceBody,
            ctaLabel: strings.speakYourIssue,
          ),
          child: Row(
            children: [
              const Icon(LucideIcons.info, size: 20, color: HealthOsTokens.ink600),
              const SizedBox(width: AppSpacing.s12),
              Expanded(
                child: Text(strings.helpTitle, style: context.appText.titleSmall),
              ),
              const Icon(LucideIcons.chevronRight, size: 18, color: HealthOsTokens.ink500),
            ],
          ),
        ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildReportsPlanView(
    BuildContext context,
    AppStrings strings,
    DashboardState dashState,
  ) {
    final safeBottom = MediaQuery.of(context).padding.bottom;
    final filtered = dashState.filteredTickets;
    final summary = dashState.summary;

    final steps = <({
      int step,
      String overline,
      String title,
      String subtitle,
      String body,
      IconData icon,
    })>[
      (
        step: 1,
        overline: strings.aiVoiceAssistantLabel,
        title: strings.learnVoiceTitle,
        subtitle: strings.learnVoiceSubtitle,
        body: strings.learnVoiceBody,
        icon: LucideIcons.mic,
      ),
      (
        step: 2,
        overline: strings.aiDraftBadge,
        title: strings.learnDraftTitle,
        subtitle: strings.learnDraftSubtitle,
        body: strings.learnDraftBody,
        icon: LucideIcons.sparkles,
      ),
      (
        step: 3,
        overline: strings.statusResolved,
        title: strings.learnSlaTitle,
        subtitle: strings.learnSlaSubtitle,
        body: strings.learnSlaBody,
        icon: LucideIcons.shieldCheck,
      ),
    ];

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.s20,
            AppSpacing.s12,
            AppSpacing.s20,
            AppSpacing.s8,
          ),
          child: Row(
            children: [
              const Icon(
                LucideIcons.toggleRight,
                size: 20,
                color: HealthOsTokens.ink600,
              ),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Text(
                  '${filtered.length} ${strings.reportsFiledLabel}'
                      .toUpperCase(),
                  style: context.appText.labelSmall?.copyWith(
                    color: HealthOsTokens.ink600,
                  ),
                ),
              ),
              HealthOsCircleIconButton(
                icon: LucideIcons.refreshCw,
                tooltip: strings.retryLabel,
                onPressed: _onRefresh,
              ),
              const SizedBox(width: AppSpacing.s8),
              NotificationBellButton(
                unreadCount: dashState.unreadCount,
                tooltip: strings.notificationsTitle,
                onPressed: () => showNotificationsSheet(context),
              ),
            ],
          ),
        ),
        Expanded(
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: EdgeInsets.fromLTRB(
              AppSpacing.s20,
              AppSpacing.s4,
              AppSpacing.s20,
              AppSpacing.dockClearance + 64 + safeBottom,
            ),
            children: [
              Text(
                strings.myReportsTitle,
          style: context.appText.headlineLarge?.copyWith(
            color: HealthOsTokens.plum900,
          ),
        ),
        const SizedBox(height: AppSpacing.s8),
        Text(
          strings.trackExistingReportsSubtitle,
          style: context.appText.bodyMedium,
        ),
        const SizedBox(height: AppSpacing.s16),

        // Inline chips + Priority / Active badge row (Section 7.4)
        Wrap(
          spacing: AppSpacing.s8,
          runSpacing: AppSpacing.s8,
          children: [
            HealthOsChip(
              label: strings.startComplaintCta,
              variant: HealthOsChipVariant.dark,
              leadingIcon: LucideIcons.mic,
              onTap: _goToVoiceIntake,
            ),
            HealthOsChip(
              label:
                  '${summary?.inProgress ?? dashState.tickets.where((t) => t.normalizedStatus == 'in_progress').length} ${strings.statusInProgress}',
              variant: HealthOsChipVariant.statusLavender,
            ),
            HealthOsChip(
              label:
                  '${summary?.resolved ?? dashState.tickets.where((t) => t.isResolvedStage || t.isClosed).length} ${strings.statusResolved}',
              variant: HealthOsChipVariant.neutral,
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.s20),

        // Action Plan Step Card with connecting vertical timeline (Section 7.3)
        HealthOsCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      strings.discoverAndLearn,
                      style: context.appText.titleMedium,
                    ),
                  ),
                  const HealthOsChip(
                    label: '3 steps',
                    variant: HealthOsChipVariant.statusLavender,
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.s16),
              for (int i = 0; i < steps.length; i++)
                _PlanStepTimelineTile(
                  stepNumber: steps[i].step,
                  overline: steps[i].overline,
                  title: steps[i].title,
                  subtitle: steps[i].subtitle,
                  showConnectorBelow: i < steps.length - 1,
                  onTap: () => _openLearnGuide(
                    icon: steps[i].icon,
                    overline: steps[i].overline,
                    title: steps[i].title,
                    body: steps[i].body,
                    ctaLabel: strings.startComplaintCta,
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s20),

        OfflineDraftsSection(
          showWhenEmpty: false,
          onContinueDraft: (record) {
            ref.read(chatProvider.notifier).restoreOfflineDraft(record);
            ref.read(shellTabIndexProvider.notifier).setTab(2);
          },
        ),

        // Filter row + reports feed
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              _FilterChipPill(
                label: strings.filterAll,
                selected: dashState.filter == DashboardFilter.all,
                onTap: () => ref
                    .read(dashboardProvider.notifier)
                    .setFilter(DashboardFilter.all),
              ),
              const SizedBox(width: AppSpacing.s8),
              _FilterChipPill(
                label: strings.statusPending,
                selected: dashState.filter == DashboardFilter.pending,
                onTap: () => ref
                    .read(dashboardProvider.notifier)
                    .setFilter(DashboardFilter.pending),
              ),
              const SizedBox(width: AppSpacing.s8),
              _FilterChipPill(
                label: strings.statusInProgress,
                selected: dashState.filter == DashboardFilter.inProgress,
                onTap: () => ref
                    .read(dashboardProvider.notifier)
                    .setFilter(DashboardFilter.inProgress),
              ),
              const SizedBox(width: AppSpacing.s8),
              _FilterChipPill(
                label: strings.statusResolved,
                selected: dashState.filter == DashboardFilter.resolved,
                onTap: () => ref
                    .read(dashboardProvider.notifier)
                    .setFilter(DashboardFilter.resolved),
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s16),

        if (dashState.isLoading && !dashState.hasLoadedOnce)
          const ListSkeleton(count: 3)
        else if (dashState.errorMessage != null && !dashState.hasLoadedOnce)
          ErrorRetryCard(
            message: dashState.errorMessage!,
            retryLabel: strings.retryLabel,
            onRetry: _onRefresh,
          )
        else if (filtered.isEmpty)
          EmptyStateCard(
            icon: LucideIcons.fileSearch,
            title: strings.noComplaintsYet,
            actionLabel: strings.startComplaintCta,
            onAction: _goToVoiceIntake,
          )
        else
          for (final ticket in filtered) ...[
            GrievanceListCard(
              ticket: ticket,
              strings: strings,
              onTap: () => context.push('/complaint/${ticket.ticketId}'),
            ),
            const SizedBox(height: AppSpacing.s12),
          ],

        const SizedBox(height: AppSpacing.s12),
        // Bottom sticky-style paired action buttons (Section 7.8)
        Row(
          children: [
            Expanded(
              flex: 2,
              child: SecondaryButton(
                label: strings.navVoiceChat,
                onPressed: _goToVoiceIntake,
              ),
            ),
            const SizedBox(width: AppSpacing.s8),
            Expanded(
                    flex: 3,
                    child: PrimaryButton(
                      label: strings.fileNewReportTitle,
                      onPressed: _goToVoiceIntake,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _OverviewHeader extends StatelessWidget {
  const _OverviewHeader({
    required this.greeting,
    required this.unreadCount,
    required this.bellTooltip,
  });

  final String greeting;
  final int unreadCount;
  final String bellTooltip;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                greeting,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: context.appText.bodyMedium,
              ),
              const Voice2FixWordmark(fontSize: 28),
            ],
          ),
        ),
        const HeaderLanguagePill(),
        const SizedBox(width: AppSpacing.s8),
        NotificationBellButton(
          unreadCount: unreadCount,
          tooltip: bellTooltip,
          onPressed: () => showNotificationsSheet(context),
        ),
      ],
    );
  }
}

class _MetricTrioCard extends StatelessWidget {
  const _MetricTrioCard({
    required this.filedCount,
    required this.activeCount,
    required this.resolvedCount,
    required this.strings,
    required this.onTapMetric,
  });

  final int filedCount;
  final int activeCount;
  final int resolvedCount;
  final AppStrings strings;
  final ValueChanged<DashboardFilter> onTapMetric;

  @override
  Widget build(BuildContext context) {
    final safeTotal = math.max(1, filedCount);
    return HealthOsCard(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: _MetricTrioColumn(
              label: strings.reportsFiledLabel,
              value: '$filedCount',
              progress: filedCount > 0 ? 1.0 : 0.12,
              caption: strings.filterAll,
              onTap: () => onTapMetric(DashboardFilter.all),
            ),
          ),
          const SizedBox(width: AppSpacing.s16),
          Expanded(
            child: _MetricTrioColumn(
              label: strings.underReviewLabel,
              value: '$activeCount',
              progress: activeCount > 0
                  ? (activeCount / safeTotal).clamp(0.12, 1.0)
                  : 0.08,
              caption: strings.statusInProgress,
              onTap: () => onTapMetric(DashboardFilter.inProgress),
            ),
          ),
          const SizedBox(width: AppSpacing.s16),
          Expanded(
            child: _MetricTrioColumn(
              label: strings.statusResolved,
              value: '$resolvedCount',
              progress: resolvedCount > 0
                  ? (resolvedCount / safeTotal).clamp(0.12, 1.0)
                  : 0.08,
              caption: strings.statusClosed,
              onTap: () => onTapMetric(DashboardFilter.resolved),
            ),
          ),
        ],
      ),
    );
  }
}

class _MetricTrioColumn extends StatelessWidget {
  const _MetricTrioColumn({
    required this.label,
    required this.value,
    required this.progress,
    required this.caption,
    required this.onTap,
  });

  final String label;
  final String value;
  final double progress;
  final String caption;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppRadius.xs),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: context.appText.titleSmall,
          ),
          const SizedBox(height: AppSpacing.s4),
          Text(
            value,
            style: context.appText.displaySmall,
          ),
          const SizedBox(height: AppSpacing.s8),
          ClipRRect(
            borderRadius: BorderRadius.circular(AppRadius.full),
            child: LinearProgressIndicator(
              value: progress,
              minHeight: 4,
              backgroundColor: HealthOsTokens.progressTrack,
              valueColor: AlwaysStoppedAnimation<Color>(colors.accent),
            ),
          ),
          const SizedBox(height: AppSpacing.s8),
          Text(
            caption,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: context.appText.bodySmall,
          ),
        ],
      ),
    );
  }
}

class _PlanStepTimelineTile extends StatelessWidget {
  const _PlanStepTimelineTile({
    required this.stepNumber,
    required this.overline,
    required this.title,
    required this.subtitle,
    required this.showConnectorBelow,
    required this.onTap,
  });

  final int stepNumber;
  final String overline;
  final String title;
  final String subtitle;
  final bool showConnectorBelow;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppRadius.sm),
      child: IntrinsicHeight(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(
              width: 28,
              child: Column(
                children: [
                  Container(
                    width: 28,
                    height: 28,
                    alignment: Alignment.center,
                    decoration: const BoxDecoration(
                      color: HealthOsTokens.amber100,
                      shape: BoxShape.circle,
                    ),
                    child: Text(
                      '$stepNumber',
                      style: context.appText.labelMedium?.copyWith(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: HealthOsTokens.amber700,
                      ),
                    ),
                  ),
                  if (showConnectorBelow)
                    Expanded(
                      child: Container(
                        width: 1,
                        margin: const EdgeInsets.symmetric(vertical: 4),
                        color: HealthOsTokens.borderHairline,
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(width: AppSpacing.s12),
            Expanded(
              child: Padding(
                padding: EdgeInsets.only(
                  bottom: showConnectorBelow ? AppSpacing.s16 : 0,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      overline.toUpperCase(),
                      style: context.appText.labelSmall,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      title,
                      style: context.appText.titleMedium,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      subtitle,
                      style: context.appText.bodyMedium,
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(width: AppSpacing.s8),
            const Padding(
              padding: EdgeInsets.only(top: 4),
              child: Icon(
                LucideIcons.chevronRight,
                size: 16,
                color: HealthOsTokens.ink500,
              ),
            ),
          ],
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
    return HealthOsChip(
      label: label,
      variant: selected
          ? HealthOsChipVariant.dark
          : HealthOsChipVariant.outline,
      onTap: () {
        HapticFeedback.selectionClick();
        onTap();
      },
    );
  }
}

/// Borderless white grievance list card styled in the HealthOS system.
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
    final dateLabel = ticket.createdAt != null
        ? DateFormat.MMMd().format(ticket.createdAt!)
        : null;

    return HealthOsCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Wrap(
                  spacing: AppSpacing.s8,
                  runSpacing: AppSpacing.s4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    HealthOsChip(
                      label: ticket.ticketId,
                      variant: HealthOsChipVariant.neutral,
                    ),
                    if (ticket.category.trim().isNotEmpty)
                      HealthOsChip(
                        label: ticket.category,
                        variant: HealthOsChipVariant.softAccent,
                      ),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.s8),
              StatusChip.fromStatus(ticket.status, strings),
            ],
          ),
          const SizedBox(height: AppSpacing.s12),
          TranslatedText(
            ticket.displayTitle,
            style: context.appText.titleMedium,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
          if (ticket.location.trim().isNotEmpty || dateLabel != null) ...[
            const SizedBox(height: AppSpacing.s8),
            Row(
              children: [
                if (ticket.location.trim().isNotEmpty) ...[
                  Icon(
                    LucideIcons.mapPin,
                    size: 14,
                    color: colors.textMuted,
                  ),
                  const SizedBox(width: 4),
                  Expanded(
                    child: TranslatedText(
                      ticket.location,
                      style: context.appText.bodySmall,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ] else
                  const Spacer(),
                if (dateLabel != null) ...[
                  Text(
                    dateLabel,
                    style: context.appText.bodySmall,
                  ),
                  const SizedBox(width: 4),
                ],
                Icon(
                  LucideIcons.chevronRight,
                  size: 16,
                  color: colors.textMuted,
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
