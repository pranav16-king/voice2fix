import 'package:flutter/material.dart';

/// Active accent theme family per screen (DESIGN.md Section 2.2 & 2.4).
/// Never mix more than one accent family on a single screen.
enum AppScreenAccent {
  blue,
  green,
  lavender,
}

/// Canonical HealthOS raw colour tokens (DESIGN.md Section 2 & 11).
abstract final class HealthOsTokens {
  // 2.1 Neutrals (warm)
  static const Color bgCanvas = Color(0xFFE9E5DC);
  static const Color bgPanel = Color(0xFFF3F0E9);
  static const Color bgScreen = Color(0xFFF7F5EF);
  static const Color bgScreenEnd = Color(0xFFF2EFE8);
  static const Color bgSurface = Color(0xFFFFFFFF);
  static const Color bgSurfaceMuted = Color(0xFFF1EEE7);
  static const Color bgSurfacePressed = Color(0xFFE6E2D9);
  static const Color borderHairline = Color(0xFFE4E0D6);

  static const Color ink900 = Color(0xFF1B1A1F);
  static const Color ink800 = Color(0xFF2A2A2E);
  static const Color orbEngaged = Color(0xFF1E1E22);
  static const Color ink600 = Color(0xFF55535B);
  static const Color ink500 = Color(0xFF76747C);
  static const Color ink400 = Color(0xFF9C9AA0);
  static const Color onDark = Color(0xFFFFFFFF);

  static const Color sheetHandle = Color(0xFFCFCBC2);
  static const Color chipNeutralBg = Color(0xFFEFECE5);
  static const Color progressTrack = Color(0xFFE4E8F3);

  // 2.2 Blue (primary / data)
  static const Color blue50 = Color(0xFFEEF2FD);
  static const Color blue100 = Color(0xFFDCE6FB);
  static const Color blue300 = Color(0xFFA9BDF5);
  static const Color blue400 = Color(0xFF7C9BEA);
  static const Color blue600 = Color(0xFF3F63C8);
  static const Color blue800 = Color(0xFF2F4BA0);

  // 2.2 Green (conversation / success)
  static const Color green50 = Color(0xFFEEF4EE);
  static const Color green100 = Color(0xFFDDEBDD);
  static const Color greenGlow = Color(0xFF8CC7A5);
  static const Color green500 = Color(0xFF2F9E6B);
  static const Color green700 = Color(0xFF1F6F4A);

  // 2.2 Lavender (action / focus)
  static const Color lav50 = Color(0xFFF0EAF6);
  static const Color lav100 = Color(0xFFE8DEF8);
  static const Color lav300 = Color(0xFFC9B4F3);
  static const Color lav400 = Color(0xFFB79CF2);
  static const Color lav700 = Color(0xFF5A3E8E);
  static const Color plum900 = Color(0xFF2E1F47);
  static const Color mauve500 = Color(0xFF8E7A9E);

  // 2.2 Warm highlight (labels, streaks, steps)
  static const Color amber100 = Color(0xFFF4DDB8);
  static const Color amber200 = Color(0xFFF8E9CF);
  static const Color amber700 = Color(0xFFA0793A);
  static const Color orange500 = Color(0xFFF28A2E);
  static const Color orangeNotify = Color(0xFFF2762E);

  // Calm warm danger/error tokens (never harsh pure red or neon)
  static const Color danger = Color(0xFFC84B31);
  static const Color dangerBg = Color(0xFFFCECE8);
}

