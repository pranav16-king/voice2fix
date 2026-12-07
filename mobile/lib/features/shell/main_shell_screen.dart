import 'dart:math' as math;
import 'dart:ui' show ImageFilter;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/notifications/notification_service.dart';
import '../../core/theme/app_tokens.dart';
import '../chat/chat_provider.dart';
import '../chat/voice_chat_screen.dart';
import '../dashboard/dashboard_provider.dart';
import '../dashboard/dashboard_screen.dart';
import '../profile/profile_screen.dart';

/// Controls the active tab index of [MainShellScreen].
/// Defaults to `1` (the raised centre Voice Chat microphone tab).
class ShellTabIndexNotifier extends Notifier<int> {
  @override
  int build() => 1;

  void setTab(int index) {
    if (index < 0 || index > 2) return;
    state = index;
  }
}

final shellTabIndexProvider =
    NotifierProvider<ShellTabIndexNotifier, int>(ShellTabIndexNotifier.new);

/// Authenticated 3-tab floating pill bottom navigation shell:
/// - Tab 0: Dashboard
/// - Tab 1 (DEFAULT): Raised 72-76px electric-blue circular Speak button
/// - Tab 2: Profile (with optional real unread indicator dot)
class MainShellScreen extends ConsumerStatefulWidget {
  const MainShellScreen({super.key, this.initialIndex});

  final int? initialIndex;

  @override
  ConsumerState<MainShellScreen> createState() => _MainShellScreenState();
}

class _MainShellScreenState extends ConsumerState<MainShellScreen> {
  late final List<bool> _mountedTabs;

  @override
  void initState() {
    super.initState();
    final startIdx = widget.initialIndex ?? ref.read(shellTabIndexProvider);
    _mountedTabs = <bool>[
      startIdx == 0,
      true, // Voice Chat hero tab mounted eagerly
      startIdx == 2,
    ];
    if (widget.initialIndex != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) {
          ref.read(shellTabIndexProvider.notifier).setTab(widget.initialIndex!);
        }
      });
    }
  }

  void _onSelectTab(int index) {
    if (index < 0 || index > 2) return;
    HapticFeedback.selectionClick();
    if (!_mountedTabs[index]) {
      setState(() {
        _mountedTabs[index] = true;
      });
    }
    ref.read(shellTabIndexProvider.notifier).setTab(index);
  }

  @override
  Widget build(BuildContext context) {
    final activeIndex = ref.watch(shellTabIndexProvider);
    if (!_mountedTabs[activeIndex]) {
      _mountedTabs[activeIndex] = true;
    }

    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final unreadCount = ref.watch(
      dashboardProvider.select((s) => s.unreadCount),
    );
    final isRecording = ref.watch(
      chatProvider.select((s) => s.isRecording),
    );
    // Keep SSE stream & mobile local notification bridge active while shell is mounted.
    ref.watch(citizenRealtimeProvider);

    final pages = <Widget>[
      _mountedTabs[0] ? const DashboardScreen() : const SizedBox.shrink(),
      _mountedTabs[1] ? const VoiceChatScreen() : const SizedBox.shrink(),
      _mountedTabs[2] ? const ProfileScreen() : const SizedBox.shrink(),
    ];

    return Scaffold(
      backgroundColor: colors.background,
      body: IndexedStack(
        index: activeIndex,
        children: pages,
      ),
      bottomNavigationBar: _Voice2FixBottomNav(
        activeIndex: activeIndex,
        unreadCount: unreadCount,
        isRecording: isRecording,
        strings: strings,
        onSelect: (index) {
          if (index == 1) {
            HapticFeedback.mediumImpact();
          }
          _onSelectTab(index);
        },
      ),
    );
  }
}

class _Voice2FixBottomNav extends StatefulWidget {
  const _Voice2FixBottomNav({
    required this.activeIndex,
    required this.unreadCount,
    required this.isRecording,
    required this.strings,
    required this.onSelect,
  });

  final int activeIndex;
  final int unreadCount;
  final bool isRecording;
  final AppStrings strings;
  final ValueChanged<int> onSelect;

  @override
  State<_Voice2FixBottomNav> createState() => _Voice2FixBottomNavState();
}

