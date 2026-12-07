import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../auth/auth_provider.dart';

/// Phase 1 placeholder shell for `/app` (centre Voice Chat host route).
/// Mobile Phase 2 replaces this route with the full 3-tab bottom navigation
/// shell (Dashboard, raised centre Voice Chat mic, Profile, and Detail views).
class PlaceholderShellScreen extends ConsumerWidget {
  const PlaceholderShellScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final language = ref.watch(localeProvider);
    final themeMode = ref.watch(themeModeProvider);
    final authState = ref.watch(authProvider);
    final user = authState.user;

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(
        backgroundColor: colors.background,
        titleSpacing: AppSpacing.s16,
        title: const Row(
          children: [
            Voice2FixLogoMark(size: 32, radius: AppRadius.sm),
            SizedBox(width: AppSpacing.s8),
            Voice2FixWordmark(fontSize: 18),
          ],
        ),
        actions: [
          IconButton(
            tooltip: strings.signOut,
            constraints: const BoxConstraints(
              minWidth: AppSpacing.minTouchTarget,
              minHeight: AppSpacing.minTouchTarget,
            ),
            onPressed: () async {
              await ref.read(authProvider.notifier).logout();
              if (context.mounted) {
                context.go('/login');
              }
            },
            icon: Icon(
              LucideIcons.logOut,
              size: 20,
              color: colors.danger,
            ),
          ),
          const SizedBox(width: AppSpacing.s4),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(AppSpacing.s16),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(
                maxWidth: AppSpacing.maxTabletContentWidth,
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    padding: const EdgeInsets.all(AppSpacing.s16),
                    decoration: BoxDecoration(
                      color: colors.surface,
                      borderRadius: BorderRadius.circular(AppRadius.lg),
                      border: Border.all(color: colors.border),
                      boxShadow: AppShadows.card(colors),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            CircleAvatar(
                              radius: 24,
                              backgroundColor: colors.primaryLight,
                              child: Text(
                                user?.initials ?? 'C',
                                style: context.appText.titleMedium?.copyWith(
                                  color: colors.primary,
                                ),
                              ),
                            ),
                            const SizedBox(width: AppSpacing.s12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    user?.fullName ?? strings.appName,
                                    style: context.appText.titleLarge,
                                  ),
                                  const SizedBox(height: AppSpacing.s4),
                                  Text(
                                    user?.email ?? '',
                                    style: context.appText.bodyMedium,
                                  ),
                                  if (user != null &&
                                      user.mobileNumber.isNotEmpty)
                                    Text(
                                      user.mobileNumber,
                                      style: context.appText.bodySmall,
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: AppSpacing.s16),
                        StatusChip(
                          label: strings.citizenSessionReady,
                          variant: StatusChipVariant.resolved,
                        ),
                        const SizedBox(height: AppSpacing.s12),
                        Text(
                          strings.phase1ShellSubtitle,
                          style: context.appText.bodyMedium,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.s24),
                  Text(
                    strings.themeLabel,
                    style: context.appText.titleMedium,
                  ),
                  const SizedBox(height: AppSpacing.s8),
                  _ThemeModeSelector(
                    selected: themeMode,
                    strings: strings,
                    onSelected: (mode) {
                      ref.read(themeModeProvider.notifier).setThemeMode(mode);
                    },
                  ),
                  const SizedBox(height: AppSpacing.s24),
                  Text(
                    strings.languageLabel,
                    style: context.appText.titleMedium,
                  ),
                  const SizedBox(height: AppSpacing.s8),
                  LanguageSegmentedSwitch(
                    selected: language,
                    onSelected: (lang) {
                      ref.read(localeProvider.notifier).setLanguage(lang);
                    },
                  ),
                  const SizedBox(height: AppSpacing.s24),
                  SecondaryButton(
                    label: strings.signOut,
                    leadingIcon: LucideIcons.logOut,
                    onPressed: () async {
                      await ref.read(authProvider.notifier).logout();
                      if (context.mounted) {
                        context.go('/login');
                      }
                    },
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

class _ThemeModeSelector extends StatelessWidget {
  const _ThemeModeSelector({
    required this.selected,
    required this.strings,
    required this.onSelected,
  });

  final ThemeMode selected;
  final AppStrings strings;
  final ValueChanged<ThemeMode> onSelected;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final options = <({ThemeMode mode, String label, IconData icon})>[
      (
        mode: ThemeMode.system,
        label: strings.themeSystem,
        icon: LucideIcons.monitor,
      ),
      (
        mode: ThemeMode.light,
        label: strings.themeLight,
        icon: LucideIcons.sun,
      ),
      (
        mode: ThemeMode.dark,
        label: strings.themeDark,
        icon: LucideIcons.moon,
      ),
    ];

    return Container(
      padding: const EdgeInsets.all(AppSpacing.s4),
      decoration: BoxDecoration(
        color: colors.surfaceAlt,
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: colors.border),
      ),
      child: Row(
        children: options.map((opt) {
          final isActive = opt.mode == selected;
          return Expanded(
            child: InkWell(
              borderRadius: BorderRadius.circular(AppRadius.sm),
              onTap: () => onSelected(opt.mode),
              child: Container(
                constraints: const BoxConstraints(minHeight: 40),
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s8,
                  vertical: AppSpacing.s8,
                ),
                decoration: BoxDecoration(
                  color: isActive ? colors.primaryStrong : Colors.transparent,
                  borderRadius: BorderRadius.circular(AppRadius.sm),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      opt.icon,
                      size: 16,
                      color: isActive ? colors.onPrimary : colors.textSecondary,
                    ),
                    const SizedBox(width: AppSpacing.s4),
                    Flexible(
                      child: Text(
                        opt.label,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.bodyMedium?.copyWith(
                          fontSize: 13,
                          fontWeight:
                              isActive ? FontWeight.w600 : FontWeight.w500,
                          color:
                              isActive ? colors.onPrimary : colors.textSecondary,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        }).toList(growable: false),
      ),
    );
  }
}