/// Design-token color palette bound as a `ThemeExtension` on `ThemeData`.
@immutable
class AppColors extends ThemeExtension<AppColors> {
  const AppColors({
    required this.screenAccent,
    required this.accent,
    required this.accentSoft,
    required this.accentInk,
    required this.panelTint,
    required this.glow,
    required this.glowOuter,
    required this.primary,
    required this.primaryStrong,
    required this.primaryDark,
    required this.primaryBright,
    required this.primaryLight,
    required this.onPrimary,
    required this.secondary,
    required this.secondaryLight,
    required this.secondaryGradientEnd,
    required this.secondarySoft,
    required this.canvas,
    required this.panel,
    required this.background,
    required this.backgroundEnd,
    required this.surface,
    required this.surfaceAlt,
    required this.surfacePressed,
    required this.border,
    required this.textPrimary,
    required this.emphasis,
    required this.textSecondary,
    required this.textMuted,
    required this.textDisabled,
    required this.success,
    required this.successBg,
    required this.warning,
    required this.warningBg,
    required this.danger,
    required this.dangerBg,
    required this.info,
    required this.infoBg,
    required this.receivedBubble,
    required this.sentBubble,
    required this.navBarBg,
    required this.navBarBorder,
    required this.brandGradientStart,
    required this.brandGradientEnd,
    required this.amber100,
    required this.amber200,
    required this.amber700,
    required this.orange500,
    required this.orangeNotify,
    required this.plum900,
    required this.mauve500,
  });

  final AppScreenAccent screenAccent;
  final Color accent;
  final Color accentSoft;
  final Color accentInk;
  final Color panelTint;
  final Color glow;
  final Color glowOuter;

  final Color primary;
  final Color primaryStrong;
  final Color primaryDark;
  final Color primaryBright;
  final Color primaryLight;
  final Color onPrimary;

  final Color secondary;
  final Color secondaryLight;
  final Color secondaryGradientEnd;
  final Color secondarySoft;

  final Color canvas;
  final Color panel;
  final Color background;
  final Color backgroundEnd;
  final Color surface;
  final Color surfaceAlt;
  final Color surfacePressed;
  final Color border;

  final Color textPrimary;
  final Color emphasis;
  final Color textSecondary;
  final Color textMuted;
  final Color textDisabled;

  final Color success;
  final Color successBg;
  final Color warning;
  final Color warningBg;
  final Color danger;
  final Color dangerBg;
  final Color info;
  final Color infoBg;

  final Color receivedBubble;
  final Color sentBubble;
  final Color navBarBg;
  final Color navBarBorder;
  final Color brandGradientStart;
  final Color brandGradientEnd;

  final Color amber100;
  final Color amber200;
  final Color amber700;
  final Color orange500;
  final Color orangeNotify;
  final Color plum900;
  final Color mauve500;

  bool get isDark => false;

  /// Blue accent screen palette (`[data-theme="blue"]`, default).
  static const AppColors blue = AppColors(
    screenAccent: AppScreenAccent.blue,
    accent: HealthOsTokens.blue600,
    accentSoft: HealthOsTokens.blue100,
    accentInk: HealthOsTokens.blue800,
    panelTint: HealthOsTokens.blue50,
    glow: HealthOsTokens.blue400,
    glowOuter: HealthOsTokens.blue300,
    primary: HealthOsTokens.blue600,
    primaryStrong: HealthOsTokens.blue600,
    primaryDark: HealthOsTokens.blue800,
    primaryBright: HealthOsTokens.blue400,
    primaryLight: HealthOsTokens.blue100,
    onPrimary: HealthOsTokens.onDark,
    secondary: HealthOsTokens.orange500,
    secondaryLight: HealthOsTokens.amber200,
    secondaryGradientEnd: HealthOsTokens.amber700,
    secondarySoft: HealthOsTokens.amber100,
    canvas: HealthOsTokens.bgCanvas,
    panel: HealthOsTokens.bgPanel,
    background: HealthOsTokens.bgScreen,
    backgroundEnd: HealthOsTokens.bgScreenEnd,
    surface: HealthOsTokens.bgSurface,
    surfaceAlt: HealthOsTokens.bgSurfaceMuted,
    surfacePressed: HealthOsTokens.bgSurfacePressed,
    border: HealthOsTokens.borderHairline,
    textPrimary: HealthOsTokens.ink900,
    emphasis: HealthOsTokens.ink800,
    textSecondary: HealthOsTokens.ink600,
    textMuted: HealthOsTokens.ink500,
    textDisabled: HealthOsTokens.ink400,
    success: HealthOsTokens.green500,
    successBg: HealthOsTokens.green100,
    warning: HealthOsTokens.orange500,
    warningBg: HealthOsTokens.amber200,
    danger: HealthOsTokens.danger,
    dangerBg: HealthOsTokens.dangerBg,
    info: HealthOsTokens.blue600,
    infoBg: HealthOsTokens.blue100,
    receivedBubble: HealthOsTokens.bgSurface,
    sentBubble: HealthOsTokens.ink800,
    navBarBg: Color(0xEBF1EEE7), // rgba(241,238,231,0.92)
    navBarBorder: Color(0x99FFFFFF), // rgba(255,255,255,0.6)
    brandGradientStart: HealthOsTokens.blue400,
    brandGradientEnd: HealthOsTokens.blue600,
    amber100: HealthOsTokens.amber100,
    amber200: HealthOsTokens.amber200,
    amber700: HealthOsTokens.amber700,
    orange500: HealthOsTokens.orange500,
    orangeNotify: HealthOsTokens.orangeNotify,
    plum900: HealthOsTokens.plum900,
    mauve500: HealthOsTokens.mauve500,
  );

