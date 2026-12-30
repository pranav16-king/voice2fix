import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/auth/auth_provider.dart';
import 'submission_sync_service.dart';

/// Sends queued complaints without the citizen having to do anything: when the app
/// opens or signs in, when it returns to the screen, and every [interval] while it is
/// open, which is how a returning connection is picked up.
///
/// The server call is idempotent, so an extra attempt cannot create a second complaint.
class PendingSubmissionRetrier extends ConsumerStatefulWidget {
  const PendingSubmissionRetrier({
    super.key,
    required this.child,
    this.interval = const Duration(seconds: 30),
  });

  final Widget child;
  final Duration interval;

  @override
  ConsumerState<PendingSubmissionRetrier> createState() => _PendingSubmissionRetrierState();
}

class _PendingSubmissionRetrierState extends ConsumerState<PendingSubmissionRetrier>
    with WidgetsBindingObserver {
  Timer? _timer;
  bool _running = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _timer = Timer.periodic(widget.interval, (_) => _retry());
    ref.listenManual<AuthState>(authProvider, (previous, next) {
      if (next.isAuthenticated && previous?.isAuthenticated != true) {
        _retry(now: true);
      }
    }, fireImmediately: true);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _retry(now: true);
  }

  /// [now] skips the backoff wait; entries that need the citizen's action stay put.
  Future<void> _retry({bool now = false}) async {
    if (_running || !ref.read(authProvider).isAuthenticated) return;
    _running = true;
    try {
      final results = await ref.read(submissionSyncServiceProvider).retryAllPending(
            ignoreBackoff: now,
          );
      if (results.isNotEmpty && mounted) {
        await ref.read(offlineReliabilityProvider.notifier).refresh();
      }
    } catch (error) {
      debugPrint('Automatic retry of queued complaints failed: ${error.runtimeType}');
    } finally {
      _running = false;
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
