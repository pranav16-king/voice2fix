import 'package:flutter/material.dart';

/// Semantic colour tokens for Voice2Fix (NyayNet visual language) Light & Dark themes.
/// Strictly derived from voice2fix-mobile-design/SKILL.md.
@immutable
class AppColors extends ThemeExtension<AppColors> {
  const AppColors({
    required this.brightness,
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
    required this.background,
    required this.surface,
    required this.surfaceAlt,
    required this.border,
    required this.textPrimary,
    required this.textSecondary,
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
  });

  final Brightness brightness;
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
  final Color background;
  final Color surface;
  final Color surfaceAlt;
  final Color border;
  final Color textPrimary;
  final Color textSecondary;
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

  bool get isDark => brightness == Brightness.dark;

  LinearGradient get brandGradient => LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [brandGradientStart, brandGradientEnd],
      );

  LinearGradient get secondaryGradient => LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [secondaryLight, secondaryGradientEnd],
      );

  static const AppColors light = AppColors(
    brightness: Brightness.light,
    primary: Color(0xFF2166E8),
    primaryStrong: Color(0xFF2166E8),
    primaryDark: Color(0xFF1A54C7),
    primaryBright: Color(0xFF3B7FF2),
    primaryLight: Color(0xFFEAF2FF),
    onPrimary: Color(0xFFFFFFFF),
    secondary: Color(0xFFFF861F),
    secondaryLight: Color(0xFFFF9F47),
    secondaryGradientEnd: Color(0xFFEF7109),
    secondarySoft: Color(0xFFFFF0E0),
    background: Color(0xFFF5F7FC),
    surface: Color(0xFFFFFFFF),
    surfaceAlt: Color(0xFFEDF2FA),
    border: Color(0xFFE2E8F4),
    textPrimary: Color(0xFF0F1B3D),
    textSecondary: Color(0xFF5B6B8C),
    textDisabled: Color(0xFFA3AEC6),
    success: Color(0xFF16A34A),
    successBg: Color(0xFFDCFCE7),
    warning: Color(0xFFD97706),
    warningBg: Color(0xFFFEF3C7),
    danger: Color(0xFFDC2626),
    dangerBg: Color(0xFFFEE2E2),
    info: Color(0xFF0284C7),
    infoBg: Color(0xFFE0F2FE),
    receivedBubble: Color(0xFFFFFFFF),
    sentBubble: Color(0xFF2166E8),
    navBarBg: Color(0xFFFFFFFF),
    navBarBorder: Color(0xFFE2E8F4),
    brandGradientStart: Color(0xFF3B7FF2),
    brandGradientEnd: Color(0xFF1A54C7),
  );

  static const AppColors dark = AppColors(
    brightness: Brightness.dark,
    primary: Color(0xFF60A5FA),
    primaryStrong: Color(0xFF3B6EF0),
    primaryDark: Color(0xFF2B54C7),
    primaryBright: Color(0xFF5B8DF8),
    primaryLight: Color(0xFF17264A),
    onPrimary: Color(0xFFFFFFFF),
    secondary: Color(0xFFFF9F47),
    secondaryLight: Color(0xFFFFB673),
    secondaryGradientEnd: Color(0xFFEA7212),
    secondarySoft: Color(0xFF3A2312),
    background: Color(0xFF0B1220),
    surface: Color(0xFF131C2E),
    surfaceAlt: Color(0xFF1B2640),
    border: Color(0xFF22304A),
    textPrimary: Color(0xFFEAF0FF),
    textSecondary: Color(0xFF9FB0D1),
    textDisabled: Color(0xFF5E6D8E),
    success: Color(0xFF4ADE80),
    successBg: Color(0xFF10301F),
    warning: Color(0xFFFBBF24),
    warningBg: Color(0xFF36290C),
    danger: Color(0xFFF87171),
    dangerBg: Color(0xFF3A1517),
    info: Color(0xFF38BDF8),
    infoBg: Color(0xFF0F2D44),
    receivedBubble: Color(0xFF1B2640),
    sentBubble: Color(0xFF3B6EF0),
    navBarBg: Color(0xFF131C2E),
    navBarBorder: Color(0xFF22304A),
    brandGradientStart: Color(0xFF5B8DF8),
    brandGradientEnd: Color(0xFF2B54C7),
  );

  @override
  AppColors copyWith({
    Brightness? brightness,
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
    Color? background,
    Color? surface,
    Color? surfaceAlt,
    Color? border,
    Color? textPrimary,
    Color? textSecondary,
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
  }) {
    return AppColors(
      brightness: brightness ?? this.brightness,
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
      background: background ?? this.background,
      surface: surface ?? this.surface,
      surfaceAlt: surfaceAlt ?? this.surfaceAlt,
      border: border ?? this.border,
      textPrimary: textPrimary ?? this.textPrimary,
      textSecondary: textSecondary ?? this.textSecondary,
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
    );
  }

  @override
  AppColors lerp(ThemeExtension<AppColors>? other, double t) {
    if (other is! AppColors) return this;
    return AppColors(
      brightness: t < 0.5 ? brightness : other.brightness,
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
      background: Color.lerp(background, other.background, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      surfaceAlt: Color.lerp(surfaceAlt, other.surfaceAlt, t)!,
      border: Color.lerp(border, other.border, t)!,
      textPrimary: Color.lerp(textPrimary, other.textPrimary, t)!,
      textSecondary: Color.lerp(textSecondary, other.textSecondary, t)!,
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
    );
  }
}