  /// Green accent screen palette (`[data-theme="green"]` for chat).
  static const AppColors green = AppColors(
    screenAccent: AppScreenAccent.green,
    accent: HealthOsTokens.green500,
    accentSoft: HealthOsTokens.green100,
    accentInk: HealthOsTokens.green700,
    panelTint: HealthOsTokens.green50,
    glow: HealthOsTokens.greenGlow,
    glowOuter: HealthOsTokens.green100,
    primary: HealthOsTokens.green500,
    primaryStrong: HealthOsTokens.green500,
    primaryDark: HealthOsTokens.green700,
    primaryBright: HealthOsTokens.greenGlow,
    primaryLight: HealthOsTokens.green100,
    onPrimary: HealthOsTokens.onDark,
    secondary: HealthOsTokens.orange500,
    secondaryLight: HealthOsTokens.amber200,
    secondaryGradientEnd: HealthOsTokens.amber700,
    secondarySoft: HealthOsTokens.amber100,
    canvas: HealthOsTokens.bgCanvas,
    panel: HealthOsTokens.bgPanel,
    background: HealthOsTokens.bgScreen,
    backgroundEnd: HealthOsTokens.bgScreenEnd,
    surface: HealthOsTokens.bgSurface,
    surfaceAlt: HealthOsTokens.bgSurfaceMuted,
    surfacePressed: HealthOsTokens.bgSurfacePressed,
    border: HealthOsTokens.borderHairline,
    textPrimary: HealthOsTokens.ink900,
    emphasis: HealthOsTokens.ink800,
    textSecondary: HealthOsTokens.ink600,
    textMuted: HealthOsTokens.ink500,
    textDisabled: HealthOsTokens.ink400,
    success: HealthOsTokens.green500,
    successBg: HealthOsTokens.green100,
    warning: HealthOsTokens.orange500,
    warningBg: HealthOsTokens.amber200,
    danger: HealthOsTokens.danger,
    dangerBg: HealthOsTokens.dangerBg,
    info: HealthOsTokens.blue600,
    infoBg: HealthOsTokens.blue100,
    receivedBubble: HealthOsTokens.bgSurface,
    sentBubble: HealthOsTokens.ink800,
    navBarBg: Color(0xEBF1EEE7),
    navBarBorder: Color(0x99FFFFFF),
    brandGradientStart: HealthOsTokens.greenGlow,
    brandGradientEnd: HealthOsTokens.green500,
    amber100: HealthOsTokens.amber100,
    amber200: HealthOsTokens.amber200,
    amber700: HealthOsTokens.amber700,
    orange500: HealthOsTokens.orange500,
    orangeNotify: HealthOsTokens.orangeNotify,
    plum900: HealthOsTokens.plum900,
    mauve500: HealthOsTokens.mauve500,
  );

