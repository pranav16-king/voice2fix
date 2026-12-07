import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app_router.dart';
import 'core/config/api_config.dart';
import 'core/i18n/app_strings.dart';
import 'core/i18n/locale_provider.dart';
import 'core/theme/app_theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  LucideIcons.forceCompileTimeTreeShaking();

  await SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);

  SharedPreferences? prefs;
  try {
    prefs = await SharedPreferences.getInstance();
  } catch (_) {
    prefs = null;
  }

  runApp(
    ProviderScope(
      overrides: [
        if (prefs != null) sharedPreferencesProvider.overrideWithValue(prefs),
      ],
      child: const Voice2FixApp(),
    ),
  );
}

class Voice2FixApp extends ConsumerWidget {
  const Voice2FixApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);
    final themeMode = ref.watch(themeModeProvider);
    final language = ref.watch(localeProvider);
    final flutterLocale = ref.read(localeProvider.notifier).flutterLocale;

    return MaterialApp.router(
      title: AppStrings.of(language).appName,
      debugShowCheckedModeBanner: false,
      routerConfig: router,
      themeMode: themeMode,
      theme: AppTheme.light(language),
      darkTheme: AppTheme.dark(language),
      locale: flutterLocale,
      supportedLocales: const <Locale>[
        Locale('en', 'US'),
        Locale('mr', 'IN'),
        Locale('hi', 'IN'),
      ],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
    );
  }
}