/// 4px-grid spacing tokens.
abstract final class AppSpacing {
  static const double s4 = 4;
  static const double s8 = 8;
  static const double s12 = 12;
  static const double s16 = 16;
  static const double s20 = 20;
  static const double s24 = 24;
  static const double s32 = 32;
  static const double s40 = 40;
  static const double s48 = 48;

  static const double minTouchTarget = 48;
  static const double maxTabletContentWidth = 600;
}

/// Radius tokens from voice2fix-mobile-design/SKILL.md.
abstract final class AppRadius {
  static const double sm = 8;
  static const double md = 12;
  static const double button = 14;
  static const double lg = 16;
  static const double hero = 20;
  static const double xl = 24;
  static const double full = 999;
}

/// Motion timing tokens.
abstract final class AppMotion {
  static const Duration press = Duration(milliseconds: 100);
  static const Duration fast = Duration(milliseconds: 160);
  static const Duration tabFade = Duration(milliseconds: 200);
  static const Duration sheet = Duration(milliseconds: 280);
  static const Duration shimmer = Duration(milliseconds: 1200);
  static const Curve easeOut = Cubic(0.22, 1, 0.36, 1);
}

/// Elevation shadows (soft blue-navy in light theme; hairline-only in dark theme).
abstract final class AppShadows {
  static List<BoxShadow> card(AppColors colors) {
    if (colors.isDark) return const [];
    return const [
      BoxShadow(
        color: Color(0x0F0F1B3D),
        blurRadius: 8,
        offset: Offset(0, 2),
      ),
    ];
  }

  static List<BoxShadow> navBar(AppColors colors) {
    if (colors.isDark) {
      return const [
        BoxShadow(
          color: Color(0x52030812),
          blurRadius: 24,
          spreadRadius: -2,
          offset: Offset(0, 10),
        ),
        BoxShadow(
          color: Color(0x1E36D6FF),
          blurRadius: 14,
          offset: Offset(0, 2),
        ),
      ];
    }
    return const [
      BoxShadow(
        color: Color(0x16102B55),
        blurRadius: 26,
        spreadRadius: -3,
        offset: Offset(0, 10),
      ),
      BoxShadow(
        color: Color(0x141769E8),
        blurRadius: 16,
        offset: Offset(0, 4),
      ),
    ];
  }

  static List<BoxShadow> micFab(AppColors colors) {
    return [
      BoxShadow(
        color: colors.isDark
            ? const Color(0x3636D6FF)
            : const Color(0x2236D6FF),
        blurRadius: 16,
        spreadRadius: -2,
        offset: const Offset(0, 2),
      ),
      BoxShadow(
        color: colors.isDark
            ? const Color(0x361769E8)
            : const Color(0x1E1769E8),
        blurRadius: 12,
        spreadRadius: -2,
        offset: const Offset(0, 3),
      ),
    ];
  }
}

/// Convenient BuildContext accessors for theme tokens.
extension AppThemeContextX on BuildContext {
  AppColors get appColors =>
      Theme.of(this).extension<AppColors>() ?? AppColors.light;

  TextTheme get appText => Theme.of(this).textTheme;
}