  /// Lavender accent screen palette (`[data-theme="lavender"]` for action / detail sheets).
  /// Uses `--ink-900` dark ink on `#B79CF2` buttons for contrast compliance (DESIGN.md 10).
  static const AppColors lavender = AppColors(
    screenAccent: AppScreenAccent.lavender,
    accent: HealthOsTokens.lav400,
    accentSoft: HealthOsTokens.lav100,
    accentInk: HealthOsTokens.lav700,
    panelTint: HealthOsTokens.lav50,
    glow: HealthOsTokens.lav300,
    glowOuter: HealthOsTokens.lav100,
    primary: HealthOsTokens.lav400,
    primaryStrong: HealthOsTokens.lav400,
    primaryDark: HealthOsTokens.lav700,
    primaryBright: HealthOsTokens.lav300,
    primaryLight: HealthOsTokens.lav100,
    onPrimary: HealthOsTokens.ink900,
    secondary: HealthOsTokens.orange500,
    secondaryLight: HealthOsTokens.amber200,
    secondaryGradientEnd: HealthOsTokens.amber700,
    secondarySoft: HealthOsTokens.amber100,
    canvas: HealthOsTokens.bgCanvas,
    panel: HealthOsTokens.bgPanel,
    background: HealthOsTokens.bgScreen,
    backgroundEnd: HealthOsTokens.bgScreenEnd,
    surface: HealthOsTokens.bgSurface,
    surfaceAlt: HealthOsTokens.bgSurfaceMuted,
    surfacePressed: HealthOsTokens.bgSurfacePressed,
    border: HealthOsTokens.borderHairline,
    textPrimary: HealthOsTokens.ink900,
    emphasis: HealthOsTokens.ink800,
    textSecondary: HealthOsTokens.ink600,
    textMuted: HealthOsTokens.ink500,
    textDisabled: HealthOsTokens.ink400,
    success: HealthOsTokens.green500,
    successBg: HealthOsTokens.green100,
    warning: HealthOsTokens.orange500,
    warningBg: HealthOsTokens.amber200,
    danger: HealthOsTokens.danger,
    dangerBg: HealthOsTokens.dangerBg,
    info: HealthOsTokens.lav700,
    infoBg: HealthOsTokens.lav100,
    receivedBubble: HealthOsTokens.bgSurface,
    sentBubble: HealthOsTokens.ink800,
    navBarBg: Color(0xEBF1EEE7),
    navBarBorder: Color(0x99FFFFFF),
    brandGradientStart: HealthOsTokens.lav300,
    brandGradientEnd: HealthOsTokens.lav400,
    amber100: HealthOsTokens.amber100,
    amber200: HealthOsTokens.amber200,
    amber700: HealthOsTokens.amber700,
    orange500: HealthOsTokens.orange500,
    orangeNotify: HealthOsTokens.orangeNotify,
    plum900: HealthOsTokens.plum900,
    mauve500: HealthOsTokens.mauve500,
  );

  /// Default app-level palette (Blue HealthOS light).
  static const AppColors light = blue;

  static AppColors forAccent(AppScreenAccent accent) {
    return switch (accent) {
      AppScreenAccent.blue => blue,
      AppScreenAccent.green => green,
      AppScreenAccent.lavender => lavender,
    };
  }

