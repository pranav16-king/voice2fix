import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../auth/auth_provider.dart';

/// Civic AI Splash screen pairing the studio-rendered 3D Voice2Fix assistant &
/// domed civic building artwork with a synchronized 4-stage Citizen-to-Resolution
/// animated pipeline visualization.
class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _progressController;
  late final Animation<double> _progressAnim;
  late final Animation<double> _fadeAnim;
  bool _navigated = false;

  @override
  void initState() {
    super.initState();
    _progressController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    );
    _progressAnim = CurvedAnimation(
      parent: _progressController,
      curve: AppMotion.easeOut,
    );
    _fadeAnim = CurvedAnimation(
      parent: _progressController,
      curve: const Interval(0.0, 0.40, curve: Curves.easeOut),
    );
    _progressController.forward();
    unawaited(_bootstrap());
  }

  Future<void> _bootstrap() async {
    final minDelay = Future<void>.delayed(const Duration(milliseconds: 1200));
    final authFuture = ref.read(authProvider.notifier).verifySession();

    final results = await Future.wait<dynamic>(<Future<dynamic>>[
      authFuture,
      minDelay,
    ]);

    if (!mounted || _navigated) return;
    _navigated = true;

    final isLoggedIn = results.first == true;
    context.go(isLoggedIn ? '/app' : '/login');
  }

  @override
  void dispose() {
    _progressController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const colors = AppColors.blue;
    final strings = ref.watch(stringsProvider);
    final disableAnim = MediaQuery.disableAnimationsOf(context);

    final stages = <({IconData icon, String label})>[
      (icon: LucideIcons.mic, label: strings.splashCardSpeak),
      (icon: LucideIcons.fileCheck, label: strings.splashCardTrack),
      (icon: LucideIcons.bellRing, label: strings.splashCardUpdates),
      (icon: LucideIcons.circleCheck, label: strings.splashCardResolve),
    ];

    return Scaffold(
      backgroundColor: HealthOsTokens.bgScreen,
      body: Stack(
        fit: StackFit.expand,
        children: [
          // Seamless cream-white & sky-blue hero artwork (3D robot + civic dome)
          Positioned.fill(
            child: Image.asset(
              'assets/images/splash_bg.jpg',
              fit: BoxFit.cover,
              alignment: const Alignment(0, -0.06),
              errorBuilder: (_, __, ___) => const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [
                      HealthOsTokens.blue50,
                      HealthOsTokens.bgScreen,
                    ],
                  ),
                ),
              ),
            ),
          ),

          // Subtle top & bottom warm-cream atmospheric fade for effortless contrast
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  stops: const [0.0, 0.22, 0.45, 0.72, 1.0],
                  colors: [
                    HealthOsTokens.bgScreen.withValues(alpha: 0.90),
                    HealthOsTokens.bgScreen.withValues(alpha: 0.15),
                    Colors.transparent,
                    HealthOsTokens.bgScreen.withValues(alpha: 0.20),
                    HealthOsTokens.bgScreen.withValues(alpha: 0.95),
                  ],
                ),
              ),
            ),
          ),

          // Live acoustic pulse ripple emanating behind the hologram card
          Positioned.fill(
            child: IgnorePointer(
              child: AnimatedBuilder(
                animation: _progressAnim,
                builder: (context, _) => CustomPaint(
                  painter: _AcousticHaloPainter(
                    progress: disableAnim ? 0.65 : _progressAnim.value,
                  ),
                ),
              ),
            ),
          ),

          SafeArea(
            child: LayoutBuilder(
              builder: (context, constraints) {
                final compact = constraints.maxHeight < 580;
                return Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(
                      maxWidth: AppSpacing.maxMobileWidth,
                    ),
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(
                        AppSpacing.s20,
                        AppSpacing.s12,
                        AppSpacing.s20,
                        AppSpacing.s12,
                      ),
                      child: FadeTransition(
                        opacity: disableAnim
                            ? const AlwaysStoppedAnimation<double>(1.0)
                            : _fadeAnim,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            // Crisp Top Brand & System Header
                            Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Container(
                                      width: 44,
                                      height: 44,
                                      padding: const EdgeInsets.all(5),
                                      decoration: BoxDecoration(
                                        color: HealthOsTokens.bgSurface,
                                        borderRadius: BorderRadius.circular(14),
                                        border: Border.all(
                                          color: HealthOsTokens.blue100,
                                        ),
                                        boxShadow: AppShadows.shadow1,
                                      ),
                                      child: const Voice2FixLogoMark(
                                        size: 32,
                                        radius: 16,
                                      ),
                                    ),
                                    const SizedBox(width: AppSpacing.s12),
                                    Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        const Voice2FixWordmark(fontSize: 28),
                                        Text(
                                          strings.tagline,
                                          style: context.appText.bodySmall
                                              ?.copyWith(
                                            color: colors.textSecondary,
                                            fontWeight: FontWeight.w500,
                                            fontSize: 12.5,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                                const SizedBox(height: AppSpacing.s12),
                                Text(
                                  strings.splashSystemTitle,
                                  textAlign: TextAlign.center,
                                  style: context.appText.titleLarge?.copyWith(
                                    color: colors.textPrimary,
                                    fontWeight: FontWeight.w600,
                                    fontSize: 17,
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.s4),
                                HealthOsChip(
                                  label: strings.splashSystemSubtitle,
                                  variant: HealthOsChipVariant.softAccent,
                                ),
                              ],
                            ),

                            // Clean unobstructed center hero (Robot + Voice Card + Civic Dome)
                            const Expanded(child: SizedBox.shrink()),

                            // Unified Architectural 4-Stage Pipeline & Bootstrap Card
                            AnimatedBuilder(
                              animation: _progressAnim,
                              builder: (context, _) {
                                final factor = disableAnim
                                    ? 0.72
                                    : _progressAnim.value.clamp(0.08, 1.0);
                                final pct =
                                    (factor * 100).round().clamp(1, 100);

                                return Container(
                                  padding: const EdgeInsets.fromLTRB(
                                    AppSpacing.s16,
                                    AppSpacing.s16,
                                    AppSpacing.s16,
                                    AppSpacing.s12,
                                  ),
                                  decoration: BoxDecoration(
                                    color: HealthOsTokens.bgSurface
                                        .withValues(alpha: 0.96),
                                    borderRadius:
                                        BorderRadius.circular(AppRadius.lg),
                                    border: Border.all(
                                      color: HealthOsTokens.blue100,
                                    ),
                                    boxShadow: AppShadows.shadow2,
                                  ),
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.stretch,
                                    children: [
                                      if (!compact) ...[
                                        _FourStagePipelineRow(
                                          stages: stages,
                                          progress: factor,
                                        ),
                                        const SizedBox(height: AppSpacing.s12),
                                        const Divider(
                                          color: HealthOsTokens.borderHairline,
                                          height: 1,
                                          indent: 0,
                                          endIndent: 0,
                                        ),
                                        const SizedBox(height: AppSpacing.s12),
                                      ],

                                      // Clean inline status + tabular % + smooth progress rail
                                      Row(
                                        children: [
                                          Container(
                                            width: 8,
                                            height: 8,
                                            decoration: const BoxDecoration(
                                              color: HealthOsTokens.blue600,
                                              shape: BoxShape.circle,
                                            ),
                                          ),
                                          const SizedBox(width: AppSpacing.s8),
                                          Expanded(
                                            child: Text(
                                              strings.splashInitializingAi,
                                              maxLines: 1,
                                              overflow: TextOverflow.ellipsis,
                                              style: context.appText.bodySmall
                                                  ?.copyWith(
                                                color: colors.textPrimary,
                                                fontWeight: FontWeight.w500,
                                                fontSize: 13,
                                              ),
                                            ),
                                          ),
                                          const SizedBox(width: AppSpacing.s8),
                                          Text(
                                            '$pct%',
                                            style: context.appText.labelMedium
                                                ?.copyWith(
                                              color: HealthOsTokens.blue800,
                                              fontWeight: FontWeight.w600,
                                              fontFeatures: const [
                                                FontFeature.tabularFigures(),
                                              ],
                                            ),
                                          ),
                                        ],
                                      ),
                                      const SizedBox(height: AppSpacing.s8),
                                      ClipRRect(
                                        borderRadius: BorderRadius.circular(
                                          AppRadius.full,
                                        ),
                                        child: Container(
                                          height: 5,
                                          width: double.infinity,
                                          color: HealthOsTokens.progressTrack,
                                          child: FractionallySizedBox(
                                            alignment: Alignment.centerLeft,
                                            widthFactor: factor,
                                            child: DecoratedBox(
                                              decoration: BoxDecoration(
                                                color: HealthOsTokens.blue600,
                                                borderRadius:
                                                    BorderRadius.circular(
                                                  AppRadius.full,
                                                ),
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

                            const SizedBox(height: AppSpacing.s12),

                            // Clean Footer Motto
                            Text(
                              strings.splashFooterMotto,
                              textAlign: TextAlign.center,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: context.appText.bodySmall?.copyWith(
                                color: colors.textSecondary,
                                fontSize: 11.5,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

/// Horizontal 4-node flow connecting Speak -> Track -> Real-Time -> Resolve
/// synchronized cleanly with live initialization progress.
class _FourStagePipelineRow extends StatelessWidget {
  const _FourStagePipelineRow({
    required this.stages,
    required this.progress,
  });

  final List<({IconData icon, String label})> stages;
  final double progress;

  @override
  Widget build(BuildContext context) {
    final activeStep = (progress * stages.length).clamp(0.0, stages.length * 1.0);

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s16),
          child: SizedBox(
            height: 36,
            child: Stack(
              alignment: Alignment.center,
              children: [
                // Connecting progress track behind milestone circles
                Positioned.fill(
                  child: Center(
                    child: LayoutBuilder(
                      builder: (context, constraints) {
                        final trackW = constraints.maxWidth - 36;
                        if (trackW <= 0) return const SizedBox.shrink();
                        final railFill =
                            ((progress - 0.1) / 0.85).clamp(0.0, 1.0);
                        return SizedBox(
                          width: trackW,
                          height: 2.5,
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(2),
                            child: Stack(
                              children: [
                                Container(
                                  color: HealthOsTokens.progressTrack,
                                ),
                                FractionallySizedBox(
                                  widthFactor: railFill,
                                  child: Container(
                                    color: HealthOsTokens.blue600,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                ),

                // 4 Stage Milestone Nodes
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    for (int i = 0; i < stages.length; i++)
                      _PipelineNodeCircle(
                        icon: stages[i].icon,
                        active: activeStep >= i + 0.35,
                        current:
                            activeStep >= i + 0.1 && activeStep < i + 1.15,
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.s8),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (int i = 0; i < stages.length; i++)
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 2),
                  child: Text(
                    stages[i].label,
                    textAlign: TextAlign.center,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: context.appText.bodySmall?.copyWith(
                      fontSize: 10.5,
                      height: 1.22,
                      fontWeight: activeStep >= i + 0.35
                          ? FontWeight.w600
                          : FontWeight.w500,
                      color: activeStep >= i + 0.35
                          ? HealthOsTokens.ink900
                          : HealthOsTokens.ink500,
                    ),
                  ),
                ),
              ),
          ],
        ),
      ],
    );
  }
}

class _PipelineNodeCircle extends StatelessWidget {
  const _PipelineNodeCircle({
    required this.icon,
    required this.active,
    required this.current,
  });

  final IconData icon;
  final bool active;
  final bool current;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 34,
      height: 34,
      decoration: BoxDecoration(
        color: active ? HealthOsTokens.blue600 : HealthOsTokens.blue50,
        shape: BoxShape.circle,
        border: Border.all(
          color: current ? HealthOsTokens.blue300 : HealthOsTokens.bgSurface,
          width: current ? 2.5 : 1.5,
        ),
        boxShadow: active ? AppShadows.shadow1 : null,
      ),
      child: Icon(
        icon,
        size: 15,
        color: active ? HealthOsTokens.onDark : HealthOsTokens.blue800,
      ),
    );
  }
}

/// Subtle, precise circular acoustic wave pulse emanating around the AI microphone.
class _AcousticHaloPainter extends CustomPainter {
  const _AcousticHaloPainter({required this.progress});

  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width * 0.67, size.height * 0.41);
    final maxR = math.min(size.width, size.height) * 0.14;

    for (var i = 0; i < 2; i++) {
      final phase = (progress + i * 0.5) % 1.0;
      final radius = maxR * (0.55 + phase * 0.65);
      final alpha = (1.0 - phase) * 0.16;
      canvas.drawCircle(
        center,
        radius,
        Paint()
          ..color = HealthOsTokens.blue400.withValues(alpha: alpha)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.2,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _AcousticHaloPainter oldDelegate) {
    return oldDelegate.progress != progress;
  }
}
