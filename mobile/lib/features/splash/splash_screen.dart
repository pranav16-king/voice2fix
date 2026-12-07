import 'dart:async';
import 'dart:math' as math;
import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../auth/auth_provider.dart';

/// Civic AI splash screen anchored on Voice2Fix's clean white-and-royal-blue
/// brand identity, AI robot hero illustration, 4 floating capability cards,
/// and live session verification progress indicator.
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
      curve: const Interval(0.0, 0.45, curve: Curves.easeOut),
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
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final isDark = colors.isDark;

    return Scaffold(
      backgroundColor: colors.background,
      body: Stack(
        fit: StackFit.expand,
        children: [
          // Full-bleed civic AI hero illustration (robot + civic dome + blue ribbons)
          Positioned.fill(
            child: Image.asset(
              'assets/images/splash_bg.jpg',
              fit: BoxFit.cover,
              alignment: const Alignment(0, 0.08),
              errorBuilder: (_, __, ___) => DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [
                      colors.primaryLight,
                      colors.background,
                    ],
                  ),
                ),
              ),
            ),
          ),

          // Clearer atmospheric scrim framing top header & bottom dock while letting
          // the central 3D robot, hologram wave, and civic dome shine crisply.
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  stops: const [0.0, 0.22, 0.48, 0.78, 1.0],
                  colors: isDark
                      ? [
                          colors.background.withValues(alpha: 0.88),
                          colors.background.withValues(alpha: 0.56),
                          colors.background.withValues(alpha: 0.22),
                          colors.background.withValues(alpha: 0.68),
                          colors.background.withValues(alpha: 0.94),
                        ]
                      : [
                          const Color(0xFFF3F8FF).withValues(alpha: 0.86),
                          const Color(0xFFEAF3FF).withValues(alpha: 0.48),
                          Colors.transparent,
                          const Color(0xFFF3F8FF).withValues(alpha: 0.42),
                          const Color(0xFFFFFFFF).withValues(alpha: 0.90),
                        ],
                ),
              ),
            ),
          ),

          // 3D depth ribbons, dotted tech grids, and animated orbital halo rings
          Positioned.fill(
            child: IgnorePointer(
              child: AnimatedBuilder(
                animation: _progressAnim,
                builder: (context, _) => CustomPaint(
                  painter: _Splash3dAtmospherePainter(
                    colors: colors,
                    progress: disableAnim ? 0.75 : _progressAnim.value,
                  ),
                ),
              ),
            ),
          ),

          // Foreground safe typography, glassmorphic feature badges, & progress dock
          SafeArea(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(
                  maxWidth: AppSpacing.maxTabletContentWidth,
                ),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                    AppSpacing.s16,
                    AppSpacing.s12,
                    AppSpacing.s16,
                    AppSpacing.s16,
                  ),
                  child: Column(
                    children: [
                      FadeTransition(
                        opacity: disableAnim
                            ? const AlwaysStoppedAnimation<double>(1.0)
                            : _fadeAnim,
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Container(
                              padding: const EdgeInsets.all(6),
                              decoration: BoxDecoration(
                                color: isDark
                                    ? colors.surface.withValues(alpha: 0.92)
                                    : Colors.white.withValues(alpha: 0.92),
                                borderRadius: BorderRadius.circular(24),
                                boxShadow: [
                                  BoxShadow(
                                    color: colors.primary.withValues(alpha: 0.16),
                                    blurRadius: 24,
                                    offset: const Offset(0, 8),
                                  ),
                                ],
                              ),
                              child: const Voice2FixLogoMark(
                                size: 78,
                                radius: 18,
                              ),
                            ),
                            const SizedBox(height: AppSpacing.s12),
                            const Voice2FixWordmark(fontSize: 30),
                            const SizedBox(height: 2),
                            Text(
                              strings.tagline,
                              textAlign: TextAlign.center,
                              style: context.appText.bodySmall?.copyWith(
                                color: colors.textSecondary,
                                fontWeight: FontWeight.w500,
                                fontSize: 13.5,
                              ),
                            ),
                            const SizedBox(height: AppSpacing.s8),
                            Container(
                              width: 112,
                              height: 1.5,
                              decoration: BoxDecoration(
                                gradient: LinearGradient(
                                  colors: [
                                    Colors.transparent,
                                    colors.primary.withValues(alpha: 0.45),
                                    Colors.transparent,
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(height: AppSpacing.s8),
                            Text(
                              strings.splashSystemTitle,
                              textAlign: TextAlign.center,
                              style: context.appText.titleLarge?.copyWith(
                                color: colors.textPrimary,
                                fontWeight: FontWeight.w700,
                                fontSize: 19,
                                letterSpacing: -0.3,
                              ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              strings.splashSystemSubtitle,
                              textAlign: TextAlign.center,
                              style: context.appText.bodyMedium?.copyWith(
                                color: colors.primary,
                                fontWeight: FontWeight.w600,
                                fontSize: 13.5,
                              ),
                            ),
                          ],
                        ),
                      ),

                      // Center hero window framing the 3D AI assistant & dome cleanly
                      // with 4 perspective-tilted 3D glassmorphic capability cards.
                      Expanded(
                        child: LayoutBuilder(
                          builder: (context, constraints) {
                            final cardWidth = (constraints.maxWidth * 0.268)
                                .clamp(86.0, 104.0);
                            final showCards = constraints.maxHeight >= 210;
                            if (!showCards) {
                              return const SizedBox.shrink();
                            }

                            return FadeTransition(
                              opacity: disableAnim
                                  ? const AlwaysStoppedAnimation<double>(1.0)
                                  : _fadeAnim,
                              child: AnimatedBuilder(
                                animation: _progressAnim,
                                builder: (context, _) {
                                  final t = disableAnim
                                      ? 0.5
                                      : _progressAnim.value;
                                  final floatA = math.sin(t * math.pi) * -4.0;
                                  final floatB = math.sin((t + 0.35) * math.pi) * -4.0;
                                  return Stack(
                                    children: [
                                      Positioned(
                                        left: 0,
                                        top: constraints.maxHeight * 0.03 + floatA,
                                        width: cardWidth,
                                        child: _SplashGlassFeatureCard(
                                          icon: LucideIcons.messageSquare,
                                          label: strings.splashCardSpeak,
                                          accentColor: colors.primary,
                                          tiltY: -0.22,
                                          tiltX: 0.06,
                                        ),
                                      ),
                                      Positioned(
                                        left: 0,
                                        bottom:
                                            constraints.maxHeight * 0.23 - floatB,
                                        width: cardWidth,
                                        child: _SplashGlassFeatureCard(
                                          icon: LucideIcons.fileCheck,
                                          label: strings.splashCardTrack,
                                          accentColor: colors.primaryStrong,
                                          tiltY: -0.22,
                                          tiltX: -0.05,
                                        ),
                                      ),
                                      Positioned(
                                        right: 0,
                                        top: constraints.maxHeight * 0.03 + floatB,
                                        width: cardWidth,
                                        child: _SplashGlassFeatureCard(
                                          icon: LucideIcons.circleCheck,
                                          label: strings.splashCardResolve,
                                          accentColor: colors.primary,
                                          tiltY: 0.22,
                                          tiltX: 0.06,
                                        ),
                                      ),
                                      Positioned(
                                        right: 0,
                                        bottom:
                                            constraints.maxHeight * 0.23 - floatA,
                                        width: cardWidth,
                                        child: _SplashGlassFeatureCard(
                                          icon: LucideIcons.clock,
                                          label: strings.splashCardUpdates,
                                          accentColor: colors.primaryStrong,
                                          tiltY: 0.22,
                                          tiltX: -0.05,
                                        ),
                                      ),
                                    ],
                                  );
                                },
                              ),
                            );
                          },
                        ),
                      ),

                      // Glowing progress bar & live completion % matching mockup
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: AppSpacing.s16,
                          vertical: AppSpacing.s12,
                        ),
                        decoration: BoxDecoration(
                          color: isDark
                              ? colors.surface.withValues(alpha: 0.90)
                              : Colors.white.withValues(alpha: 0.90),
                          borderRadius: BorderRadius.circular(AppRadius.lg),
                          border: Border.all(
                            color: isDark
                                ? colors.border.withValues(alpha: 0.85)
                                : const Color(0xFF93C5FD).withValues(alpha: 0.55),
                          ),
                          boxShadow: AppShadows.card(colors),
                        ),
                        child: AnimatedBuilder(
                          animation: _progressAnim,
                          builder: (context, _) {
                            final factor = disableAnim
                                ? 0.75
                                : _progressAnim.value.clamp(0.08, 1.0);
                            final pct = (factor * 100).round().clamp(1, 100);
                            return Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(
                                  strings.splashInitializingAi,
                                  textAlign: TextAlign.center,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.appText.bodySmall?.copyWith(
                                    color: colors.textPrimary,
                                    fontWeight: FontWeight.w600,
                                    fontSize: 13,
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.s8),
                                ClipRRect(
                                  borderRadius:
                                      BorderRadius.circular(AppRadius.full),
                                  child: Container(
                                    height: 8,
                                    width: double.infinity,
                                    color: colors.surfaceAlt,
                                    child: FractionallySizedBox(
                                      alignment: Alignment.centerLeft,
                                      widthFactor: factor,
                                      child: DecoratedBox(
                                        decoration: BoxDecoration(
                                          gradient: const LinearGradient(
                                            colors: [
                                              Color(0xFF06B6D4),
                                              Color(0xFF2563EB),
                                            ],
                                          ),
                                          borderRadius: BorderRadius.circular(
                                            AppRadius.full,
                                          ),
                                          boxShadow: [
                                            BoxShadow(
                                              color: colors.primary
                                                  .withValues(alpha: 0.45),
                                              blurRadius: 10,
                                            ),
                                          ],
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                                const SizedBox(height: 6),
                                Text(
                                  '$pct%',
                                  style: context.appText.labelLarge?.copyWith(
                                    color: colors.primaryDark,
                                    fontWeight: FontWeight.w800,
                                    fontSize: 15,
                                    fontFeatures: const [
                                      FontFeature.tabularFigures(),
                                    ],
                                  ),
                                ),
                              ],
                            );
                          },
                        ),
                      ),
                      const SizedBox(height: AppSpacing.s12),
                      Row(
                        children: [
                          Expanded(
                            child: Divider(
                              color: colors.border.withValues(alpha: 0.9),
                              thickness: 1,
                            ),
                          ),
                          Flexible(
                            flex: 5,
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: AppSpacing.s8,
                              ),
                              child: Text(
                                strings.splashFooterMotto,
                                textAlign: TextAlign.center,
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: context.appText.bodySmall?.copyWith(
                                  color: colors.textSecondary,
                                  fontSize: 11,
                                  fontWeight: FontWeight.w500,
                                ),
                              ),
                            ),
                          ),
                          Expanded(
                            child: Divider(
                              color: colors.border.withValues(alpha: 0.9),
                              thickness: 1,
                            ),
                          ),
                        ],
                      ),
                    ],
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

class _SplashGlassFeatureCard extends StatelessWidget {
  const _SplashGlassFeatureCard({
    required this.icon,
    required this.label,
    required this.accentColor,
    this.tiltY = 0.0,
    this.tiltX = 0.0,
  });

  final IconData icon;
  final String label;
  final Color accentColor;
  final double tiltY;
  final double tiltX;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final isDark = colors.isDark;

    final matrix = Matrix4.identity()
      ..setEntry(3, 2, 0.0024)
      ..rotateY(tiltY)
      ..rotateX(tiltX);

    return Transform(
      alignment: Alignment.center,
      transform: matrix,
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(AppRadius.md),
          boxShadow: [
            BoxShadow(
              color: const Color(0xFF0EA5E9).withValues(alpha: isDark ? 0.22 : 0.16),
              blurRadius: 18,
              offset: Offset(tiltY < 0 ? 6 : -6, 10),
            ),
            BoxShadow(
              color: colors.primary.withValues(alpha: isDark ? 0.14 : 0.08),
              blurRadius: 6,
              offset: const Offset(0, 3),
            ),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(AppRadius.md),
          child: BackdropFilter(
            filter: ImageFilter.blur(sigmaX: 12, sigmaY: 12),
            child: Container(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.s8,
                vertical: 9,
              ),
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: isDark
                      ? [
                          colors.surfaceAlt.withValues(alpha: 0.86),
                          colors.surface.withValues(alpha: 0.72),
                        ]
                      : [
                          Colors.white.withValues(alpha: 0.90),
                          const Color(0xFFE0F2FE).withValues(alpha: 0.74),
                        ],
                ),
                borderRadius: BorderRadius.circular(AppRadius.md),
                border: Border.all(
                  color: isDark
                      ? const Color(0xFF38BDF8).withValues(alpha: 0.35)
                      : const Color(0xFF7DD3FC).withValues(alpha: 0.85),
                  width: 1.3,
                ),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      gradient: RadialGradient(
                        center: const Alignment(-0.3, -0.35),
                        colors: [
                          Color.lerp(accentColor, Colors.white, 0.35)!,
                          accentColor,
                        ],
                      ),
                      shape: BoxShape.circle,
                      boxShadow: [
                        BoxShadow(
                          color: accentColor.withValues(alpha: 0.38),
                          blurRadius: 10,
                          offset: const Offset(0, 4),
                        ),
                      ],
                    ),
                    child: Icon(icon, size: 16, color: Colors.white),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    label,
                    textAlign: TextAlign.center,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: context.appText.labelSmall?.copyWith(
                      color: colors.textPrimary,
                      fontWeight: FontWeight.w700,
                      fontSize: 10,
                      height: 1.18,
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

/// Paints 3D orbital energy rings, luminous corner ribbons, and micro tech grids
/// giving depth around the civic AI assistant illustration.
class _Splash3dAtmospherePainter extends CustomPainter {
  const _Splash3dAtmospherePainter({
    required this.colors,
    required this.progress,
  });

  final AppColors colors;
  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;

    final topRibbon = Path()
      ..moveTo(0, 0)
      ..lineTo(w * 0.42, 0)
      ..quadraticBezierTo(w * 0.14, h * 0.08, 0, h * 0.22)
      ..close();
    canvas.drawPath(
      topRibbon,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            colors.primary.withValues(alpha: colors.isDark ? 0.22 : 0.18),
            const Color(0xFF38BDF8).withValues(alpha: 0.04),
          ],
        ).createShader(Rect.fromLTWH(0, 0, w * 0.45, h * 0.25)),
    );

    final bottomRibbon = Path()
      ..moveTo(w, h)
      ..lineTo(w * 0.56, h)
      ..quadraticBezierTo(w * 0.86, h * 0.90, w, h * 0.76)
      ..close();
    canvas.drawPath(
      bottomRibbon,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.bottomRight,
          end: Alignment.topLeft,
          colors: [
            colors.primary.withValues(alpha: colors.isDark ? 0.24 : 0.20),
            const Color(0xFF06B6D4).withValues(alpha: 0.04),
          ],
        ).createShader(Rect.fromLTWH(w * 0.55, h * 0.75, w * 0.45, h * 0.25)),
    );

    final dotPaint = Paint()
      ..color = colors.primary.withValues(alpha: colors.isDark ? 0.18 : 0.14);
    for (var r = 0; r < 5; r++) {
      for (var c = 0; c < 4; c++) {
        canvas.drawCircle(
          Offset(w - 18 - c * 10.0, 26 + r * 10.0),
          1.4,
          dotPaint,
        );
        canvas.drawCircle(
          Offset(18 + c * 10.0, h - 28 - r * 10.0),
          1.4,
          dotPaint,
        );
      }
    }

    final center = Offset(w * 0.5, h * 0.49);
    for (final spec in <(double rx, double ry, double rot, double phase)>[
      (w * 0.46, h * 0.105, -0.14, 0.0),
      (w * 0.40, h * 0.085, 0.10, 0.45),
    ]) {
      canvas.save();
      canvas.translate(center.dx, center.dy);
      canvas.rotate(spec.$3);

      final rect = Rect.fromCenter(
        center: Offset.zero,
        width: spec.$1 * 2,
        height: spec.$2 * 2,
      );
      canvas.drawOval(
        rect,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.6
          ..shader = LinearGradient(
            colors: [
              const Color(0xFF38BDF8).withValues(alpha: 0.05),
              const Color(0xFF06B6D4).withValues(alpha: 0.48),
              Colors.white.withValues(alpha: 0.55),
              const Color(0xFF3B82F6).withValues(alpha: 0.10),
            ],
          ).createShader(rect),
      );

      final angle = (progress + spec.$4) * math.pi * 2;
      final orbPos = Offset(
        math.cos(angle) * spec.$1,
        math.sin(angle) * spec.$2,
      );
      canvas.drawCircle(
        orbPos,
        5.5,
        Paint()
          ..color = const Color(0xFF38BDF8).withValues(alpha: 0.35)
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 6),
      );
      canvas.drawCircle(
        orbPos,
        2.6,
        Paint()..color = Colors.white.withValues(alpha: 0.92),
      );

      canvas.restore();
    }
  }

  @override
  bool shouldRepaint(covariant _Splash3dAtmospherePainter oldDelegate) {
    return oldDelegate.progress != progress || oldDelegate.colors != colors;
  }
}