  @override
  AppColors copyWith({
    AppScreenAccent? screenAccent,
    Color? accent,
    Color? accentSoft,
    Color? accentInk,
    Color? panelTint,
    Color? glow,
    Color? glowOuter,
    Color? primary,
    Color? primaryStrong,
    Color? primaryDark,
    Color? primaryBright,
    Color? primaryLight,
    Color? onPrimary,
    Color? secondary,
    Color? secondaryLight,
    Color? secondaryGradientEnd,
    Color? secondarySoft,
    Color? canvas,
    Color? panel,
    Color? background,
    Color? backgroundEnd,
    Color? surface,
    Color? surfaceAlt,
    Color? surfacePressed,
    Color? border,
    Color? textPrimary,
    Color? emphasis,
    Color? textSecondary,
    Color? textMuted,
    Color? textDisabled,
    Color? success,
    Color? successBg,
    Color? warning,
    Color? warningBg,
    Color? danger,
    Color? dangerBg,
    Color? info,
    Color? infoBg,
    Color? receivedBubble,
    Color? sentBubble,
    Color? navBarBg,
    Color? navBarBorder,
    Color? brandGradientStart,
    Color? brandGradientEnd,
    Color? amber100,
    Color? amber200,
    Color? amber700,
    Color? orange500,
    Color? orangeNotify,
    Color? plum900,
    Color? mauve500,
  }) {
    return AppColors(
      screenAccent: screenAccent ?? this.screenAccent,
      accent: accent ?? this.accent,
      accentSoft: accentSoft ?? this.accentSoft,
      accentInk: accentInk ?? this.accentInk,
      panelTint: panelTint ?? this.panelTint,
      glow: glow ?? this.glow,
      glowOuter: glowOuter ?? this.glowOuter,
      primary: primary ?? this.primary,
      primaryStrong: primaryStrong ?? this.primaryStrong,
      primaryDark: primaryDark ?? this.primaryDark,
      primaryBright: primaryBright ?? this.primaryBright,
      primaryLight: primaryLight ?? this.primaryLight,
      onPrimary: onPrimary ?? this.onPrimary,
      secondary: secondary ?? this.secondary,
      secondaryLight: secondaryLight ?? this.secondaryLight,
      secondaryGradientEnd: secondaryGradientEnd ?? this.secondaryGradientEnd,
      secondarySoft: secondarySoft ?? this.secondarySoft,
      canvas: canvas ?? this.canvas,
      panel: panel ?? this.panel,
      background: background ?? this.background,
      backgroundEnd: backgroundEnd ?? this.backgroundEnd,
      surface: surface ?? this.surface,
      surfaceAlt: surfaceAlt ?? this.surfaceAlt,
      surfacePressed: surfacePressed ?? this.surfacePressed,
      border: border ?? this.border,
      textPrimary: textPrimary ?? this.textPrimary,
      emphasis: emphasis ?? this.emphasis,
      textSecondary: textSecondary ?? this.textSecondary,
      textMuted: textMuted ?? this.textMuted,
      textDisabled: textDisabled ?? this.textDisabled,
      success: success ?? this.success,
      successBg: successBg ?? this.successBg,
      warning: warning ?? this.warning,
      warningBg: warningBg ?? this.warningBg,
      danger: danger ?? this.danger,
      dangerBg: dangerBg ?? this.dangerBg,
      info: info ?? this.info,
      infoBg: infoBg ?? this.infoBg,
      receivedBubble: receivedBubble ?? this.receivedBubble,
      sentBubble: sentBubble ?? this.sentBubble,
      navBarBg: navBarBg ?? this.navBarBg,
      navBarBorder: navBarBorder ?? this.navBarBorder,
      brandGradientStart: brandGradientStart ?? this.brandGradientStart,
      brandGradientEnd: brandGradientEnd ?? this.brandGradientEnd,
      amber100: amber100 ?? this.amber100,
      amber200: amber200 ?? this.amber200,
      amber700: amber700 ?? this.amber700,
      orange500: orange500 ?? this.orange500,
      orangeNotify: orangeNotify ?? this.orangeNotify,
      plum900: plum900 ?? this.plum900,
      mauve500: mauve500 ?? this.mauve500,
    );
  }

