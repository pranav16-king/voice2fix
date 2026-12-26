import 'dart:async';
import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/auth/auth_provider.dart';
import '../../features/dashboard/dashboard_models.dart';
import '../../features/dashboard/dashboard_provider.dart';
import '../network/api_client.dart';

/// Cross-platform Mobile Local Notifications + In-App Notification dispatcher
/// backed by `flutter_local_notifications`. Safely guarded for desktop, web,
/// and headless test runners where platform channels may not be registered.
class CitizenNotificationService {
  FlutterLocalNotificationsPlugin? _plugin;
  bool _initialized = false;
  bool _unavailable = false;
  final Set<String> _shownKeys = <String>{};
  void Function(String ticketId)? _onTapTicket;
  int _nextNotificationId = 1000;

  void setOnTapTicket(void Function(String ticketId)? handler) {
    _onTapTicket = handler;
  }

  Future<bool> initialize() async {
    if (_initialized) return true;
    if (_unavailable) return false;
    try {
      final plugin = FlutterLocalNotificationsPlugin();
      const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
      const darwinInit = DarwinInitializationSettings();
      const linuxInit = LinuxInitializationSettings(
        defaultActionName: 'Open grievance update',
      );
      const windowsInit = WindowsInitializationSettings(
        appName: 'Voice2Fix',
        appUserModelId: 'Swag.Voice2Fix.Citizen',
        guid: 'a8d7f3e4-5c2b-4a8e-9b1f-3a4c5d6e7f89',
      );

      final ok = await plugin.initialize(
        settings: const InitializationSettings(
          android: androidInit,
          iOS: darwinInit,
          macOS: darwinInit,
          linux: linuxInit,
          windows: windowsInit,
        ),
        onDidReceiveNotificationResponse: (details) {
          final payload = (details.payload ?? '').trim();
          if (payload.isNotEmpty) {
            _onTapTicket?.call(payload);
          }
        },
      );

      if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
        await plugin
            .resolvePlatformSpecificImplementation<
                AndroidFlutterLocalNotificationsPlugin>()
            ?.requestNotificationsPermission();
      }

      _plugin = plugin;
      _initialized = ok ?? true;
      return _initialized;
    } catch (_) {
      _unavailable = true;
      return false;
    }
  }

  /// Displays a local OS notification if not already dispatched for [dedupeKey].
  Future<bool> showLocalNotification({
    required String dedupeKey,
    required String title,
    required String body,
    String? ticketId,
  }) async {
    if (dedupeKey.isNotEmpty && !_shownKeys.add(dedupeKey)) {
      return false;
    }

    final ready = await initialize();
    if (!ready || _plugin == null) return false;

    try {
      const androidDetails = AndroidNotificationDetails(
        'voice2fix_updates',
        'Grievance Updates',
        channelDescription:
            'Real-time status updates, AI verification alerts, and officer actions',
        importance: Importance.high,
        priority: Priority.high,
      );
      const darwinDetails = DarwinNotificationDetails();
      const windowsDetails = WindowsNotificationDetails();

      _nextNotificationId += 1;
      await _plugin!.show(
        id: _nextNotificationId,
        title: title,
        body: body,
        payload: ticketId ?? '',
        notificationDetails: const NotificationDetails(
          android: androidDetails,
          iOS: darwinDetails,
          macOS: darwinDetails,
          windows: windowsDetails,
        ),
      );
      return true;
    } catch (_) {
      return false;
    }
  }

  void resetDedupe() {
    _shownKeys.clear();
  }
}

final notificationServiceProvider = Provider<CitizenNotificationService>((ref) {
  return CitizenNotificationService();
});

/// Real-time SSE listener connecting `/api/stream/citizen/{user_id}` to both
/// in-app `dashboardProvider` notifications and OS `CitizenNotificationService`.
class CitizenRealtimeNotifier extends Notifier<bool> {
  StreamSubscription<List<int>>? _streamSub;
  CancelToken? _cancelToken;
  Timer? _reconnectTimer;
  String? _connectedUserId;
  bool _disposed = false;

  @override
  bool build() {
    ref.onDispose(() => _teardown(disposing: true));
    ref.listen<AuthState>(authProvider, (prev, next) {
      if (next.status == AuthStatus.authenticated && next.user != null) {
        unawaited(_connectIfNeeded(next.user!.id, next.token));
      } else if (next.status == AuthStatus.unauthenticated) {
        _teardown();
        state = false;
      }
    });

    final auth = ref.read(authProvider);
    if (auth.status == AuthStatus.authenticated && auth.user != null) {
      Future.microtask(() => _connectIfNeeded(auth.user!.id, auth.token));
    }
    return false;
  }