class _Voice2FixBottomNavState extends State<_Voice2FixBottomNav>
    with SingleTickerProviderStateMixin {
  static const Color _brandBlue = Color(0xFF1769E8);
  static const Color _electricBlue = Color(0xFF087BFF);
  static const Color _cyanGlow = Color(0xFF36D6FF);
  static const Color _inactiveGray = Color(0xFF8795AA);
  static const Color _lightGlassBottom = Color(0xEEF3F7FF);

  late final AnimationController _pulseController;
  bool _speakPressed = false;
  bool _disableAnim = false;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1800),
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _disableAnim = MediaQuery.disableAnimationsOf(context);
    _syncRecordingPulse();
  }

  @override
  void didUpdateWidget(covariant _Voice2FixBottomNav oldWidget) {
    super.didUpdateWidget(oldWidget);
    _syncRecordingPulse();
  }

  void _syncRecordingPulse() {
    if (widget.isRecording && !_disableAnim) {
      if (!_pulseController.isAnimating) {
        _pulseController.repeat();
      }
    } else if (_pulseController.isAnimating) {
      _pulseController.stop();
      _pulseController.reset();
    }
  }

  @override
  void dispose() {
    _pulseController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final screenWidth = MediaQuery.sizeOf(context).width;
    final bottomPadding = MediaQuery.paddingOf(context).bottom;

    final isCompact = screenWidth < 355;
    final baseHorizontalMargin = isCompact ? 12.0 : 16.0;
    final horizontalMargin =
        math.max(baseHorizontalMargin, (screenWidth - 460.0) / 2);
    final floatingBottomGap = isCompact ? 8.0 : 12.0;
    final pillHeight = isCompact ? 60.0 : 64.0;
    const pillRadius = 32.0;
    final orbSize = isCompact ? 72.0 : 76.0;
    final orbBottomFromPill = isCompact ? 23.0 : 25.0;
    const labelBottomPadding = 7.0;
    const glowHeadroom = 15.0;

    final totalHeight =
        bottomPadding +
        floatingBottomGap +
        orbBottomFromPill +
        orbSize +
        glowHeadroom;

    final activeBlue = colors.isDark ? colors.primary : _brandBlue;
    final inactiveColor =
        colors.isDark ? colors.textSecondary : _inactiveGray;
    final pillBorderColor = colors.isDark
        ? colors.primary.withValues(alpha: 0.28)
        : const Color(0xCCDAE7FF);
    final pillGradientColors = colors.isDark
        ? const [Color(0xEB18253E), Color(0xE60E172A)]
        : const [Color(0xF7FFFFFF), _lightGlassBottom];
    final centerSlotWidth = isCompact ? 86.0 : 102.0;
    final haloExtent = orbSize + 28.0;

    return SizedBox(
      height: totalHeight,
      child: Stack(
        alignment: Alignment.bottomCenter,
        clipBehavior: Clip.none,
        children: [
          // Floating glassmorphic + neumorphic pill navigation bar
          Positioned(
            left: horizontalMargin,
            right: horizontalMargin,
            bottom: bottomPadding + floatingBottomGap,
            child: DecoratedBox(
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(pillRadius),
                boxShadow: AppShadows.navBar(colors),
              ),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(pillRadius),
                child: BackdropFilter(
                  filter: ImageFilter.blur(sigmaX: 16, sigmaY: 16),
                  child: Container(
                    height: pillHeight,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(pillRadius),
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: pillGradientColors,
                      ),
                      border: Border.all(color: pillBorderColor, width: 1.2),
                    ),
                    padding: EdgeInsets.symmetric(
                      horizontal: isCompact ? AppSpacing.s8 : AppSpacing.s12,
                    ),
                    child: Row(
                      children: [
                        Expanded(
                          child: _NavTabButton(
                            icon: LucideIcons.layoutDashboard,
                            label: widget.strings.navDashboard,
                            isActive: widget.activeIndex == 0,
                            activeColor: activeBlue,
                            inactiveColor: inactiveColor,
                            isCompact: isCompact,
                            labelBottomPadding: labelBottomPadding,
                            disableAnim: disableAnim,
                            onTap: () => widget.onSelect(0),
                          ),
                        ),
                        SizedBox(
                          width: centerSlotWidth,
                          height: pillHeight,
                          child: GestureDetector(
                            behavior: HitTestBehavior.opaque,
                            onTapDown: (_) {
                              if (!disableAnim && mounted) {
                                setState(() => _speakPressed = true);
                              }
                            },
                            onTapUp: (_) {
                              if (mounted) {
                                setState(() => _speakPressed = false);
                              }
                            },
                            onTapCancel: () {
                              if (mounted) {
                                setState(() => _speakPressed = false);
                              }
                            },
                            onTap: () => widget.onSelect(1),
                            child: Align(
                              alignment: Alignment.bottomCenter,
                              child: Padding(
                                padding: const EdgeInsets.only(
                                  bottom: labelBottomPadding,
                                  left: AppSpacing.s4,
                                  right: AppSpacing.s4,
                                ),
                                child: Text(
                                  widget.strings.navVoiceChat,
                                  maxLines: 1,
                                  softWrap: false,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.appText.labelSmall?.copyWith(
                                    fontSize: isCompact ? 11.0 : 11.5,
                                    height: 1.15,
                                    letterSpacing: 0.15,
                                    fontWeight: (widget.activeIndex == 1 ||
                                            widget.isRecording)
                                        ? FontWeight.w800
                                        : FontWeight.w700,
                                    color: activeBlue,
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ),
                        Expanded(
                          child: _NavTabButton(
                            icon: LucideIcons.user,
                            label: widget.strings.navProfile,
                            isActive: widget.activeIndex == 2,
                            activeColor: activeBlue,
                            inactiveColor: inactiveColor,
                            isCompact: isCompact,
                            labelBottomPadding: labelBottomPadding,
                            showDot: widget.unreadCount > 0,
                            badgeRingColor: colors.isDark
                                ? const Color(0xFF152138)
                                : Colors.white,
                            disableAnim: disableAnim,
                            onTap: () => widget.onSelect(2),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),

          // Ambient soft cyan radial glow & active recording waveform rings
          Positioned(
            bottom: bottomPadding +
                floatingBottomGap +
                orbBottomFromPill -
                ((haloExtent - orbSize) / 2),
            child: IgnorePointer(
              child: SizedBox(
                width: haloExtent,
                height: haloExtent,
                child: AnimatedBuilder(
                  animation: _pulseController,
                  builder: (context, child) {
                    return CustomPaint(
                      painter: _SpeakOrbAuraPainter(
                        isRecording: widget.isRecording,
                        disableAnim: disableAnim,
                        progress: _pulseController.value,
                        cyanColor: _cyanGlow,
                        blueColor: _electricBlue,
                      ),
                    );
                  },
                ),
              ),
            ),
          ),

          // Raised Hero Center SPEAK Microphone Button (72-82px diameter)
          Positioned(
            bottom: bottomPadding + floatingBottomGap + orbBottomFromPill,
            child: Semantics(
              button: true,
              selected: widget.activeIndex == 1,
              label: widget.strings.navVoiceChat,
              child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTapDown: (_) {
                  if (!disableAnim && mounted) {
                    setState(() => _speakPressed = true);
                  }
                },
                onTapUp: (_) {
                  if (mounted) {
                    setState(() => _speakPressed = false);
                  }
                },
                onTapCancel: () {
                  if (mounted) {
                    setState(() => _speakPressed = false);
                  }
                },
                onTap: () => widget.onSelect(1),
                child: AnimatedScale(
                  scale: _speakPressed ? 0.94 : 1.0,
                  duration: AppMotion.press,
                  curve: AppMotion.easeOut,
                  child: AnimatedBuilder(
                    animation: _pulseController,
                    builder: (context, child) {
                      final waveScale = (!disableAnim && widget.isRecording)
                          ? 1.0 +
                              0.04 *
                                  math.sin(
                                    _pulseController.value * 2 * math.pi,
                                  )
                          : 1.0;
                      final micScale = (!disableAnim && widget.isRecording)
                          ? 1.0 +
                              0.08 *
                                  math.sin(
                                    _pulseController.value * 4 * math.pi,
                                  )
                          : 1.0;
                      return Transform.scale(
                        scale: waveScale,
                        child: Container(
                          width: orbSize,
                          height: orbSize,
                          padding: const EdgeInsets.all(4.0),
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            // Outer circular border layer (frosted halo rim)
                            gradient: LinearGradient(
                              begin: Alignment.topCenter,
                              end: Alignment.bottomCenter,
                              colors: colors.isDark
                                  ? const [
                                      Color(0xFF283C62),
                                      Color(0xFF14213B),
                                    ]
                                  : const [
                                      Color(0xFFFFFFFF),
                                      Color(0xFFE6F0FF),
                                    ],
                            ),
                            border: Border.all(
                              color: widget.isRecording
                                  ? _cyanGlow.withValues(alpha: 0.72)
                                  : (colors.isDark
                                      ? _cyanGlow.withValues(alpha: 0.36)
                                      : Colors.white),
                              width: 1.5,
                            ),
                            boxShadow: AppShadows.micFab(colors),
                          ),
                          child: DecoratedBox(
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              gradient: LinearGradient(
                                begin: Alignment.topLeft,
                                end: Alignment.bottomRight,
                                stops: const [0.0, 0.45, 1.0],
                                colors: widget.isRecording
                                    ? const [
                                        _cyanGlow,
                                        _electricBlue,
                                        Color(0xFF125BE0),
                                      ]
                                    : const [
                                        Color(0xFF2DC5FF),
                                        _electricBlue,
                                        _brandBlue,
                                      ],
                              ),
                              // Inner circular border layer (crisp glass highlight)
                              border: Border.all(
                                color: Colors.white.withValues(
                                  alpha: widget.isRecording ? 0.65 : 0.42,
                                ),
                                width: 1.5,
                              ),
                            ),
                            child: Stack(
                              alignment: Alignment.center,
                              children: [
                                // Subtle top glass sheen highlight
                                Positioned.fill(
                                  child: DecoratedBox(
                                    decoration: BoxDecoration(
                                      shape: BoxShape.circle,
                                      gradient: RadialGradient(
                                        center: const Alignment(-0.35, -0.45),
                                        radius: 0.85,
                                        colors: [
                                          Colors.white.withValues(alpha: 0.28),
                                          Colors.white.withValues(alpha: 0.0),
                                        ],
                                      ),
                                    ),
                                  ),
                                ),
                                Transform.scale(
                                  scale: micScale,
                                  child: Icon(
                                    LucideIcons.mic,
                                    size: isCompact ? 28.0 : 30.0,
                                    color: colors.onPrimary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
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
  }
}

class _SpeakOrbAuraPainter extends CustomPainter {
  const _SpeakOrbAuraPainter({
    required this.isRecording,
    required this.disableAnim,
    required this.progress,
    required this.cyanColor,
    required this.blueColor,
  });

  final bool isRecording;
  final bool disableAnim;
  final double progress;
  final Color cyanColor;
  final Color blueColor;

  @override
  void paint(Canvas canvas, Size size) {
    final center = size.center(Offset.zero);
    final maxRadius = size.width / 2;

    // Subtle luminous cyan-blue ambient radial aura at rest & active
    final auraPaint = Paint()
      ..shader = RadialGradient(
        colors: [
          cyanColor.withValues(alpha: isRecording ? 0.34 : 0.20),
          blueColor.withValues(alpha: isRecording ? 0.16 : 0.09),
          blueColor.withValues(alpha: 0.0),
        ],
        stops: const [0.42, 0.72, 1.0],
      ).createShader(Rect.fromCircle(center: center, radius: maxRadius));
    canvas.drawCircle(center, maxRadius, auraPaint);

    if (!isRecording) return;

    final innerOrbRadius = maxRadius - 14.0;
    if (disableAnim) {
      final staticRing = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.0
        ..color = cyanColor.withValues(alpha: 0.38);
      canvas.drawCircle(center, innerOrbRadius + 6, staticRing);
      return;
    }

    // Two staggered expanding waveform ripple rings + subtle cyan listening ticks
    for (var i = 0; i < 2; i++) {
      final phase = (progress + i * 0.5) % 1.0;
      final radius = innerOrbRadius + 2.0 + phase * 12.0;
      final alpha = (1.0 - phase) * 0.52;
      final ringPaint = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.2 - phase * 0.8
        ..color = cyanColor.withValues(alpha: alpha);
      canvas.drawCircle(center, radius, ringPaint);
    }

    // Subtle 12-tick radial audio waveform halo while listening
    final barPaint = Paint()
      ..strokeCap = StrokeCap.round
      ..strokeWidth = 2.0;
    for (var i = 0; i < 12; i++) {
      final angle = (i / 12) * 2 * math.pi;
      final pulse =
          0.5 + 0.5 * math.sin((progress * 2 * math.pi) + (i * 0.85));
      final barLen = 3.0 + pulse * 4.5;
      final rStart = innerOrbRadius + 3.0;
      final rEnd = rStart + barLen;
      barPaint.color = cyanColor.withValues(alpha: 0.35 + pulse * 0.45);
      canvas.drawLine(
        Offset(
          center.dx + math.cos(angle) * rStart,
          center.dy + math.sin(angle) * rStart,
        ),
        Offset(
          center.dx + math.cos(angle) * rEnd,
          center.dy + math.sin(angle) * rEnd,
        ),
        barPaint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _SpeakOrbAuraPainter oldDelegate) {
    return oldDelegate.isRecording != isRecording ||
        oldDelegate.disableAnim != disableAnim ||
        (isRecording && oldDelegate.progress != progress) ||
        oldDelegate.cyanColor != cyanColor ||
        oldDelegate.blueColor != blueColor;
  }
}

class _NavTabButton extends StatefulWidget {
  const _NavTabButton({
    required this.icon,
    required this.label,
    required this.isActive,
    required this.activeColor,
    required this.inactiveColor,
    required this.isCompact,
    required this.labelBottomPadding,
    required this.disableAnim,
    required this.onTap,
    this.showDot = false,
    this.badgeRingColor = Colors.white,
  });

  final IconData icon;
  final String label;
  final bool isActive;
  final Color activeColor;
  final Color inactiveColor;
  final bool isCompact;
  final double labelBottomPadding;
  final bool disableAnim;
  final VoidCallback onTap;
  final bool showDot;
  final Color badgeRingColor;

  @override
  State<_NavTabButton> createState() => _NavTabButtonState();
}

class _NavTabButtonState extends State<_NavTabButton> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final tint = widget.isActive ? widget.activeColor : widget.inactiveColor;
    final activeBg = widget.activeColor.withValues(
      alpha: colors.isDark ? 0.18 : 0.10,
    );
    final activeBorder = widget.activeColor.withValues(
      alpha: colors.isDark ? 0.28 : 0.16,
    );

    return Semantics(
      button: true,
      selected: widget.isActive,
      label: widget.label,
      child: ConstrainedBox(
        constraints: const BoxConstraints(
          minHeight: AppSpacing.minTouchTarget,
        ),
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTapDown: (_) {
            if (!widget.disableAnim && mounted) {
              setState(() => _pressed = true);
            }
          },
          onTapUp: (_) {
            if (mounted) {
              setState(() => _pressed = false);
            }
          },
          onTapCancel: () {
            if (mounted) {
              setState(() => _pressed = false);
            }
          },
          onTap: widget.onTap,
          child: AnimatedScale(
            scale: _pressed ? 0.94 : 1.0,
            duration: AppMotion.press,
            curve: AppMotion.easeOut,
            child: Padding(
              padding: EdgeInsets.only(bottom: widget.labelBottomPadding),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.end,
                mainAxisSize: MainAxisSize.max,
                children: [
                  Stack(
                    clipBehavior: Clip.none,
                    alignment: Alignment.center,
                    children: [
                      AnimatedContainer(
                        duration: AppMotion.tabFade,
                        curve: AppMotion.easeOut,
                        width: widget.isCompact ? 46 : 52,
                        height: widget.isCompact ? 28 : 30,
                        decoration: BoxDecoration(
                          color: widget.isActive ? activeBg : Colors.transparent,
                          borderRadius: BorderRadius.circular(15),
                          border: widget.isActive
                              ? Border.all(color: activeBorder, width: 1)
                              : null,
                        ),
                        child: Center(
                          child: Icon(
                            widget.icon,
                            size: widget.isCompact ? 23.0 : 24.5,
                            color: tint,
                          ),
                        ),
                      ),
                      if (widget.showDot)
                        Positioned(
                          top: 2,
                          right: widget.isCompact ? 7 : 9,
                          child: Container(
                            width: 8,
                            height: 8,
                            decoration: BoxDecoration(
                              color: colors.danger,
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: widget.badgeRingColor,
                                width: 1.5,
                              ),
                            ),
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 3),
                  AnimatedDefaultTextStyle(
                    duration: AppMotion.tabFade,
                    style: (context.appText.labelSmall ?? const TextStyle())
                        .copyWith(
                      fontSize: widget.isCompact ? 11.0 : 11.5,
                      height: 1.15,
                      fontWeight:
                          widget.isActive ? FontWeight.w700 : FontWeight.w600,
                      color: tint,
                    ),
                    child: Text(
                      widget.label,
                      maxLines: 1,
                      softWrap: false,
                      overflow: TextOverflow.ellipsis,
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