  @override
  AppColors lerp(ThemeExtension<AppColors>? other, double t) {
    if (other is! AppColors) return this;
    return AppColors(
      screenAccent: t < 0.5 ? screenAccent : other.screenAccent,
      accent: Color.lerp(accent, other.accent, t)!,
      accentSoft: Color.lerp(accentSoft, other.accentSoft, t)!,
      accentInk: Color.lerp(accentInk, other.accentInk, t)!,
      panelTint: Color.lerp(panelTint, other.panelTint, t)!,
      glow: Color.lerp(glow, other.glow, t)!,
      glowOuter: Color.lerp(glowOuter, other.glowOuter, t)!,
      primary: Color.lerp(primary, other.primary, t)!,
      primaryStrong: Color.lerp(primaryStrong, other.primaryStrong, t)!,
      primaryDark: Color.lerp(primaryDark, other.primaryDark, t)!,
      primaryBright: Color.lerp(primaryBright, other.primaryBright, t)!,
      primaryLight: Color.lerp(primaryLight, other.primaryLight, t)!,
      onPrimary: Color.lerp(onPrimary, other.onPrimary, t)!,
      secondary: Color.lerp(secondary, other.secondary, t)!,
      secondaryLight: Color.lerp(secondaryLight, other.secondaryLight, t)!,
      secondaryGradientEnd:
          Color.lerp(secondaryGradientEnd, other.secondaryGradientEnd, t)!,
      secondarySoft: Color.lerp(secondarySoft, other.secondarySoft, t)!,
      canvas: Color.lerp(canvas, other.canvas, t)!,
      panel: Color.lerp(panel, other.panel, t)!,
      background: Color.lerp(background, other.background, t)!,
      backgroundEnd: Color.lerp(backgroundEnd, other.backgroundEnd, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      surfaceAlt: Color.lerp(surfaceAlt, other.surfaceAlt, t)!,
      surfacePressed: Color.lerp(surfacePressed, other.surfacePressed, t)!,
      border: Color.lerp(border, other.border, t)!,
      textPrimary: Color.lerp(textPrimary, other.textPrimary, t)!,
      emphasis: Color.lerp(emphasis, other.emphasis, t)!,
      textSecondary: Color.lerp(textSecondary, other.textSecondary, t)!,
      textMuted: Color.lerp(textMuted, other.textMuted, t)!,
      textDisabled: Color.lerp(textDisabled, other.textDisabled, t)!,
      success: Color.lerp(success, other.success, t)!,
      successBg: Color.lerp(successBg, other.successBg, t)!,
      warning: Color.lerp(warning, other.warning, t)!,
      warningBg: Color.lerp(warningBg, other.warningBg, t)!,
      danger: Color.lerp(danger, other.danger, t)!,
      dangerBg: Color.lerp(dangerBg, other.dangerBg, t)!,
      info: Color.lerp(info, other.info, t)!,
      infoBg: Color.lerp(infoBg, other.infoBg, t)!,
      receivedBubble: Color.lerp(receivedBubble, other.receivedBubble, t)!,
      sentBubble: Color.lerp(sentBubble, other.sentBubble, t)!,
      navBarBg: Color.lerp(navBarBg, other.navBarBg, t)!,
      navBarBorder: Color.lerp(navBarBorder, other.navBarBorder, t)!,
      brandGradientStart:
          Color.lerp(brandGradientStart, other.brandGradientStart, t)!,
      brandGradientEnd:
          Color.lerp(brandGradientEnd, other.brandGradientEnd, t)!,
      amber100: Color.lerp(amber100, other.amber100, t)!,
      amber200: Color.lerp(amber200, other.amber200, t)!,
      amber700: Color.lerp(amber700, other.amber700, t)!,
      orange500: Color.lerp(orange500, other.orange500, t)!,
      orangeNotify: Color.lerp(orangeNotify, other.orangeNotify, t)!,
      plum900: Color.lerp(plum900, other.plum900, t)!,
      mauve500: Color.lerp(mauve500, other.mauve500, t)!,
    );
  }
}

/// 4px base spacing scale (DESIGN.md Section 4.1).
abstract final class AppSpacing {
  static const double s2 = 2;
  static const double s4 = 4;
  static const double s8 = 8;
  static const double s12 = 12;
  static const double s16 = 16;
  static const double s20 = 20;
  static const double s24 = 24;
  static const double s32 = 32;
  static const double s40 = 40;
  static const double s48 = 48;

  static const double minTouchTarget = 44;
  static const double maxMobileWidth = 420;
  static const double maxTabletContentWidth = 420;
  static const double dockHeight = 64;
  static const double dockBottomMargin = 16;
  static const double dockClearance = 104;
}

/// Radius tokens (DESIGN.md Section 4.2).
abstract final class AppRadius {
  static const double xs = 8;
  static const double sm = 12;
  static const double md = 16;
  static const double button = 999;
  static const double lg = 24;
  static const double hero = 24;
  static const double xl = 32;
  static const double device = 44;
  static const double full = 999;
}

/// Motion timings & curves (DESIGN.md Section 9).
abstract final class AppMotion {
  static bool enableContinuousAnimations = true;

  static const Duration press = Duration(milliseconds: 120);
  static const Duration fast = Duration(milliseconds: 200);
  static const Duration orbCrossFade = Duration(milliseconds: 200);
  static const Duration tabFade = Duration(milliseconds: 240);
  static const Duration sheet = Duration(milliseconds: 320);
  static const Duration glowBreathing = Duration(milliseconds: 6000);
  static const Duration shimmer = Duration(milliseconds: 1200);

