import 'dart:async';
import 'dart:math' as math;
import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/notifications/notification_service.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../../core/widgets/whatsapp_fab.dart';
import '../chat/chat_provider.dart';
import '../chat/voice_3d_assistant_sheet.dart';
import '../chat/voice_chat_screen.dart';
import '../dashboard/dashboard_provider.dart';
import '../dashboard/dashboard_screen.dart';
import '../profile/profile_screen.dart';

/// Exposed to child screens so they know whether the global shell overlay owns
/// the detached floating dock and AI voice agent host.
class MainShellHostScope extends InheritedWidget {
  const MainShellHostScope({
    super.key,
    required this.activeTabIndex,
    required super.child,
  });

  final int activeTabIndex;

  static MainShellHostScope? maybeOf(BuildContext context) {
    return context.dependOnInheritedWidgetOfExactType<MainShellHostScope>();
  }

  @override
  bool updateShouldNotify(covariant MainShellHostScope oldWidget) {
    return oldWidget.activeTabIndex != activeTabIndex;
  }
}

/// Persisted active shell tab index across nested screen pushes.
/// 0: Score / Overview (Blue), 1: Reports & Plan (Lavender),
/// 2: AI Voice Chat (Green), 3: Profile (Blue).
class ShellTabIndexNotifier extends Notifier<int> {
  @override
  int build() => 0;

  void setTab(int index) {
    if (index < 0 || index > 3) return;
    state = index;
  }
}

final shellTabIndexProvider =
    NotifierProvider<ShellTabIndexNotifier, int>(ShellTabIndexNotifier.new);

/// Persistent 4-tab shell with the HealthOS floating pill dock + detached round
/// AI button (`dock__orb`, State A logo+dot <-> State B `#1E1E22` chevron-down).
class MainShellScreen extends ConsumerStatefulWidget {
  const MainShellScreen({
    super.key,
    this.initialIndex,
  });

  final int? initialIndex;

  @override
  ConsumerState<MainShellScreen> createState() => _MainShellScreenState();
}

class _MainShellScreenState extends ConsumerState<MainShellScreen> {
  final List<bool> _mountedTabs = <bool>[false, false, false, false];
  Offset? _agentDragOffset;
  Offset? _dragAnchorOffset;
  bool _isDraggingAgent = false;

