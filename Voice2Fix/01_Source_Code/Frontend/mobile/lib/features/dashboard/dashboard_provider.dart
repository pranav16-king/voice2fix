import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';
import '../../core/notifications/notification_service.dart';
import '../auth/auth_provider.dart';
import 'dashboard_models.dart';

enum DashboardFilter { all, pending, inProgress, resolved }

@immutable
class DashboardState {
  const DashboardState({
    this.summary,
    this.tickets = const <GrievanceTicket>[],
    this.notifications = const <CitizenNotification>[],
    this.filter = DashboardFilter.all,
    this.isLoading = false,
    this.hasLoadedOnce = false,
    this.errorMessage,
  });

  final DashboardSummary? summary;
  final List<GrievanceTicket> tickets;
  final List<CitizenNotification> notifications;
  final DashboardFilter filter;
  final bool isLoading;
  final bool hasLoadedOnce;
  final String? errorMessage;

  int get unreadCount => notifications.where((n) => n.unread).length;

  List<GrievanceTicket> get filteredTickets {
    return tickets.where((t) {
      final s = t.normalizedStatus;
      switch (filter) {
        case DashboardFilter.all:
          return true;
        case DashboardFilter.pending:
          return s == 'received' ||
              s == 'pending' ||
              s == 'in_review' ||
              s == 'human_review' ||
              s == 'human_review_restricted';
        case DashboardFilter.inProgress:
          return s == 'assigned' ||
              s == 'in_progress' ||
              s == 'with_officer' ||
              s == 'reopened' ||
              s == 'reopened_disputed';
        case DashboardFilter.resolved:
          return s == 'resolved' ||
              s == 'resolution_proposed' ||
              s == 'resolved_pending_citizen' ||
              s == 'closed' ||
              s == 'closed_auto';
      }
    }).toList(growable: false);
  }

  DashboardState copyWith({
    DashboardSummary? summary,
    List<GrievanceTicket>? tickets,
    List<CitizenNotification>? notifications,
    DashboardFilter? filter,
    bool? isLoading,
    bool? hasLoadedOnce,
    String? errorMessage,
    bool clearError = false,
  }) {
    return DashboardState(
      summary: summary ?? this.summary,
      tickets: tickets ?? this.tickets,
      notifications: notifications ?? this.notifications,
      filter: filter ?? this.filter,
      isLoading: isLoading ?? this.isLoading,
      hasLoadedOnce: hasLoadedOnce ?? this.hasLoadedOnce,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
    );
  }
}

/// Manages citizen dashboard metrics, grievance list, and updates/notifications.
class DashboardNotifier extends Notifier<DashboardState> {
  Future<void>? _activeRefresh;
  bool _notificationsHydrated = false;

  @override
  DashboardState build() {
    ref.listen<AuthState>(authProvider, (prev, next) {
      if (prev?.user?.id != next.user?.id ||
          (prev?.status == AuthStatus.authenticated &&
              next.status == AuthStatus.unauthenticated)) {
        _activeRefresh = null;
        _notificationsHydrated = false;
        if (ref.mounted) {
          state = const DashboardState();
        }
      }
    });
    return const DashboardState();
  }

  ApiClient get _api => ref.read(apiClientProvider);

  void setFilter(DashboardFilter filter) {
    state = state.copyWith(filter: filter);
  }

  Future<void> ensureLoaded() async {
    if (state.hasLoadedOnce) return;
    await (_activeRefresh ?? refresh());
  }

  Future<void> refresh() {
    final existing = _activeRefresh;
    if (existing != null) return existing;
    late final Future<void> current;
    current = _performRefresh().whenComplete(() {
      if (identical(_activeRefresh, current)) {
        _activeRefresh = null;
      }
    });
    _activeRefresh = current;
    return current;
  }

