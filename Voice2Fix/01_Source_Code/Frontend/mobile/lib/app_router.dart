import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'core/notifications/notification_service.dart';
import 'core/theme/app_tokens.dart';
import 'core/i18n/locale_provider.dart';
import 'core/widgets/whatsapp_fab.dart';
import 'features/auth/auth_provider.dart';
import 'features/auth/forgot_password_screen.dart';
import 'features/auth/login_screen.dart';
import 'features/auth/register_screen.dart';
import 'features/complaint/complaint_detail_screen.dart';
import 'features/officer/officer_tasks_screen.dart';
import 'features/shell/main_shell_screen.dart';
import 'features/splash/splash_screen.dart';

class _RouterAuthRefreshNotifier extends ChangeNotifier {
  void trigger() => notifyListeners();
}

final _routerRefreshProvider = Provider<_RouterAuthRefreshNotifier>((ref) {
  final notifier = _RouterAuthRefreshNotifier();
  ref.listen<AuthState>(authProvider, (prev, next) {
    if (prev?.status != next.status) {
      notifier.trigger();
    }
  });
  ref.onDispose(notifier.dispose);
  return notifier;
});

/// Central GoRouter configuration for Splash, Auth, 3-Tab Shell, and Details.
final appRouterProvider = Provider<GoRouter>((ref) {
  final refreshListenable = ref.watch(_routerRefreshProvider);

  final router = GoRouter(
    initialLocation: '/splash',
    refreshListenable: refreshListenable,
    redirect: (context, state) {
      final authStatus = ref.read(authProvider).status;
      final location = state.matchedLocation;

      const publicAuthRoutes = <String>{
        '/login',
        '/register',
        '/forgot-password',
      };

      if (authStatus == AuthStatus.unknown) {
        return location == '/splash' ? null : '/splash';
      }

      if (authStatus == AuthStatus.unauthenticated) {
        if (location == '/splash' || publicAuthRoutes.contains(location)) {
          return null;
        }
        return '/login';
      }

      if (authStatus == AuthStatus.authenticated) {
        if (location == '/login' || location == '/register') {
          return '/app';
        }
      }

      return null;
    },
    routes: <RouteBase>[
      GoRoute(
        path: '/splash',
        name: 'splash',
        builder: (context, state) => const SplashScreen(),
      ),
      GoRoute(
        path: '/login',
        name: 'login',
        builder: (context, state) => _withWhatsApp(const LoginScreen()),
      ),
      GoRoute(
        path: '/register',
        name: 'register',
        builder: (context, state) => _withWhatsApp(const RegisterScreen()),
      ),
      GoRoute(
        path: '/forgot-password',
        name: 'forgotPassword',
        builder: (context, state) {
          final initialEmail = state.extra is String
              ? state.extra as String
              : state.uri.queryParameters['email'];
          return _withWhatsApp(ForgotPasswordScreen(initialEmail: initialEmail));
        },
      ),
      GoRoute(
        path: '/app',
        name: 'app',
        builder: (context, state) => AuthNotifier.staffRoles
                .contains(ref.read(authProvider).user?.role.toLowerCase())
            ? const OfficerTasksScreen()
            : const MainShellScreen(),
      ),
      GoRoute(
        path: '/complaint/:id',
        name: 'complaintDetail',
        pageBuilder: (context, state) {
          final ticketId = state.pathParameters['id'] ?? '';
          return CustomTransitionPage<void>(
            key: state.pageKey,
            opaque: false,
            barrierDismissible: true,
            barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.44),
            transitionDuration: AppMotion.sheet,
            reverseTransitionDuration: AppMotion.tabFade,
            child: _withWhatsApp(
              ComplaintDetailScreen(ticketId: ticketId),
              bottom: 96, // clear of the confirm / dispute bar
            ),
            transitionsBuilder:
                (context, animation, secondaryAnimation, child) {
              final curved = CurvedAnimation(
                parent: animation,
                curve: AppMotion.sheetSpring,
                reverseCurve: AppMotion.easeOut,
              );
              return SlideTransition(
                position: Tween<Offset>(
                  begin: const Offset(0, 1),
                  end: Offset.zero,
                ).animate(curved),
                child: child,
              );
            },
          );
        },
      ),
    ],
  );

  final notifService = ref.read(notificationServiceProvider);
  notifService.setOnTapTicket((ticketId) {
    if (ref.read(authProvider).isAuthenticated && ticketId.isNotEmpty) {
      router.push('/complaint/$ticketId');
    }
  });

  ref.onDispose(() {
    notifService.setOnTapTicket(null);
    router.dispose();
  });
  return router;
});

Widget _withWhatsApp(Widget screen, {double bottom = 16}) => Consumer(
      builder: (context, ref, child) => WhatsAppOverlay(
        language: ref.watch(localeProvider),
        bottom: bottom,
        child: screen,
      ),
    );