  static const Curve easeOut = Curves.easeOut;
  static const Curve ease = Curves.ease;
  static const Curve sheetSpring = Cubic(0.2, 0.8, 0.2, 1);
  static const Curve easeInOut = Curves.easeInOut;
}

/// Soft diffused shadows (DESIGN.md Section 4.3).
abstract final class AppShadows {
  static const List<BoxShadow> shadow1 = [
    BoxShadow(
      color: Color(0x0A1B1A1F), // rgba(27,26,31,0.04)
      blurRadius: 2,
      offset: Offset(0, 1),
    ),
    BoxShadow(
      color: Color(0x0A1B1A1F), // rgba(27,26,31,0.04)
      blurRadius: 8,
      offset: Offset(0, 2),
    ),
  ];

  static const List<BoxShadow> shadow2 = [
    BoxShadow(
      color: Color(0x0F1B1A1F), // rgba(27,26,31,0.06)
      blurRadius: 16,
      offset: Offset(0, 4),
    ),
    BoxShadow(
      color: Color(0x0A1B1A1F), // rgba(27,26,31,0.04)
      blurRadius: 3,
      offset: Offset(0, 1),
    ),
  ];

  static const List<BoxShadow> shadow3 = [
    BoxShadow(
      color: Color(0x1A1B1A1F), // rgba(27,26,31,0.10)
      blurRadius: 32,
      offset: Offset(0, 12),
    ),
    BoxShadow(
      color: Color(0x0D1B1A1F), // rgba(27,26,31,0.05)
      blurRadius: 6,
      offset: Offset(0, 2),
    ),
  ];

  static const List<BoxShadow> shadowGlow = [
    BoxShadow(
      color: Color(0x597C9BEA), // rgba(124,155,234,0.35)
      blurRadius: 60,
      offset: Offset.zero,
    ),
  ];

  static const List<BoxShadow> sheetTop = [
    BoxShadow(
      color: Color(0x1F1B1A1F), // rgba(27,26,31,0.12)
      blurRadius: 32,
      offset: Offset(0, -8),
    ),
  ];

  static List<BoxShadow> card(AppColors colors) => shadow1;

  static List<BoxShadow> navBar(AppColors colors) => shadow3;

  static List<BoxShadow> micFab(AppColors colors) => shadow3;
}

extension AppThemeContextX on BuildContext {
  AppColors get appColors =>
      Theme.of(this).extension<AppColors>() ?? AppColors.blue;

  TextTheme get appText => Theme.of(this).textTheme;
}

/// Applies the HealthOS screen vertical gradient (#F7F5EF -> #F2EFE8) + subtle
/// radial accent tint (`--panel-tint` at ~60% opacity) behind a screen body.
class HealthOsScreenBackground extends StatelessWidget {
  const HealthOsScreenBackground({
    super.key,
    required this.child,
    this.accent = AppScreenAccent.blue,
  });

  final Widget child;
  final AppScreenAccent accent;

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.forAccent(accent);
    return Theme(
      data: Theme.of(context).copyWith(
        extensions: <ThemeExtension<dynamic>>[colors],
        colorScheme: Theme.of(context).colorScheme.copyWith(
              primary: colors.accent,
              onPrimary: colors.onPrimary,
              secondary: colors.accentInk,
            ),
      ),
      child: Stack(
        fit: StackFit.expand,
        children: [
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [
                  HealthOsTokens.bgScreen,
                  HealthOsTokens.bgScreenEnd,
                ],
              ),
            ),
          ),
          DecoratedBox(
            decoration: BoxDecoration(
              gradient: RadialGradient(
                center: const Alignment(0, -0.58),
                radius: 0.95,
                colors: [
                  colors.panelTint.withValues(alpha: 0.72),
                  colors.panelTint.withValues(alpha: 0.25),
                  colors.panelTint.withValues(alpha: 0),
                ],
                stops: const [0, 0.5, 1],
              ),
            ),
          ),
          child,
        ],
      ),
    );
  }
}
