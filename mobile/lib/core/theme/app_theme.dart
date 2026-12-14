import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import '../i18n/app_strings.dart';
import 'app_tokens.dart';

/// Builds the single unified HealthOS light theme using DM Sans (with automatic
/// Noto Sans Devanagari fallback and +10% line-height padding for MR/HI).
abstract final class AppTheme {
  static TextStyle _baseStyle({
    required AppLanguage language,
    required double fontSize,
    required FontWeight fontWeight,
    required Color color,
    required double baseLineHeightPx,
    double letterSpacing = 0,
  }) {
    final multiplier = language.isDevanagari ? 1.10 : 1.0;
    final height = (baseLineHeightPx / fontSize) * multiplier;
    final style = TextStyle(
      fontSize: fontSize,
      fontWeight: fontWeight,
      color: color,
      height: height,
      letterSpacing: letterSpacing,
    );
    return language.isDevanagari
        ? GoogleFonts.notoSansDevanagari(textStyle: style)
        : GoogleFonts.dmSans(textStyle: style);
  }

  /// Typography scale mapped directly from DESIGN.md Section 3.
  static TextTheme buildTextTheme(AppColors colors, AppLanguage language) {
    return TextTheme(
      // Display number (hero score): 56 / 56, w500, -0.02em
      displayLarge: _baseStyle(
        language: language,
        fontSize: 56,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 56,
        letterSpacing: -1.12,
      ),
      // Wordmark / Logo text fallback: 28 / 32, w400, -0.01em
      displayMedium: _baseStyle(
        language: language,
        fontSize: 28,
        fontWeight: FontWeight.w400,
        color: colors.textPrimary,
        baseLineHeightPx: 32,
        letterSpacing: -0.28,
      ),
      // Metric value: 24 / 28, w500
      displaySmall: _baseStyle(
        language: language,
        fontSize: 24,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 28,
      ),
      // H1 (sheet title): 28 / 32, w500, -0.01em
      headlineLarge: _baseStyle(
        language: language,
        fontSize: 28,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 32,
        letterSpacing: -0.28,
      ),
      // Sub-H1 / prominent section header: 24 / 28, w500
      headlineMedium: _baseStyle(
        language: language,
        fontSize: 24,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 28,
        letterSpacing: -0.24,
      ),
      // H2 (section statement): 20 / 26, w500
      headlineSmall: _baseStyle(
        language: language,
        fontSize: 20,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 26,
      ),
      titleLarge: _baseStyle(
        language: language,
        fontSize: 20,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 26,
      ),
      // H3 (card title, list title): 16 / 22, w600
      titleMedium: _baseStyle(
        language: language,
        fontSize: 16,
        fontWeight: FontWeight.w600,
        color: colors.textPrimary,
        baseLineHeightPx: 22,
      ),
      // Metric label: 12 / 16, w500
      titleSmall: _baseStyle(
        language: language,
        fontSize: 12,
        fontWeight: FontWeight.w500,
        color: colors.textSecondary,
        baseLineHeightPx: 16,
      ),
      // Body: 15 / 22, w400
      bodyLarge: _baseStyle(
        language: language,
        fontSize: 15,
        fontWeight: FontWeight.w400,
        color: colors.textPrimary,
        baseLineHeightPx: 22,
      ),
      // Body secondary: 14 / 20, w400
      bodyMedium: _baseStyle(
        language: language,
        fontSize: 14,
        fontWeight: FontWeight.w400,
        color: colors.textSecondary,
        baseLineHeightPx: 20,
      ),
      // Caption: 12 / 16, w400
      bodySmall: _baseStyle(
        language: language,
        fontSize: 12,
        fontWeight: FontWeight.w400,
        color: colors.textMuted,
        baseLineHeightPx: 16,
      ),
      // Button: 16 / 20, w500
      labelLarge: _baseStyle(
        language: language,
        fontSize: 16,
        fontWeight: FontWeight.w500,
        color: colors.textPrimary,
        baseLineHeightPx: 20,
      ),
      // Chip / badge: 12 / 16, w500
      labelMedium: _baseStyle(
        language: language,
        fontSize: 12,
        fontWeight: FontWeight.w500,
        color: colors.textSecondary,
        baseLineHeightPx: 16,
      ),
      // Overline label: 11 / 14, w600, +0.06em
      labelSmall: _baseStyle(
        language: language,
        fontSize: 11,
        fontWeight: FontWeight.w600,
        color: colors.amber700,
        baseLineHeightPx: 14,
        letterSpacing: 0.66,
      ),
    );
  }

  static ThemeData light(
    AppLanguage language, {
    AppScreenAccent accent = AppScreenAccent.blue,
  }) {
    final colors = AppColors.forAccent(accent);
    final textTheme = buildTextTheme(colors, language);

    final colorScheme = ColorScheme(
      brightness: Brightness.light,
      primary: colors.accent,
      onPrimary: colors.onPrimary,
      secondary: colors.accentInk,
      onSecondary: HealthOsTokens.onDark,
      error: colors.danger,
      onError: HealthOsTokens.onDark,
      surface: colors.surface,
      onSurface: colors.textPrimary,
      surfaceContainerHighest: colors.surfaceAlt,
      outline: colors.border,
    );

    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: colors.background,
      canvasColor: colors.canvas,
      textTheme: textTheme,
      extensions: <ThemeExtension<dynamic>>[colors],
      dividerColor: colors.border,
      dividerTheme: DividerThemeData(
        color: colors.border,
        thickness: 1,
        space: 1,
        indent: 16,
        endIndent: 16,
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: Colors.transparent,
        foregroundColor: colors.textPrimary,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: textTheme.titleMedium,
      ),
      cardTheme: CardThemeData(
        color: colors.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.lg),
        ),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: colors.background,
        modalBarrierColor: colors.mauve500.withValues(alpha: 0.45),
        elevation: 0,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(
            top: Radius.circular(AppRadius.xl),
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: colors.surface,
        hintStyle: textTheme.bodyLarge?.copyWith(color: colors.textDisabled),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.sm),
          borderSide: BorderSide(color: colors.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.sm),
          borderSide: BorderSide(color: colors.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.sm),
          borderSide: BorderSide(color: colors.accent, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.sm),
          borderSide: BorderSide(color: colors.danger, width: 1.5),
        ),
        contentPadding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.s16,
          vertical: AppSpacing.s12,
        ),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: colors.emphasis,
        contentTextStyle: textTheme.bodyMedium?.copyWith(
          color: HealthOsTokens.onDark,
        ),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: colors.accentInk,
          minimumSize: const Size(0, AppSpacing.minTouchTarget),
          shape: const StadiumBorder(),
        ),
      ),
    );
  }
}
