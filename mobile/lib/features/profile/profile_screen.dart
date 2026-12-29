import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/network/submission_sync_service.dart';
import '../../core/notifications/notification_service.dart';
import '../../core/storage/session_storage.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/notifications_sheet.dart';
import '../auth/auth_provider.dart';
import '../chat/chat_provider.dart';
import '../chat/offline_drafts_section.dart';
import '../dashboard/dashboard_provider.dart';
import '../dashboard/dashboard_screen.dart';
import '../shell/main_shell_screen.dart';

enum _ProfileSegment { info, history, updates }

/// Tab 2: Citizen Profile, Security (Change Email & Password Reset via Brevo),
/// Language & Theme Preferences, History, and Notification Channels.
class ProfileScreen extends ConsumerStatefulWidget {
  const ProfileScreen({super.key});

  @override
  ConsumerState<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends ConsumerState<ProfileScreen> {
  _ProfileSegment _segment = _ProfileSegment.info;
  final TextEditingController _historySearchController =
      TextEditingController();
  String _historyQuery = '';
  String? _statusMessage;
  FeedbackBannerType _statusType = FeedbackBannerType.success;

  @override
  void dispose() {
    _historySearchController.dispose();
    super.dispose();
  }

  void _selectSegment(_ProfileSegment next) {
    setState(() => _segment = next);
    if (next == _ProfileSegment.history || next == _ProfileSegment.updates) {
      ref.read(dashboardProvider.notifier).ensureLoaded();
    }
  }

  Future<void> _openEditProfileSheet(UserProfile user) async {
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (_) => HealthOsBottomSheetFrame(
        accent: AppScreenAccent.lavender,
        padding: EdgeInsets.zero,
        child: _EditProfileSheet(user: user),
      ),
    );

    if (saved == true && mounted) {
      setState(() {
        _statusMessage = 'Profile updated';
        _statusType = FeedbackBannerType.success;
      });
    }
  }

  Future<void> _openChangeEmailSheet() async {
    final strings = ref.read(stringsProvider);

    final changed = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (_) => const HealthOsBottomSheetFrame(
        accent: AppScreenAccent.lavender,
        padding: EdgeInsets.zero,
        child: _ChangeEmailSheet(),
      ),
    );