  Future<void> _performRefresh() async {
    state = state.copyWith(isLoading: true, clearError: true);

    Map<String, dynamic>? dashboardJson;
    List<GrievanceTicket> fetchedTickets = <GrievanceTicket>[];
    String? lastError;

    // Backend GET /api/citizen/dashboard returns the citizen's full `tickets` list.
    // Only fall back to GET /api/grievances when the dashboard call fails or omits `tickets`.
    try {
      final res = await _api.get<dynamic>('/api/citizen/dashboard');
      if (res.data is Map<String, dynamic>) {
        dashboardJson = res.data as Map<String, dynamic>;
      }
    } catch (err) {
      if (err is ApiException) {
        lastError = err.message;
      } else {
        lastError = 'Unable to load dashboard summary.';
      }
    }

    if (!ref.mounted) return;

    final hasFullTicketsList =
        dashboardJson != null && dashboardJson['tickets'] is List;
    if (hasFullTicketsList) {
      fetchedTickets = _parseTicketsList(dashboardJson['tickets']);
    } else {
      try {
        final res = await _api.get<dynamic>('/api/grievances');
        fetchedTickets = _parseTicketsList(res.data);
      } catch (err) {
        if (err is ApiException && lastError == null) {
          lastError = err.message;
        } else {
          lastError ??= 'Unable to load grievances.';
        }
      }
    }

    if (!ref.mounted) return;

    if (dashboardJson == null && fetchedTickets.isEmpty && lastError != null) {
      state = state.copyWith(
        isLoading: false,
        hasLoadedOnce: true,
        errorMessage: lastError,
      );
      return;
    }

    final summary = DashboardSummary.fromJson(
      dashboardJson ?? const <String, dynamic>{},
      fallbackTickets: fetchedTickets,
    );
    final mergedTickets =
        fetchedTickets.isNotEmpty ? fetchedTickets : summary.recentTickets;

    final notifs = summary.notifications.isNotEmpty
        ? summary.notifications
        : _deriveNotificationsFromTickets(mergedTickets);

    // Preserve read state for already-seen notification IDs and dispatch local
    // OS notifications for newly arriving unread items when push is enabled.
    String notifContentKey(CitizenNotification n) =>
        CitizenNotificationService.buildContentKey(
          ticketId: n.ticketId,
          title: n.title,
          body: n.restricted
              ? CitizenNotificationService.confidentialBody
              : n.body,
        );

    final seenReadIds = state.notifications
        .where((n) => !n.unread)
        .map((n) => n.id)
        .toSet();
    final previousIds = state.notifications.map((n) => n.id).toSet();
    final incomingIds = notifs.map((n) => n.id).toSet();
    final incomingContentKeys = notifs.map(notifContentKey).toSet();
    final livePreserved = state.notifications
        .where(
          (n) =>
              n.unread &&
              !incomingIds.contains(n.id) &&
              !incomingContentKeys.contains(notifContentKey(n)),
        )
        .toList(growable: false);
    final serverMerged = notifs.map((n) {
      if (seenReadIds.contains(n.id)) return n.copyWith(unread: false);
      return n;
    }).toList(growable: false);
    final mergedNotifs = <CitizenNotification>[
      ...livePreserved,
      ...serverMerged,
    ];

    final notifService = ref.read(notificationServiceProvider);
    final userId = ref.read(authProvider).user?.id;
    final pushAllowed = ref.read(authProvider).user?.channels['push'] != false;
    final isInitialHydration = !_notificationsHydrated;
    _notificationsHydrated = true;

    if (isInitialHydration) {
      // Seed historical notification IDs & content fingerprints without
      // buzzing the device for past updates on launch/login/restart.
      final seedKeys = <String>[];
      for (final n in mergedNotifs) {
        seedKeys
          ..add(n.id)
          ..add(notifContentKey(n));
      }
      notifService.markSeen(seedKeys, userId: userId);
    } else if (pushAllowed) {
      for (final n in mergedNotifs) {
        if (!n.unread || previousIds.contains(n.id)) continue;
        final displayBody = n.restricted
            ? CitizenNotificationService.confidentialBody
            : n.body;
        final ck = notifContentKey(n);
        unawaited(
          notifService.showLocalNotification(
            dedupeKey: n.id,
            contentKey: ck,
            userId: userId,
            title: n.title,
            body: displayBody,
            ticketId: n.ticketId,
          ),
        );
      }
    }

    state = state.copyWith(
      summary: summary,
      tickets: mergedTickets,
      notifications: mergedNotifs,
      isLoading: false,
      hasLoadedOnce: true,
      clearError: true,
    );
  }

  void pushIncomingNotification(CitizenNotification item) {
    final itemCk = CitizenNotificationService.buildContentKey(
      ticketId: item.ticketId,
      title: item.title,
      body: item.restricted
          ? CitizenNotificationService.confidentialBody
          : item.body,
    );
    final existingIdx = state.notifications.indexWhere(
      (n) =>
          n.id == item.id ||
          CitizenNotificationService.buildContentKey(
                ticketId: n.ticketId,
                title: n.title,
                body: n.restricted
                    ? CitizenNotificationService.confidentialBody
                    : n.body,
              ) ==
              itemCk,
    );
    if (existingIdx >= 0) return;
    state = state.copyWith(
      notifications: <CitizenNotification>[item, ...state.notifications],
    );
  }

  void markAllNotificationsRead() {
    state = state.copyWith(
      notifications: state.notifications
          .map((n) => n.copyWith(unread: false))
          .toList(growable: false),
    );
  }

  void markNotificationRead(String id) {
    state = state.copyWith(
      notifications: state.notifications
          .map((n) => n.id == id ? n.copyWith(unread: false) : n)
          .toList(growable: false),
    );
  }

  void upsertTicket(GrievanceTicket ticket) {
    final next = <GrievanceTicket>[
      ticket,
      ...state.tickets.where((t) => t.ticketId != ticket.ticketId),
    ];
    state = state.copyWith(tickets: next);
  }

  static List<GrievanceTicket> _parseTicketsList(dynamic data) {
    List<dynamic>? raw;
    if (data is List) {
      raw = data;
    } else if (data is Map<String, dynamic>) {
      final candidate =
          data['tickets'] ?? data['grievances'] ?? data['items'] ?? data['data'];
      if (candidate is List) raw = candidate;
    }
    if (raw == null) return <GrievanceTicket>[];
    final out = <GrievanceTicket>[];
    for (final item in raw) {
      if (item is Map<String, dynamic>) {
        out.add(GrievanceTicket.fromJson(item));
      }
    }
    return out;
  }

  static List<CitizenNotification> _deriveNotificationsFromTickets(
    List<GrievanceTicket> tickets,
  ) {
    return tickets.take(6).map((t) {
      return CitizenNotification(
        id: 'NOTIF-${t.ticketId}',
        ticketId: t.ticketId,
        title: '${t.ticketId} · ${t.status}',
        body: t.restricted
            ? 'Restricted grievance update — view securely in ticket details.'
            : t.displayTitle,
        unread: t.isResolvedStage || t.wasDisputed,
        restricted: t.restricted,
        createdAt: t.updatedAt ?? t.createdAt,
      );
    }).toList(growable: false);
  }
}

final dashboardProvider =
    NotifierProvider<DashboardNotifier, DashboardState>(DashboardNotifier.new);