  @override
  void initState() {
    super.initState();
    final int rawInitial =
        widget.initialIndex ?? ref.read(shellTabIndexProvider);
    final int startIdx = rawInitial.clamp(0, 3).toInt();
    _mountedTabs[startIdx] = true;
    if (widget.initialIndex != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        ref.read(shellTabIndexProvider.notifier).setTab(startIdx);
      });
    }
  }

  void _selectTab(int index) {
    final safeIdx = index.clamp(0, 3);
    if (!_mountedTabs[safeIdx]) {
      setState(() => _mountedTabs[safeIdx] = true);
    }
    ref.read(shellTabIndexProvider.notifier).setTab(safeIdx);
  }

  AppScreenAccent _accentForTab(int index) {
    return switch (index) {
      1 => AppScreenAccent.lavender,
      2 => AppScreenAccent.green,
      _ => AppScreenAccent.blue,
    };
  }

  @override
  Widget build(BuildContext context) {
    final activeIndex = ref.watch(shellTabIndexProvider).clamp(0, 3);
    if (!_mountedTabs[activeIndex]) {
      _mountedTabs[activeIndex] = true;
    }

    final strings = ref.watch(stringsProvider);
    final unreadCount = ref.watch(
      dashboardProvider.select((s) => s.unreadCount),
    );
    final isAgentOpen = ref.watch(
      chatProvider.select((s) => s.is3dAgentVisible),
    );

    // Keep global SSE / realtime updates active across the entire shell.
    ref.watch(citizenRealtimeProvider);

    final tabAccent = _accentForTab(activeIndex);

    return Scaffold(
      backgroundColor: HealthOsTokens.bgScreen,
      resizeToAvoidBottomInset: false,
      body: MainShellHostScope(
        activeTabIndex: activeIndex,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final safeBottom = MediaQuery.of(context).padding.bottom;
            const double minX = 8.0;
            final double maxX = math.max(
              minX,
              constraints.maxWidth - Voice3dFloatingAgent.cardWidth - 8.0,
            );
            const double minY = 44.0;
            final double maxY = math.max(
              minY,
              constraints.maxHeight -
                  Voice3dFloatingAgent.cardHeight -
                  (AppSpacing.dockHeight + AppSpacing.dockBottomMargin + safeBottom),
            );
            // Default position matches bottom-right corner directly above the composer/dock.
            final double defaultLeft = math.max(
              minX,
              constraints.maxWidth - Voice3dFloatingAgent.cardWidth - 14.0,
            );
            final double defaultTop = math.max(
              minY,
              constraints.maxHeight -
                  Voice3dFloatingAgent.cardHeight -
                  (AppSpacing.dockClearance + safeBottom + 64.0),
            );
            final resolvedOffset = _agentDragOffset ??
                Offset(defaultLeft, defaultTop);
            final double clampedX = resolvedOffset.dx.clamp(minX, maxX).toDouble();
            final double clampedY = resolvedOffset.dy.clamp(minY, maxY).toDouble();

            return WhatsAppOverlay(
              language: ref.watch(localeProvider),
              bottom: AppSpacing.dockClearance + (activeIndex == 2 ? 88 : 0),
              child: Stack(
              children: [
                // Layer 1: Lazy-mounted 4 screens
                Positioned.fill(
                  child: IndexedStack(
                    index: activeIndex,
                    children: [
                      _mountedTabs[0]
                          ? const DashboardScreen(
                              mode: DashboardViewMode.overview,
                            )
                          : const SizedBox.shrink(),
                      _mountedTabs[1]
                          ? const DashboardScreen(
                              mode: DashboardViewMode.reportsPlan,
                            )
                          : const SizedBox.shrink(),
                      _mountedTabs[2]
                          ? const VoiceChatScreen()
                          : const SizedBox.shrink(),
                      _mountedTabs[3]
                          ? const ProfileScreen()
                          : const SizedBox.shrink(),
                    ],
                  ),
                ),

                // Subtle bottom fade over scrolled content directly above dock
                Positioned(
                  left: 0,
                  right: 0,
                  bottom: 0,
                  height: 36 + safeBottom,
                  child: IgnorePointer(
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                          colors: [
                            HealthOsTokens.bgScreen.withValues(alpha: 0),
                            HealthOsTokens.bgScreen.withValues(alpha: 0.92),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),

                // Layer 2 (under dock): Draggable compact AI Voice Agent stage
                if (isAgentOpen)
                  Positioned(
                    left: clampedX,
                    top: clampedY,
                    child: Voice3dFloatingAgent(
                      isDraggingPosition: _isDraggingAgent,
                      onPanStart: (_) {
                        setState(() => _isDraggingAgent = true);
                      },
                      onPanUpdate: (details) {
                        setState(() {
                          final current = _agentDragOffset ?? Offset(clampedX, clampedY);
                          _agentDragOffset = Offset(
                            (current.dx + details.delta.dx).clamp(minX, maxX).toDouble(),
                            (current.dy + details.delta.dy).clamp(minY, maxY).toDouble(),
                          );
                        });
                      },
                      onPanEnd: (_) {
                        setState(() => _isDraggingAgent = false);
                      },
                      onLongPressStart: (_) {
                        HapticFeedback.mediumImpact();
                        _dragAnchorOffset = Offset(clampedX, clampedY);
                        setState(() => _isDraggingAgent = true);
                      },
                      onLongPressMoveUpdate: (details) {
                        final anchor = _dragAnchorOffset ?? Offset(clampedX, clampedY);
                        setState(() {
                          _agentDragOffset = Offset(
                            (anchor.dx + details.offsetFromOrigin.dx).clamp(minX, maxX).toDouble(),
                            (anchor.dy + details.offsetFromOrigin.dy).clamp(minY, maxY).toDouble(),
                          );
                        });
                      },
                      onLongPressEnd: (_) {
                        _dragAnchorOffset = null;
                        setState(() => _isDraggingAgent = false);
                      },
                    ),
                  ),

                // Layer 3 (z-index top): HealthOS 2-piece Floating Bottom Dock
                Positioned(
                  left: 0,
                  right: 0,
                  bottom: AppSpacing.dockBottomMargin + safeBottom,
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(
                        maxWidth: AppSpacing.maxMobileWidth + 32,
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: AppSpacing.s16,
                        ),
                        child: _HealthOsFloatingDock(
                          activeIndex: activeIndex,
                          activeAccent: tabAccent,
                          isAgentOpen: isAgentOpen,
                          unreadCount: unreadCount,
                          strings: strings,
                          onSelectTab: _selectTab,
                          onToggleAiOrb: () {
                            HapticFeedback.mediumImpact();
                            if (!isAgentOpen && activeIndex != 2) {
                              _selectTab(2);
                            }
                            unawaited(
                              ref
                                  .read(chatProvider.notifier)
                                  .toggle3dAgentDock(autoListen: true),
                            );
                          },
                        ),
                      ),
                    ),
                  ),
                ),
              ],
              ),
            );
          },
        ),
      ),
    );
  }
}