    if (changed == true && mounted) {
      setState(() {
        _statusMessage = strings.emailUpdatedSuccess;
        _statusType = FeedbackBannerType.success;
      });
    }
  }

  Future<void> _openResetPasswordSheet(String? email) async {
    final strings = ref.read(stringsProvider);

    final resetDone = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (_) => HealthOsBottomSheetFrame(
        accent: AppScreenAccent.lavender,
        padding: EdgeInsets.zero,
        child: _ResetPasswordSheet(initialEmail: email ?? ''),
      ),
    );

    if (resetDone == true && mounted) {
      setState(() {
        _statusMessage = strings.passwordUpdatedTitle;
        _statusType = FeedbackBannerType.success;
      });
    }
  }

  Future<void> _onLanguageChanged(AppLanguage next) async {
    await ref.read(localeProvider.notifier).setLanguage(next);
    if (ref.read(authProvider).isAuthenticated) {
      await ref
          .read(authProvider.notifier)
          .updateProfile(preferredLanguage: next.code);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final language = ref.watch(localeProvider);
    final authState = ref.watch(authProvider);
    final dashState = ref.watch(dashboardProvider);
    final user = authState.user;
    final safeBottom = MediaQuery.paddingOf(context).bottom;

    return HealthOsScreenBackground(
      accent: AppScreenAccent.blue,
      child: SafeArea(
        bottom: false,
        child: Column(
          children: [
            Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(
                  maxWidth: AppSpacing.maxMobileWidth,
                ),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                    AppSpacing.s20,
                    AppSpacing.s12,
                    AppSpacing.s20,
                    AppSpacing.s8,
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          strings.navProfile,
                          style: context.appText.headlineLarge,
                        ),
                      ),
                      const HeaderLanguagePill(),
                      const SizedBox(width: AppSpacing.s8),
                      NotificationBellButton(
                        unreadCount: dashState.unreadCount,
                        tooltip: strings.notificationsTitle,
                        onPressed: () => showNotificationsSheet(context),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Expanded(
              child: RefreshIndicator(
                color: colors.primary,
                onRefresh: () async {
                  await Future.wait<Object?>([
                    ref.read(authProvider.notifier).refreshProfile(),
                    ref.read(dashboardProvider.notifier).refresh(),
                    ref.read(offlineReliabilityProvider.notifier).refresh(),
                  ]);
                },
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(
                    AppSpacing.s20,
                    AppSpacing.s8,
                    AppSpacing.s20,
                    AppSpacing.dockClearance + safeBottom,
                  ),
                children: [
                  Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(
                        maxWidth: AppSpacing.maxMobileWidth,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (_statusMessage != null) ...[
                            FeedbackBanner(
                              message: _statusMessage!,
                              type: _statusType,
                            ),
                            const SizedBox(height: AppSpacing.s12),
                          ],

                          // Profile Hero Card (borderless white card + shadow-1)
                          HealthOsCard(
                            padding: const EdgeInsets.all(AppSpacing.s20),
                            child: Column(
                              children: [
                                CircleAvatar(
                                  radius: 36,
                                  backgroundColor: colors.accentSoft,
                                  child: Text(
                                    user?.initials ?? 'C',
                                    style:
                                        context.appText.headlineLarge?.copyWith(
                                      color: colors.accentInk,
                                    ),
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.s12),
                                Text(
                                  user?.fullName ?? strings.appName,
                                  textAlign: TextAlign.center,
                                  style: context.appText.headlineMedium,
                                ),
                                if (user != null &&
                                    user.mobileNumber.isNotEmpty) ...[
                                  const SizedBox(height: AppSpacing.s4),
                                  Text(
                                    user.mobileNumber,
                                    style: context.appText.bodyMedium?.copyWith(
                                      fontFeatures: const [
                                        FontFeature.tabularFigures(),
                                      ],
                                    ),
                                  ),
                                ],
                                if (user != null && user.email.isNotEmpty) ...[
                                  const SizedBox(height: 2),
                                  Row(
                                    mainAxisAlignment: MainAxisAlignment.center,
                                    children: [
                                      Flexible(
                                        child: Text(
                                          user.email,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: context.appText.bodySmall,
                                        ),
                                      ),
                                      if (user.emailVerified) ...[
                                        const SizedBox(width: 4),
                                        Icon(
                                          LucideIcons.badgeCheck,
                                          size: 14,
                                          color: colors.success,
                                        ),
                                      ],
                                    ],
                                  ),
                                ],
                                if (user != null) ...[
                                  const SizedBox(height: AppSpacing.s16),
                                  SecondaryButton(
                                    label: strings.editProfile,
                                    leadingIcon: LucideIcons.pencil,
                                    fullWidth: false,
                                    onPressed: () => _openEditProfileSheet(user),
                                  ),
                                ],
                              ],
                            ),
                          ),
                          const SizedBox(height: AppSpacing.s16),

                          // 3-Segment Selector: Info | History | Updates
                          Container(
                            padding: const EdgeInsets.all(AppSpacing.s4),
                            decoration: BoxDecoration(
                              color: colors.surfaceAlt,
                              borderRadius:
                                  BorderRadius.circular(AppRadius.full),
                            ),
                            child: Row(
                              children: [
                                _SegmentButton(
                                  label: strings.segmentInfo,
                                  selected: _segment == _ProfileSegment.info,
                                  onTap: () =>
                                      _selectSegment(_ProfileSegment.info),
                                ),
                                _SegmentButton(
                                  label: strings.segmentHistory,
                                  selected: _segment == _ProfileSegment.history,
                                  onTap: () =>
                                      _selectSegment(_ProfileSegment.history),
                                ),
                                _SegmentButton(
                                  label: strings.segmentUpdates,
                                  selected: _segment == _ProfileSegment.updates,
                                  onTap: () =>
                                      _selectSegment(_ProfileSegment.updates),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: AppSpacing.s16),

                          if (_segment == _ProfileSegment.info)
                            _buildInfoSegment(
                              context,
                              strings,
                              language,
                              user,
                            )
                          else if (_segment == _ProfileSegment.history)
                            _buildHistorySegment(context, strings, dashState)
                          else
                            _buildUpdatesSegment(
                              context,
                              strings,
                              user,
                              dashState,
                            ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInfoSegment(
    BuildContext context,
    AppStrings strings,
    AppLanguage language,
    UserProfile? user,
  ) {
    final colors = context.appColors;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Citizen Details
        HealthOsCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(strings.personalInfoTitle,
                  style: context.appText.titleMedium),
              const SizedBox(height: AppSpacing.s12),
              if (user?.pseudonym != null && user!.pseudonym!.isNotEmpty)
                _InfoTileRow(
                  icon: LucideIcons.shield,
                  label: strings.pseudonymLabel,
                  value: user.pseudonym!,
                ),
              _InfoTileRow(
                icon: LucideIcons.phone,
                label: strings.mobileLabel,
                value: user?.mobileNumber.isNotEmpty == true
                    ? user!.mobileNumber
                    : '—',
              ),
              _InfoTileRow(
                icon: LucideIcons.mail,
                label: strings.emailLabel,
                value: user?.email.isNotEmpty == true ? user!.email : '—',
              ),
              _InfoTileRow(
                icon: LucideIcons.badgeCheck,
                label: 'Account role',
                value: _formatRoleLabel(user?.role),
                isLast: true,
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s12),

        // Email & Security Card
        HealthOsCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                strings.accountSecurityTitle,
                style: context.appText.titleMedium,
              ),
              const SizedBox(height: AppSpacing.s12),
              _ActionRowTile(
                icon: LucideIcons.mail,
                title: strings.changeEmailActionTitle,
                subtitle: strings.changeEmailSubtitle,
                onTap: _openChangeEmailSheet,
              ),
              const Divider(height: AppSpacing.s16),
              _ActionRowTile(
                icon: LucideIcons.keyRound,
                title: strings.resetPasswordViaEmail,
                subtitle: strings.resetPasswordSubtitle,
                onTap: () => _openResetPasswordSheet(user?.email),
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s12),

        // Language Preferences Card
        HealthOsCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(strings.languageLabel, style: context.appText.titleMedium),
              const SizedBox(height: AppSpacing.s12),
              LanguageSegmentedSwitch(
                selected: language,
                onSelected: _onLanguageChanged,
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s20),

        // Sign out CTA
        OutlinedButton.icon(
          style: OutlinedButton.styleFrom(
            foregroundColor: colors.danger,
            backgroundColor: colors.surface,
            side: BorderSide(color: colors.danger.withValues(alpha: 0.45)),
            minimumSize: const Size.fromHeight(52),
            shape: const StadiumBorder(),
          ),
          onPressed: () async {
            await ref.read(authProvider.notifier).logout();
            if (context.mounted) {
              context.go('/login');
            }
          },
          icon: const Icon(LucideIcons.logOut, size: 18),
          label: Text(strings.signOut),
        ),
      ],
    );
  }

  Widget _buildHistorySegment(
    BuildContext context,
    AppStrings strings,
    DashboardState dashState,
  ) {
    final query = _historyQuery.trim().toLowerCase();
    final matches = dashState.tickets.where((t) {
      if (query.isEmpty) return true;
      return t.ticketId.toLowerCase().contains(query) ||
          t.category.toLowerCase().contains(query) ||
          t.location.toLowerCase().contains(query) ||
          t.displayTitle.toLowerCase().contains(query);
    }).toList(growable: false);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AppTextField(
          hintText: strings.searchHistoryHint,
          controller: _historySearchController,
          prefixIcon: LucideIcons.search,
          onChanged: (v) => setState(() => _historyQuery = v),
        ),
        const SizedBox(height: AppSpacing.s16),
        OfflineDraftsSection(
          onContinueDraft: (record) {
            ref.read(chatProvider.notifier).restoreOfflineDraft(record);
            ref.read(shellTabIndexProvider.notifier).setTab(2);
          },
        ),
        if (dashState.isLoading && !dashState.hasLoadedOnce)
          const ListSkeleton(count: 3)
        else if (dashState.errorMessage != null && !dashState.hasLoadedOnce)
          ErrorRetryCard(
            message: dashState.errorMessage!,
            retryLabel: strings.retryLabel,
            onRetry: () => ref.read(dashboardProvider.notifier).refresh(),
          )
        else if (matches.isEmpty)
          EmptyStateCard(
            icon: LucideIcons.history,
            title: strings.noComplaintsYet,
          )
        else
          ...matches.map(
            (ticket) => Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.s12),
              child: GrievanceListCard(
                ticket: ticket,
                strings: strings,
                onTap: () => context.push('/complaint/${ticket.ticketId}'),
              ),
            ),
          ),
      ],
    );
  }

  Widget _buildUpdatesSegment(
    BuildContext context,
    AppStrings strings,
    UserProfile? user,
    DashboardState dashState,
  ) {
    final colors = context.appColors;
    final authState = ref.watch(authProvider);
    final channels = Map<String, dynamic>.from(user?.channels ?? const {});
    final pushOn = channels['push'] != false;
    final emailOn = channels['email'] != false;
    final whatsappOn = channels['whatsapp'] == true;

    Future<void> toggleChannel(String key, bool val) async {
      final messenger = ScaffoldMessenger.of(context);
      final updated = <String, dynamic>{...channels, key: val};
      final ok = await ref
          .read(authProvider.notifier)
          .updateProfile(channels: updated);
      if (!mounted) return;
      if (!ok) {
        final err =
            ref.read(authProvider).errorMessage ?? strings.errUnexpected;
        setState(() {
          _statusMessage = err;
          _statusType = FeedbackBannerType.error;
        });
        messenger
          ..hideCurrentSnackBar()
          ..showSnackBar(
            SnackBar(content: Text(err)),
          );
      }
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        HealthOsCard(
          child: Material(
            type: MaterialType.transparency,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  strings.notificationChannelsTitle,
                  style: context.appText.titleMedium,
                ),
                const SizedBox(height: AppSpacing.s8),
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  activeTrackColor: colors.accent,
                  title: Text(strings.pushAlerts,
                      style: context.appText.titleMedium),
                  value: pushOn,
                  onChanged: authState.isLoading
                      ? null
                      : (v) => toggleChannel('push', v),
                ),
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  activeTrackColor: colors.accent,
                  title: Text(strings.emailAlerts,
                      style: context.appText.titleMedium),
                  value: emailOn,
                  onChanged: authState.isLoading
                      ? null
                      : (v) => toggleChannel('email', v),
                ),
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  activeTrackColor: colors.accent,
                  title: Text(
                    strings.whatsappAlerts,
                    style: context.appText.titleMedium,
                  ),
                  value: whatsappOn,
                  onChanged: authState.isLoading
                      ? null
                      : (v) => toggleChannel('whatsapp', v),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.s16),
        Row(
          children: [
            Expanded(
              child: Text(
                strings.notificationsTitle,
                style: context.appText.titleLarge,
              ),
            ),
            StatusChip(
              label:
                  ref.watch(citizenRealtimeProvider) ? 'Live stream' : 'Synced',
              variant: ref.watch(citizenRealtimeProvider)
                  ? StatusChipVariant.resolved
                  : StatusChipVariant.neutral,
              icon: LucideIcons.bell,
            ),
            if (dashState.unreadCount > 0) ...[
              const SizedBox(width: AppSpacing.s8),
              TextButton(
                onPressed: () => ref
                    .read(dashboardProvider.notifier)
                    .markAllNotificationsRead(),
                child: Text(
                  strings.markAllRead,
                  style: context.appText.labelSmall?.copyWith(
                    color: colors.primary,
                  ),
                ),
              ),
            ],
          ],
        ),
        const SizedBox(height: AppSpacing.s8),
        if (dashState.notifications.isEmpty)
          EmptyStateCard(
            icon: LucideIcons.bell,
            title: strings.noNotifications,
          )
        else
          ...dashState.notifications.map((n) {
            return Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.s8),
              child: InkWell(
                borderRadius: BorderRadius.circular(AppRadius.md),
                onTap: () {
                  ref
                      .read(dashboardProvider.notifier)
                      .markNotificationRead(n.id);
                  if (n.ticketId != null && n.ticketId!.isNotEmpty) {
                    context.push('/complaint/${n.ticketId}');
                  }
                },
                child: Container(
                  padding: const EdgeInsets.all(AppSpacing.s12),
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    border: Border.all(
                      color: n.unread ? colors.primary : colors.border,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      TranslatedText(
                        n.title,
                        style: context.appText.titleMedium,
                      ),
                      if (n.body.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.s4),
                        TranslatedText(
                          n.body,
                          style: context.appText.bodySmall,
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            );
          }),
      ],
    );
  }
}

class _SegmentButton extends StatelessWidget {
  const _SegmentButton({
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
    return Expanded(
      child: GestureDetector(
        onTap: onTap,
        child: AnimatedContainer(
          duration: AppMotion.fast,
          padding: const EdgeInsets.symmetric(vertical: AppSpacing.s12),
          decoration: BoxDecoration(
            color: selected ? colors.emphasis : Colors.transparent,
            borderRadius: BorderRadius.circular(AppRadius.full),
          ),
          alignment: Alignment.center,
          child: Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: context.appText.labelMedium?.copyWith(
              fontSize: 13,
              color: selected ? HealthOsTokens.onDark : colors.textSecondary,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
      ),
    );
  }
}

class _InfoTileRow extends StatelessWidget {
  const _InfoTileRow({
    required this.icon,
    required this.label,
    required this.value,
    this.isLast = false,
  });

  final IconData icon;
  final String label;
  final String value;
  final bool isLast;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Padding(
      padding: EdgeInsets.only(bottom: isLast ? 0 : AppSpacing.s12),
      child: Row(
        children: [
          Icon(icon, size: 18, color: colors.textSecondary),
          const SizedBox(width: AppSpacing.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: context.appText.bodySmall),
                Text(
                  value,
                  style: context.appText.bodyLarge?.copyWith(
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _ActionRowTile extends StatelessWidget {
  const _ActionRowTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.s4),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: colors.primaryLight,
                borderRadius: BorderRadius.circular(AppRadius.md),
              ),
              child: Icon(icon, size: 18, color: colors.primary),
            ),
            const SizedBox(width: AppSpacing.s12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: context.appText.titleMedium),
                  const SizedBox(height: 2),
                  Text(subtitle, style: context.appText.bodySmall),
                ],
              ),
            ),
            Icon(LucideIcons.chevronRight,
                size: 18, color: colors.textSecondary),
          ],
        ),
      ),
    );
  }
}

class _EditProfileSheet extends ConsumerStatefulWidget {
  const _EditProfileSheet({required this.user});

  final UserProfile user;

  @override
  ConsumerState<_EditProfileSheet> createState() => _EditProfileSheetState();
}

class _EditProfileSheetState extends ConsumerState<_EditProfileSheet> {
  late final TextEditingController _nameController;
  late final TextEditingController _mobileController;
  String? _validationError;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.user.fullName);
    _mobileController = TextEditingController(text: widget.user.mobileNumber);
  }

  @override
  void dispose() {
    _nameController.dispose();
    _mobileController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          AppSpacing.s20,
          AppSpacing.s16,
          AppSpacing.s20,
          MediaQuery.viewInsetsOf(context).bottom + AppSpacing.s20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(strings.editProfile, style: context.appText.headlineMedium),
            const SizedBox(height: AppSpacing.s16),
            if (_validationError != null) ...[
              FeedbackBanner(
                message: _validationError!,
                type: FeedbackBannerType.error,
              ),
              const SizedBox(height: AppSpacing.s12),
            ],
            AppTextField(
              label: strings.fullNameLabel,
              hintText: strings.fullNameHint,
              controller: _nameController,
              prefixIcon: LucideIcons.user,
              textCapitalization: TextCapitalization.words,
              enabled: !authState.isLoading,
            ),
            const SizedBox(height: AppSpacing.s12),
            AppTextField(
              label: strings.mobileLabel,
              hintText: strings.mobileHint,
              controller: _mobileController,
              prefixIcon: LucideIcons.phone,
              keyboardType: TextInputType.phone,
              enabled: !authState.isLoading,
              inputFormatters: <TextInputFormatter>[
                FilteringTextInputFormatter.allow(RegExp(r'[0-9+\s\-()]')),
                LengthLimitingTextInputFormatter(20),
              ],
            ),
            const SizedBox(height: AppSpacing.s20),
            PrimaryButton(
              label: strings.saveChanges,
              isLoading: authState.isLoading,
              onPressed: () async {
                final name = _nameController.text.trim();
                final mobile = _mobileController.text.trim();
                if (name.length < 2) {
                  setState(
                      () => _validationError = strings.errFullNameTooShort);
                  return;
                }
                final stripped = mobile.replaceAll(RegExp(r'[\s\-()]'), '');
                final digitsOnly =
                    stripped.startsWith('+') ? stripped.substring(1) : stripped;
                if (!RegExp(r'^[0-9]{10,15}$').hasMatch(digitsOnly)) {
                  setState(() => _validationError = strings.errMobileInvalid);
                  return;
                }
                final ok = await ref.read(authProvider.notifier).updateProfile(
                      fullName: name,
                      mobileNumber: stripped,
                    );
                if (!context.mounted) return;
                if (ok) {
                  Navigator.of(context).pop(true);
                } else {
                  setState(() {
                    _validationError = ref.read(authProvider).errorMessage ??
                        strings.errUnexpected;
                  });
                }
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _ChangeEmailSheet extends ConsumerStatefulWidget {
  const _ChangeEmailSheet();

  @override
  ConsumerState<_ChangeEmailSheet> createState() => _ChangeEmailSheetState();
}

class _ChangeEmailSheetState extends ConsumerState<_ChangeEmailSheet> {
  final TextEditingController _currentPasswordController =
      TextEditingController();
  final TextEditingController _newEmailController = TextEditingController();
  bool _obscurePassword = true;
  String? _errorMsg;

  @override
  void dispose() {
    _currentPasswordController.dispose();
    _newEmailController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          AppSpacing.s20,
          AppSpacing.s16,
          AppSpacing.s20,
          MediaQuery.viewInsetsOf(context).bottom + AppSpacing.s20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              strings.changeEmailActionTitle,
              style: context.appText.headlineMedium,
            ),
            const SizedBox(height: AppSpacing.s4),
            Text(strings.changeEmailSubtitle, style: context.appText.bodySmall),
            const SizedBox(height: AppSpacing.s16),
            if (_errorMsg != null) ...[
              FeedbackBanner(
                message: _errorMsg!,
                type: FeedbackBannerType.error,
              ),
              const SizedBox(height: AppSpacing.s12),
            ],
            AppTextField(
              label: strings.newEmailLabel,
              hintText: strings.emailHint,
              controller: _newEmailController,
              prefixIcon: LucideIcons.mail,
              keyboardType: TextInputType.emailAddress,
              enabled: !authState.isLoading,
            ),
            const SizedBox(height: AppSpacing.s12),
            AppTextField(
              label: strings.currentPasswordLabel,
              hintText: strings.passwordHint,
              controller: _currentPasswordController,
              prefixIcon: LucideIcons.lock,
              obscureText: _obscurePassword,
              enabled: !authState.isLoading,
              suffix: IconButton(
                tooltip: _obscurePassword
                    ? strings.showPasswordLabel
                    : strings.hidePasswordLabel,
                constraints: const BoxConstraints(
                  minWidth: AppSpacing.minTouchTarget,
                  minHeight: AppSpacing.minTouchTarget,
                ),
                icon: Icon(
                  _obscurePassword ? LucideIcons.eye : LucideIcons.eyeOff,
                  size: 18,
                  color: colors.textSecondary,
                ),
                onPressed: () =>
                    setState(() => _obscurePassword = !_obscurePassword),
              ),
            ),
            const SizedBox(height: AppSpacing.s20),
            PrimaryButton(
              label: strings.changeEmailActionTitle,
              isLoading: authState.isLoading,
              onPressed: () async {
                final email = _newEmailController.text.trim();
                final pwd = _currentPasswordController.text;
                if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(email)) {
                  setState(() => _errorMsg = strings.errEmailInvalid);
                  return;
                }
                if (pwd.isEmpty) {
                  setState(() => _errorMsg = strings.errPasswordRequired);
                  return;
                }
                final ok = await ref.read(authProvider.notifier).changeEmail(
                      newEmail: email,
                      currentPassword: pwd,
                    );
                if (!context.mounted) return;
                if (ok) {
                  Navigator.of(context).pop(true);
                } else {
                  setState(() {
                    _errorMsg = ref.read(authProvider).errorMessage ??
                        strings.errUnexpected;
                  });
                }
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _ResetPasswordSheet extends ConsumerStatefulWidget {
  const _ResetPasswordSheet({required this.initialEmail});

  final String initialEmail;

  @override
  ConsumerState<_ResetPasswordSheet> createState() =>
      _ResetPasswordSheetState();
}

class _ResetPasswordSheetState extends ConsumerState<_ResetPasswordSheet> {
  late final TextEditingController _emailCtrl;
  final TextEditingController _codeCtrl = TextEditingController();
  final TextEditingController _passCtrl = TextEditingController();
  final TextEditingController _confirmPassCtrl = TextEditingController();
  String? _infoMsg;
  String? _errorMsg;
  bool _stepCode = false;
  bool _obscureNew = true;
  bool _obscureConfirm = true;
  int _cooldownSeconds = 0;
  Timer? _cooldownTimer;

  @override
  void initState() {
    super.initState();
    _emailCtrl = TextEditingController(text: widget.initialEmail);
  }

  @override
  void dispose() {
    _cooldownTimer?.cancel();
    _emailCtrl.dispose();
    _codeCtrl.dispose();
    _passCtrl.dispose();
    _confirmPassCtrl.dispose();
    super.dispose();
  }

  void _startCooldown() {
    _cooldownTimer?.cancel();
    setState(() => _cooldownSeconds = 30);
    _cooldownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      if (_cooldownSeconds <= 1) {
        timer.cancel();
        setState(() => _cooldownSeconds = 0);
      } else {
        setState(() => _cooldownSeconds -= 1);
      }
    });
  }

  Future<void> _sendCode() async {
    final strings = ref.read(stringsProvider);
    final addr = _emailCtrl.text.trim();
    if (addr.isEmpty) {
      setState(() => _errorMsg = strings.errEmailRequired);
      return;
    }
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(addr)) {
      setState(() => _errorMsg = strings.errEmailInvalid);
      return;
    }
    final result = await ref
        .read(authProvider.notifier)
        .forgotPassword(email: addr);
    if (!mounted) return;
    if (result.success) {
      _startCooldown();
      setState(() {
        _errorMsg = null;
        _stepCode = true;
        _infoMsg =
            'If an account exists for $addr, a verification code has been sent. Check your inbox or spam folder.';
      });
    } else {
      setState(() => _errorMsg = result.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          AppSpacing.s20,
          AppSpacing.s16,
          AppSpacing.s20,
          MediaQuery.viewInsetsOf(context).bottom + AppSpacing.s20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              strings.resetPasswordViaEmail,
              style: context.appText.headlineMedium,
            ),
            const SizedBox(height: AppSpacing.s4),
            Text(strings.resetPasswordSubtitle,
                style: context.appText.bodySmall),
            const SizedBox(height: AppSpacing.s16),
            if (_infoMsg != null) ...[
              FeedbackBanner(
                message: _infoMsg!,
                type: FeedbackBannerType.info,
              ),
              const SizedBox(height: AppSpacing.s12),
            ],
            if (_errorMsg != null) ...[
              FeedbackBanner(
                message: _errorMsg!,
                type: FeedbackBannerType.error,
              ),
              const SizedBox(height: AppSpacing.s12),
            ],
            AppTextField(
              label: strings.emailLabel,
              hintText: strings.emailHint,
              controller: _emailCtrl,
              prefixIcon: LucideIcons.mail,
              keyboardType: TextInputType.emailAddress,
              enabled: !_stepCode && !authState.isLoading,
            ),
            if (_stepCode) ...[
              const SizedBox(height: AppSpacing.s12),
              AutofillGroup(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    AppTextField(
                      label: strings.verificationCodeLabel,
                      hintText: strings.verificationCodeHint,
                      controller: _codeCtrl,
                      prefixIcon: LucideIcons.keyRound,
                      autofillHints: const <String>[AutofillHints.oneTimeCode],
                      enabled: !authState.isLoading,
                    ),
                    const SizedBox(height: AppSpacing.s12),
                    AppTextField(
                      label: strings.newPasswordLabel,
                      hintText: strings.passwordRuleHint,
                      controller: _passCtrl,
                      prefixIcon: LucideIcons.lock,
                      obscureText: _obscureNew,
                      autofillHints: const <String>[AutofillHints.newPassword],
                      enabled: !authState.isLoading,
                      suffix: IconButton(
                        tooltip: _obscureNew
                            ? strings.showPasswordLabel
                            : strings.hidePasswordLabel,
                        constraints: const BoxConstraints(
                          minWidth: AppSpacing.minTouchTarget,
                          minHeight: AppSpacing.minTouchTarget,
                        ),
                        icon: Icon(
                          _obscureNew ? LucideIcons.eye : LucideIcons.eyeOff,
                          size: 18,
                          color: colors.textSecondary,
                        ),
                        onPressed: () =>
                            setState(() => _obscureNew = !_obscureNew),
                      ),
                    ),
                    const SizedBox(height: AppSpacing.s12),
                    AppTextField(
                      label: strings.confirmNewPasswordLabel,
                      hintText: strings.confirmPasswordHint,
                      controller: _confirmPassCtrl,
                      prefixIcon: LucideIcons.lock,
                      obscureText: _obscureConfirm,
                      autofillHints: const <String>[AutofillHints.newPassword],
                      enabled: !authState.isLoading,
                      suffix: IconButton(
                        tooltip: _obscureConfirm
                            ? strings.showPasswordLabel
                            : strings.hidePasswordLabel,
                        constraints: const BoxConstraints(
                          minWidth: AppSpacing.minTouchTarget,
                          minHeight: AppSpacing.minTouchTarget,
                        ),
                        icon: Icon(
                          _obscureConfirm
                              ? LucideIcons.eye
                              : LucideIcons.eyeOff,
                          size: 18,
                          color: colors.textSecondary,
                        ),
                        onPressed: () =>
                            setState(() => _obscureConfirm = !_obscureConfirm),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.s16),
            if (!_stepCode) ...[
              PrimaryButton(
                label: strings.sendResetCodeButton,
                isLoading: authState.isLoading,
                onPressed: _sendCode,
              ),
              const SizedBox(height: AppSpacing.s8),
              SecondaryButton(
                label: strings.alreadyHaveCodeAction,
                onPressed: authState.isLoading
                    ? null
                    : () {
                        final addr = _emailCtrl.text;
                        Navigator.of(context).pop(false);
                        context.push('/forgot-password', extra: addr);
                      },
              ),
            ] else ...[
              PrimaryButton(
                label: strings.updatePasswordButton,
                isLoading: authState.isLoading,
                onPressed: () async {
                  if (_codeCtrl.text.trim().length < 4) {
                    setState(() => _errorMsg = strings.errCodeInvalid);
                    return;
                  }
                  if (_passCtrl.text.length < 8) {
                    setState(() => _errorMsg = strings.errPasswordMinLength);
                    return;
                  }
                  if (_confirmPassCtrl.text.isEmpty) {
                    setState(
                      () => _errorMsg = strings.errConfirmPasswordRequired,
                    );
                    return;
                  }
                  if (_confirmPassCtrl.text != _passCtrl.text) {
                    setState(() => _errorMsg = strings.errPasswordMismatch);
                    return;
                  }
                  final ok =
                      await ref.read(authProvider.notifier).resetPassword(
                            email: _emailCtrl.text.trim(),
                            code: _codeCtrl.text.trim(),
                            newPassword: _passCtrl.text,
                          );
                  if (!context.mounted) return;
                  if (ok) {
                    _cooldownTimer?.cancel();
                    Navigator.of(context).pop(true);
                  } else {
                    setState(() {
                      _errorMsg = ref.read(authProvider).errorMessage ??
                          strings.errUnexpected;
                    });
                  }
                },
              ),
              const SizedBox(height: AppSpacing.s8),
              Center(
                child: TextButton.icon(
                  style: TextButton.styleFrom(
                    minimumSize: const Size(
                      AppSpacing.minTouchTarget,
                      AppSpacing.minTouchTarget,
                    ),
                  ),
                  onPressed: authState.isLoading || _cooldownSeconds > 0
                      ? null
                      : _sendCode,
                  icon: Icon(
                    LucideIcons.refreshCw,
                    size: 16,
                    color: _cooldownSeconds > 0
                        ? colors.textDisabled
                        : colors.primary,
                  ),
                  label: Text(
                    _cooldownSeconds > 0
                        ? strings.resendCooldown(_cooldownSeconds)
                        : strings.resendCodeButton,
                    style: context.appText.bodyMedium?.copyWith(
                      color: _cooldownSeconds > 0
                          ? colors.textDisabled
                          : colors.primary,
                      fontWeight: FontWeight.w600,
                      fontSize: 13,
                    ),
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

String _formatRoleLabel(String? role) {
  final normalized = (role ?? 'citizen').trim().toLowerCase();
  if (normalized.isEmpty || normalized == 'citizen') return 'Citizen';
  return normalized
      .split(RegExp(r'[_\s]+'))
      .where((p) => p.isNotEmpty)
      .map((p) => '${p[0].toUpperCase()}${p.substring(1)}')
      .join(' ');
}
