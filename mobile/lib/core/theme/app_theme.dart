import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../config/api_config.dart';
import '../i18n/app_strings.dart';
import 'app_tokens.dart';

/// Persisted ThemeMode provider supporting System / Light / Dark.
class ThemeModeNotifier extends Notifier<ThemeMode> {
  static const String prefKey = 'voice2fix_theme_mode';

  @override
  ThemeMode build() {
    final prefs = ref.watch(sharedPreferencesProvider);
    final raw = prefs?.getString(prefKey);
    if (raw != null) {
      return _decode(raw);
    }
    _restoreAsync();
    return ThemeMode.system;
  }

  Future<void> _restoreAsync() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (!ref.mounted) return;
      final raw = prefs.getString(prefKey);
      if (raw != null) {
        state = _decode(raw);
      }
    } catch (_) {
      // Safe fallback to ThemeMode.system
    }
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    state = mode;
    try {
      final prefs =
          ref.read(sharedPreferencesProvider) ?? await SharedPreferences.getInstance();
      await prefs.setString(prefKey, mode.name);
    } catch (_) {
      // Non-fatal persistence failure
    }
  }

  static ThemeMode _decode(String value) {
    for (final mode in ThemeMode.values) {
      if (mode.name == value) return mode;
    }
    return ThemeMode.system;
  }
}

final themeModeProvider =
    NotifierProvider<ThemeModeNotifier, ThemeMode>(ThemeModeNotifier.new);

/// Typography + Material ThemeData factory implementing Voice2Fix tokens.
abstract final class AppTheme {
  static const List<String> _fontFallback = <String>[
    'Noto Sans Devanagari',
    'Mukta',
    'Inter',
    'sans-serif',
  ];

  static TextStyle _baseStyle({
    required AppLanguage language,
    required double fontSize,
    required double baseLineHeightPx,
    required FontWeight fontWeight,
    required Color color,
    double letterSpacing = 0,
  }) {
    // Marathi/Hindi Devanagari requires +10% line-height for matras without clipping.
    final lineHeightMultiplier = (baseLineHeightPx / fontSize) *
        (language.isDevanagari ? 1.10 : 1.0);

    final style = TextStyle(
      fontSize: fontSize,
      height: lineHeightMultiplier,
      fontWeight: fontWeight,
      color: color,
      letterSpacing: letterSpacing,
      fontFamilyFallback: _fontFallback,
      fontFeatures: const <FontFeature>[FontFeature.tabularFigures()],
    );

    return language.isDevanagari
        ? GoogleFonts.notoSansDevanagari(textStyle: style)
        : GoogleFonts.inter(textStyle: style);
  }

  static TextTheme buildTextTheme(AppColors colors, AppLanguage language) {
    return TextTheme(
      // display: 28 / 36, w700
      displaySmall: _baseStyle(
        language: language,
        fontSize: 28,
        baseLineHeightPx: 36,
        fontWeight: FontWeight.w700,
        color: colors.textPrimary,
        letterSpacing: language.isDevanagari ? 0 : -0.3,
      ),
      // h1: 22 / 30, w700
      headlineSmall: _baseStyle(
        language: language,
        fontSize: 22,
        baseLineHeightPx: 30,
        fontWeight: FontWeight.w700,
        color: colors.textPrimary,
        letterSpacing: language.isDevanagari ? 0 : -0.2,
      ),
      // h2: 18 / 26, w600
      titleLarge: _baseStyle(
        language: language,
        fontSize: 18,
        baseLineHeightPx: 26,
        fontWeight: FontWeight.w600,
        color: colors.textPrimary,
      ),
      // bodyStrong: 15 / 24, w600
      titleMedium: _baseStyle(
        language: language,
        fontSize: 15,
        baseLineHeightPx: 24,
        fontWeight: FontWeight.w600,
        color: colors.textPrimary,
      ),
      // body: 15 / 24, w400
      bodyLarge: _baseStyle(
        language: language,
        fontSize: 15,
        baseLineHeightPx: 24,
        fontWeight: FontWeight.w400,
        color: colors.textPrimary,
      ),
      // secondary body: 14 / 21, w400
      bodyMedium: _baseStyle(
        language: language,
        fontSize: 14,
        baseLineHeightPx: 21,
        fontWeight: FontWeight.w400,
        color: colors.textSecondary,
      ),
      // caption: 12 / 18, w400
      bodySmall: _baseStyle(
        language: language,
        fontSize: 12,
        baseLineHeightPx: 18,
        fontWeight: FontWeight.w400,
        color: colors.textSecondary,
      ),
      // button: 15 / 20, w600
      labelLarge: _baseStyle(
        language: language,
        fontSize: 15,
        baseLineHeightPx: 20,
        fontWeight: FontWeight.w600,
        color: colors.onPrimary,
      ),
      // label / chip: 11 / 14, w600
      labelSmall: _baseStyle(
        language: language,
        fontSize: 11,
        baseLineHeightPx: 14,
        fontWeight: FontWeight.w600,
        color: colors.textSecondary,
      ),
    );
  }

  static ThemeData light(AppLanguage language) =>
      _build(AppColors.light, language);

  static ThemeData dark(AppLanguage language) =>
      _build(AppColors.dark, language);

  static ThemeData _build(AppColors colors, AppLanguage language) {
    final textTheme = buildTextTheme(colors, language);

    final colorScheme = ColorScheme(
      brightness: colors.brightness,
      primary: colors.primary,
      onPrimary: colors.onPrimary,
      primaryContainer: colors.primaryLight,
      onPrimaryContainer: colors.isDark ? colors.textPrimary : colors.primaryDark,
      secondary: colors.secondary,
      onSecondary: colors.onPrimary,
      secondaryContainer: colors.secondarySoft,
      onSecondaryContainer: colors.textPrimary,
      error: colors.danger,
      onError: colors.onPrimary,
      surface: colors.surface,
      onSurface: colors.textPrimary,
      surfaceContainerHighest: colors.surfaceAlt,
      onSurfaceVariant: colors.textSecondary,
      outline: colors.border,
      outlineVariant: colors.border,
    );

    return ThemeData(
      useMaterial3: true,
      brightness: colors.brightness,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: colors.background,
      textTheme: textTheme,
      dividerColor: colors.border,
      extensions: <ThemeExtension<dynamic>>[colors],
      appBarTheme: AppBarTheme(
        backgroundColor: colors.background,
        foregroundColor: colors.textPrimary,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: textTheme.titleLarge,
      ),
      cardTheme: CardThemeData(
        color: colors.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.lg),
          side: BorderSide(color: colors.border),
        ),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: colors.isDark ? colors.surfaceAlt : colors.textPrimary,
        contentTextStyle: textTheme.bodyMedium?.copyWith(
          color: colors.isDark ? colors.textPrimary : colors.surface,
        ),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
        ),
      ),
      checkboxTheme: CheckboxThemeData(
        fillColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return colors.primaryStrong;
          }
          return Colors.transparent;
        }),
        checkColor: WidgetStatePropertyAll(colors.onPrimary),
        side: BorderSide(color: colors.border, width: 1.5),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(4),
        ),
      ),
    );
  }
}