/// Signature HealthOS 2-piece dock:
/// Left = 64px frosted translucent pill containing 4 icon-only tabs (52x52,
/// active 64x52 pill `#E6E2D9`, ZERO text labels under icons).
/// Gap = 8px.
/// Right = 64x64 standalone circle AI action button:
///   State A (closed): `#FFFFFF` surface + Voice2Fix logo mark + orange dot.
///   State B (open/engaged): `#1E1E22` circle + white chevron-down, no dot.
class _HealthOsFloatingDock extends StatefulWidget {
  const _HealthOsFloatingDock({
    required this.activeIndex,
    required this.activeAccent,
    required this.isAgentOpen,
    required this.unreadCount,
    required this.strings,
    required this.onSelectTab,
    required this.onToggleAiOrb,
  });

  final int activeIndex;
  final AppScreenAccent activeAccent;
  final bool isAgentOpen;
  final int unreadCount;
  final AppStrings strings;
  final ValueChanged<int> onSelectTab;
  final VoidCallback onToggleAiOrb;

  @override
  State<_HealthOsFloatingDock> createState() => _HealthOsFloatingDockState();
}

class _HealthOsFloatingDockState extends State<_HealthOsFloatingDock> {
  bool _orbPressed = false;

  Color _activeIconColor() {
    return switch (widget.activeAccent) {
      AppScreenAccent.blue => HealthOsTokens.blue600,
      AppScreenAccent.green => HealthOsTokens.green500,
      AppScreenAccent.lavender => HealthOsTokens.lav700,
    };
  }