  Future<void> _connectIfNeeded(String userId, String? token) async {
    if (_disposed || userId.isEmpty || token == null || token.isEmpty) return;
    if (_connectedUserId == userId &&
        (_streamSub != null || _cancelToken != null)) {
      return;
    }

    _teardown();
    _connectedUserId = userId;
    final api = ref.read(apiClientProvider);
    final cancelToken = CancelToken();
    _cancelToken = cancelToken;

    var hadActiveStream = false;
    try {
      final response = await api.get<ResponseBody>(
        '/api/stream/citizen/${Uri.encodeComponent(userId)}',
        cancelToken: cancelToken,
        options: Options(
          responseType: ResponseType.stream,
          headers: <String, dynamic>{
            'Accept': 'text/event-stream',
            'Authorization': 'Bearer $token',
          },
          receiveTimeout: const Duration(minutes: 15),
        ),
      );

      final body = response.data;
      if (body == null || _disposed) {
        if (identical(_cancelToken, cancelToken)) {
          _cancelToken = null;
          _connectedUserId = null;
        }
        return;
      }
      hadActiveStream = true;
      state = true;

      var buffer = '';
      _streamSub = body.stream.listen(
        (chunk) {
          if (_disposed) return;
          buffer += utf8.decode(chunk, allowMalformed: true);
          final lines = buffer.split('\n');
          buffer = lines.removeLast();
          for (final rawLine in lines) {
            final line = rawLine.trim();
            if (line.startsWith('data:')) {
              final jsonStr = line.substring(5).trim();
              if (jsonStr.isNotEmpty) {
                _handleSseJson(jsonStr);
              }
            }
          }
        },
        onError: (_) {
          if (mountedSafe) state = false;
          if (hadActiveStream && !_disposed) {
            _scheduleReconnect(userId, token);
          }
        },
        onDone: () {
          if (mountedSafe) state = false;
          if (hadActiveStream && !_disposed) {
            _scheduleReconnect(userId, token);
          }
        },
        cancelOnError: true,
      );
    } catch (_) {
      if (identical(_cancelToken, cancelToken)) {
        _cancelToken = null;
        if (!hadActiveStream) {
          _connectedUserId = null;
        }
      }
      if (mountedSafe) state = false;
      // Only reconnect if a real SSE stream was previously established.
      if (hadActiveStream && !_disposed) {
        _scheduleReconnect(userId, token);
      }
    }
  }

  bool get mountedSafe => !_disposed && ref.mounted;

  void _scheduleReconnect(String userId, String token) {
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(const Duration(seconds: 6), () {
      if (!_disposed && _connectedUserId == userId) {
        _streamSub = null;
        _cancelToken = null;
        unawaited(_connectIfNeeded(userId, token));
      }
    });
  }

  void _handleSseJson(String jsonStr) {
    try {
      final decoded = jsonDecode(jsonStr);
      if (decoded is! Map<String, dynamic>) return;
      final eventType =
          (decoded['event_type'] ?? decoded['type'] ?? '').toString();
      if (eventType.isEmpty ||
          eventType == 'stream.connected' ||
          eventType == 'heartbeat') {
        return;
      }

      final eventId =
          (decoded['event_id'] ?? DateTime.now().microsecondsSinceEpoch)
              .toString();
      final ticketId = decoded['ticket_id']?.toString();
      final message =
          (decoded['message'] ?? decoded['summary'] ?? eventType).toString();
      final restricted = decoded['restricted'] == true;

      final nestedPayload = decoded['payload'];
      final nestedTitle = nestedPayload is Map
          ? (nestedPayload['title'] ?? '').toString().trim()
          : '';
      final directTitle = (decoded['title'] ?? '').toString().trim();
      final eventTitle = directTitle.isNotEmpty ? directTitle : nestedTitle;
      final title = eventTitle.isNotEmpty
          ? eventTitle
          : (ticketId != null && ticketId.isNotEmpty
              ? '$ticketId · ${_humanTitleForEvent(eventType)}'
              : _humanTitleForEvent(eventType));

      final notif = CitizenNotification(
        id: eventId,
        title: title,
        body: message,
        ticketId: ticketId,
        unread: true,
        restricted: restricted,
        createdAt: DateTime.now(),
      );

      ref.read(dashboardProvider.notifier).pushIncomingNotification(notif);

      final pushAllowed =
          ref.read(authProvider).user?.channels['push'] != false;
      if (pushAllowed) {
        unawaited(
          ref.read(notificationServiceProvider).showLocalNotification(
                dedupeKey: eventId,
                title: title,
                body: restricted
                    ? 'You have a confidential update on your grievance.'
                    : message,
                ticketId: ticketId,
              ),
        );
      }

      if (ticketId != null && ticketId.isNotEmpty) {
        unawaited(ref.read(dashboardProvider.notifier).refresh());
      }
    } catch (_) {
      // Ignore malformed heartbeat/comment SSE lines.
    }
  }

  static String _humanTitleForEvent(String eventType) {
    switch (eventType.toLowerCase()) {
      case 'grievance.created':
      case 'ticket.received':
        return 'Grievance Registered';
      case 'ticket.in_review':
        return 'Under Officer Review';
      case 'ticket.assigned':
      case 'ticket.rerouted':
        return 'Assigned to Department';
      case 'ticket.accepted':
        return 'Accepted by Field Team';
      case 'ticket.in_progress':
        return 'Field Work In Progress';
      case 'ticket.pending_citizen':
      case 'ticket.info_requested':
        return 'Action Required: More Details';
      case 'ticket.resolved':
      case 'ticket.auto_resolved':
      case 'ticket.resolved_pending_citizen':
      case 'ticket.auto_resolved_pending_citizen':
        return 'Resolution Ready — Confirm';
      case 'ticket.reopened':
      case 'ticket.citizen_disputed':
        return 'Grievance Reopened';
      case 'ticket.closed':
      case 'ticket.closed_auto':
        return 'Grievance Closed';
      case 'ticket.escalated':
        return 'Priority Escalation';
      case 'workorder.created':
      case 'workorder.updated':
        return 'Field Work Update';
      default:
        return 'Grievance Update';
    }
  }

  void _teardown({bool disposing = false}) {
    if (disposing) {
      _disposed = true;
    }
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _cancelToken?.cancel();
    _cancelToken = null;
    unawaited(_streamSub?.cancel());
    _streamSub = null;
    _connectedUserId = null;
  }
}

final citizenRealtimeProvider =
    NotifierProvider<CitizenRealtimeNotifier, bool>(CitizenRealtimeNotifier.new);