  @override
  Widget build(BuildContext context) {
    final activeIconColor = _activeIconColor();
    final tabs = <({IconData icon, String label, int index})>[
      (icon: LucideIcons.activity, label: widget.strings.navDashboard, index: 0),
      (icon: LucideIcons.clipboardList, label: widget.strings.recentComplaints, index: 1),
      (icon: LucideIcons.messageCircle, label: widget.strings.navVoiceChat, index: 2),
      (icon: LucideIcons.user, label: widget.strings.navProfile, index: 3),
    ];

    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        // Left: Nav pill (flex: 1, height 64, blur 16px)
        Expanded(
          child: Container(
            height: AppSpacing.dockHeight,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(AppRadius.full),
              boxShadow: AppShadows.shadow3,
            ),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(AppRadius.full),
              child: BackdropFilter(
                filter: ImageFilter.blur(sigmaX: 16, sigmaY: 16),
                child: Container(
                  padding: const EdgeInsets.all(6),
                  decoration: BoxDecoration(
                    color: const Color(0xEBF1EEE7), // rgba(241,238,231,0.92)
                    borderRadius: BorderRadius.circular(AppRadius.full),
                    border: Border.all(
                      color: const Color(0x99FFFFFF), // rgba(255,255,255,0.6)
                      width: 1,
                    ),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: tabs.map((t) {
                      final isActive = widget.activeIndex == t.index;
                      return Expanded(
                        child: Center(
                          child: _DockTabIcon(
                            icon: t.icon,
                            label: t.label,
                            isActive: isActive,
                            activeColor: activeIconColor,
                            onTap: () => widget.onSelectTab(t.index),
                          ),
                        ),
                      );
                    }).toList(growable: false),
                  ),
                ),
              ),
            ),
          ),
        ),
        const SizedBox(width: AppSpacing.s8),
        // Right: Standalone 64x64 circle ("the break" / AI orb button)
        Semantics(
          button: true,
          toggled: widget.isAgentOpen,
          label: widget.isAgentOpen
              ? widget.strings.closeLabel
              : widget.strings.navVoiceChat,
          child: GestureDetector(
            onTapDown: (_) => setState(() => _orbPressed = true),
            onTapUp: (_) => setState(() => _orbPressed = false),
            onTapCancel: () => setState(() => _orbPressed = false),
            onTap: widget.onToggleAiOrb,
            child: AnimatedScale(
              scale: _orbPressed ? 0.96 : 1.0,
              duration: AppMotion.press,
              curve: AppMotion.easeOut,
              child: SizedBox(
                width: AppSpacing.dockHeight,
                height: AppSpacing.dockHeight,
                child: Stack(
                  clipBehavior: Clip.none,
                  children: [
                    AnimatedContainer(
                      duration: AppMotion.fast,
                      curve: AppMotion.ease,
                      width: AppSpacing.dockHeight,
                      height: AppSpacing.dockHeight,
                      decoration: BoxDecoration(
                        color: widget.isAgentOpen
                            ? HealthOsTokens.orbEngaged
                            : HealthOsTokens.bgSurface,
                        shape: BoxShape.circle,
                        boxShadow: AppShadows.shadow3,
                      ),
                      child: Center(
                        child: AnimatedSwitcher(
                          duration: AppMotion.orbCrossFade,
                          switchInCurve: AppMotion.easeInOut,
                          switchOutCurve: AppMotion.easeInOut,
                          child: widget.isAgentOpen
                              ? const Icon(
                                  LucideIcons.chevronDown,
                                  key: ValueKey('dock_orb_close'),
                                  size: 24,
                                  color: HealthOsTokens.onDark,
                                )
                              : const Voice2FixLogoMark(
                                  key: ValueKey('dock_orb_open'),
                                  size: 28,
                                  inverted: true,
                                ),
                        ),
                      ),
                    ),
                    // Notification dot shown in State A (closed), hidden in State B
                    if (!widget.isAgentOpen)
                      Positioned(
                        top: 8,
                        right: 8,
                        child: Container(
                          width: 10,
                          height: 10,
                          decoration: BoxDecoration(
                            color: HealthOsTokens.orangeNotify,
                            shape: BoxShape.circle,
                            border: Border.all(
                              color: HealthOsTokens.bgScreen,
                              width: 2,
                            ),
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _DockTabIcon extends StatefulWidget {
  const _DockTabIcon({
    required this.icon,
    required this.label,
    required this.isActive,
    required this.activeColor,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final bool isActive;
  final Color activeColor;
  final VoidCallback onTap;

  @override
  State<_DockTabIcon> createState() => _DockTabIconState();
}

class _DockTabIconState extends State<_DockTabIcon> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: widget.label,
      child: Semantics(
        button: true,
        selected: widget.isActive,
        label: widget.label,
        child: GestureDetector(
          onTapDown: (_) => setState(() => _pressed = true),
          onTapUp: (_) => setState(() => _pressed = false),
          onTapCancel: () => setState(() => _pressed = false),
          onTap: () {
            HapticFeedback.selectionClick();
            widget.onTap();
          },
          child: AnimatedScale(
            scale: _pressed ? 0.96 : 1.0,
            duration: AppMotion.press,
            curve: AppMotion.easeOut,
            child: AnimatedContainer(
              duration: AppMotion.fast,
              curve: AppMotion.ease,
              width: widget.isActive ? 64 : 52,
              height: 52,
              decoration: BoxDecoration(
                color: widget.isActive
                    ? HealthOsTokens.bgSurfacePressed
                    : Colors.transparent,
                borderRadius: BorderRadius.circular(AppRadius.full),
              ),
              child: Icon(
                widget.icon,
                size: 24,
                color: widget.isActive
                    ? widget.activeColor
                    : HealthOsTokens.ink800,
              ),
            ),
          ),
        ),
      ),
    );
  }
}
