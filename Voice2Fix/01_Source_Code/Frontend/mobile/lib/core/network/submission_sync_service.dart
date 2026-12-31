import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/auth/auth_provider.dart';
import '../storage/offline_grievance_store.dart';
import 'api_client.dart';

enum ConnectionStatus { online, offline, reconnecting }

/// Canonical user-facing status messages required by Extension 05.
abstract final class ReliabilityMessages {
  static const String offlineSaved =
      'Connection lost. Your grievance has been saved safely. We will retry automatically when your internet connection is restored.';
  static const String reconnectingSubmitting =
      'Connection restored. Submitting your saved grievance...';
  static const String submittedSuccess =
      'Your grievance has been submitted successfully.';

  static String submittedSuccessWithTicket(String ticketId) =>
      '$submittedSuccess Reference: $ticketId';

  static String alreadySubmittedWithTicket(String ticketId) =>
      'Your grievance was already submitted. Reference: $ticketId';
}

/// Outcome of deleting a locally saved draft (and best-effort server delete).
@immutable
class OfflineDraftDeleteResult {
  const OfflineDraftDeleteResult({
    required this.deleted,
    this.remoteSynced = false,
    this.message,
  });

  final bool deleted;
  final bool remoteSynced;
  final String? message;
}

/// Outcome of a single `POST /api/reliability/submissions/sync` attempt.
@immutable
class SubmissionSyncResult {
  const SubmissionSyncResult({
    required this.confirmed,
    required this.status,
    required this.message,
    this.ticketId,
    this.department,
    this.submissionId,
    this.submissionStatus,
    this.alreadySubmitted = false,
    this.duplicatePrevented = false,
    this.pendingRecord,
    this.rawResponse,
  });

  final bool confirmed;
  final GrievanceReliabilityStatus status;
  final String message;
  final String? ticketId;
  final String? department;
  final String? submissionId;
  final String? submissionStatus;
  final bool alreadySubmitted;
  final bool duplicatePrevented;
  final PendingSubmissionRecord? pendingRecord;
  final Map<String, dynamic>? rawResponse;
}

/// Single-flight sync manager with exponential backoff (`2s, 4s, 8s...` max 5 min).
class SubmissionSyncService {
  SubmissionSyncService({
    required OfflineGrievanceStore store,
    required ApiClient api,
    DateTime Function()? clock,
    bool autoScheduleRetries = true,
    String? Function()? activeUserIdProvider,
  })  : _store = store,
        _api = api,
        _clock = clock ?? DateTime.now,
        _autoScheduleRetries = autoScheduleRetries,
        _activeUserIdProvider = activeUserIdProvider;

  static const Duration maxBackoff = Duration(minutes: 5);

  /// After this many failed attempts only the citizen's "retry now" sends it again.
  static const int maxAutoAttempts = 20;

  final OfflineGrievanceStore _store;
  final ApiClient _api;
  final DateTime Function() _clock;
  final bool _autoScheduleRetries;
  final String? Function()? _activeUserIdProvider;

  final Map<String, Future<SubmissionSyncResult>> _inFlightByKey =
      <String, Future<SubmissionSyncResult>>{};
  final StreamController<ConnectionStatus> _connectionController =
      StreamController<ConnectionStatus>.broadcast();
  final ValueNotifier<ConnectionStatus> connectionStatus =
      ValueNotifier<ConnectionStatus>(ConnectionStatus.online);
  final ValueNotifier<String?> statusMessage = ValueNotifier<String?>(null);

  Timer? _retryTimer;
  VoidCallback? onStateChanged;
  bool _disposed = false;

  Stream<ConnectionStatus> get connectionStatusStream =>
      _connectionController.stream;

  bool isInFlight(String idempotencyKey) =>
      _inFlightByKey.containsKey(idempotencyKey);

  /// Exponential backoff: 2s, 4s, 8s, 16s, 32s, 64s, 128s, 256s, capped at 5 min (300s).
  static Duration computeBackoff(int attemptCount) {
    if (attemptCount <= 0) return const Duration(seconds: 2);
    final shift = (attemptCount - 1).clamp(0, 8);
    final seconds = 2 * (1 << shift);
    final clamped =
        seconds > maxBackoff.inSeconds ? maxBackoff.inSeconds : seconds;
    return Duration(seconds: clamped);
  }

  void _emitConnection(ConnectionStatus status, {String? message}) {
    if (_disposed) return;
    connectionStatus.value = status;
    statusMessage.value = message;
    if (!_connectionController.isClosed) {
      _connectionController.add(status);
    }
    onStateChanged?.call();
  }

  /// Syncs a pending submission with a single-flight lock per `idempotencyKey`.
  /// Concurrent calls with the same key await the already-running network request.
  Future<SubmissionSyncResult> syncSubmission(PendingSubmissionRecord record) {
    final existing = _inFlightByKey[record.idempotencyKey];
    if (existing != null) {
      return existing;
    }
    late final Future<SubmissionSyncResult> current;
    current = _executeSync(record).whenComplete(() {
      if (identical(_inFlightByKey[record.idempotencyKey], current)) {
        _inFlightByKey.remove(record.idempotencyKey);
      }
      if (!_disposed) {
        onStateChanged?.call();
      }
    });
    _inFlightByKey[record.idempotencyKey] = current;
    onStateChanged?.call();
    return current;
  }

  Future<SubmissionSyncResult> _executeSync(
    PendingSubmissionRecord initial,
  ) async {
    final latest = await _store.getPendingByIdempotencyKey(
      initial.idempotencyKey,
    );
    if (latest == null) {
      final draft = await _store.getDraft(initial.draftId);
      return SubmissionSyncResult(
        confirmed: false,
        status: draft?.submissionStatus ?? GrievanceReliabilityStatus.draftSaved,
        message: 'Pending submission was already cleared or not found.',
      );
    }

    // Never submit another user's queued draft under the current account's JWT.
    final activeUserId = _activeUserIdProvider?.call();
    if (_activeUserIdProvider != null &&
        (activeUserId == null ||
            activeUserId.isEmpty ||
            latest.userId != activeUserId)) {
      return const SubmissionSyncResult(
        confirmed: false,
        status: GrievanceReliabilityStatus.pendingSync,
        message: 'Signed-in account changed. Pending submission kept isolated.',
      );
    }

    final wasOffline = connectionStatus.value == ConnectionStatus.offline;
    final syncingRecord = latest.copyWith(
      status: GrievanceReliabilityStatus.syncing,
      clearLastError: true,
    );
    await _store.savePending(syncingRecord);
    await _store.updateDraftStatus(
      latest.draftId,
      GrievanceReliabilityStatus.syncing,
      updatedAt: _clock().toUtc(),
    );
    _emitConnection(
      wasOffline ? ConnectionStatus.reconnecting : connectionStatus.value,
      message:
          wasOffline ? ReliabilityMessages.reconnectingSubmitting : statusMessage.value,
    );

    final now = _clock().toUtc();
    final nextAttempt = latest.attemptCount + 1;
    final rawExpectedVersion =
        latest.payload['expected_version'] ?? latest.payload['version'];
    final parsedExpectedVersion = rawExpectedVersion is num
        ? rawExpectedVersion.toInt()
        : int.tryParse(rawExpectedVersion?.toString() ?? '');
    final submitAnyway = latest.payload['submit_anyway'] is bool
        ? latest.payload['submit_anyway'] as bool
        : false;
    final requestBody = <String, dynamic>{
      'draft_id': latest.draftId,
      'idempotency_key': latest.idempotencyKey,
      'source': 'mobile',
      if (parsedExpectedVersion != null && parsedExpectedVersion >= 1)
        'expected_version': parsedExpectedVersion,
      'submit_anyway': submitAnyway,
    };

    try {
      final response = await _api.post<dynamic>(
        '/api/reliability/submissions/sync',
        data: requestBody,
      );

      final code = response.statusCode ?? 0;
      final data = response.data;
      final map = data is Map<String, dynamic> ? data : null;
      final ticketId = _extractTicketId(map);

      if (code >= 200 && code < 300 && ticketId != null) {
        await _store.removePending(latest.idempotencyKey);
        await _store.updateDraftStatus(
          latest.draftId,
          GrievanceReliabilityStatus.submitted,
          updatedAt: now,
        );
        final department = _extractDepartment(map);
        final alreadySubmitted = map?['already_submitted'] == true;
        final duplicatePrevented = map?['duplicate_prevented'] == true;
        final submissionId = map?['submission_id']?.toString().trim();
        final submissionStatus = map?['submission_status']?.toString().trim();
        final message = (alreadySubmitted || duplicatePrevented)
            ? ReliabilityMessages.alreadySubmittedWithTicket(ticketId)
            : ReliabilityMessages.submittedSuccessWithTicket(ticketId);
        _emitConnection(ConnectionStatus.online, message: message);
        return SubmissionSyncResult(
          confirmed: true,
          status: GrievanceReliabilityStatus.submitted,
          ticketId: ticketId,
          department: department,
          submissionId: (submissionId != null && submissionId.isNotEmpty)
              ? submissionId
              : null,
          submissionStatus:
              (submissionStatus != null && submissionStatus.isNotEmpty)
                  ? submissionStatus
                  : null,
          alreadySubmitted: alreadySubmitted,
          duplicatePrevented: duplicatePrevented,
          message: message,
          rawResponse: map,
        );
      }

      // Never remove or mark submitted when server omitted a confirmed ticket_id.
      final backoff = computeBackoff(nextAttempt);
      const errMsg =
          'Submission not yet confirmed by the server. Saved safely for retry.';
      final preserved = latest.copyWith(
        attemptCount: nextAttempt,
        lastRetryAt: now,
        nextRetryAt: now.add(backoff),
        status: GrievanceReliabilityStatus.pendingSync,
        lastError: errMsg,
      );
      await _store.savePending(preserved);
      await _store.updateDraftStatus(
        latest.draftId,
        GrievanceReliabilityStatus.pendingSync,
        updatedAt: now,
      );
      _scheduleRetry(backoff);
      return SubmissionSyncResult(
        confirmed: false,
        status: GrievanceReliabilityStatus.pendingSync,
        message: errMsg,
        pendingRecord: preserved,
      );
    } on ApiException catch (e) {
      final isNetworkOrTimeout = e.isNetworkError || e.isTimeout;
      final shouldAutoRetry = isNetworkOrTimeout ||
          e.statusCode == null ||
          e.statusCode! >= 500 ||
          e.statusCode == 408 ||
          e.statusCode == 429;
      return _handleFailure(
        latest: latest,
        now: now,
        nextAttempt: nextAttempt,
        errorMessage: e.message,
        isNetworkOrTimeout: isNetworkOrTimeout,
        shouldAutoRetry: shouldAutoRetry,
        statusCode: e.statusCode,
      );
    } catch (_) {
      return _handleFailure(
        latest: latest,
        now: now,
        nextAttempt: nextAttempt,
        errorMessage: ReliabilityMessages.offlineSaved,
        isNetworkOrTimeout: true,
        shouldAutoRetry: true,
      );
    }
  }

  Future<SubmissionSyncResult> _handleFailure({
    required PendingSubmissionRecord latest,
    required DateTime now,
    required int nextAttempt,
    required String errorMessage,
    required bool isNetworkOrTimeout,
    required bool shouldAutoRetry,
    int? statusCode,
  }) async {
    final backoff = computeBackoff(nextAttempt);
    final isConflictOrClientReject = statusCode == 400 ||
        statusCode == 403 ||
        statusCode == 404 ||
        statusCode == 409 ||
        statusCode == 422;
    final willRetry = shouldAutoRetry && nextAttempt < maxAutoAttempts;
    final preserved = latest.copyWith(
      attemptCount: nextAttempt,
      lastRetryAt: now,
      nextRetryAt: willRetry ? now.add(backoff) : null,
      clearNextRetryAt: !willRetry,
      status: GrievanceReliabilityStatus.pendingSync,
      lastError: errorMessage,
    );
    await _store.savePending(preserved);
    await _store.updateDraftStatus(
      latest.draftId,
      isNetworkOrTimeout
          ? GrievanceReliabilityStatus.offline
          : (isConflictOrClientReject || statusCode == 401
              ? GrievanceReliabilityStatus.draftSaved
              : GrievanceReliabilityStatus.pendingSync),
      updatedAt: now,
    );
    final message = isNetworkOrTimeout
        ? ReliabilityMessages.offlineSaved
        : errorMessage;
    _emitConnection(
      isNetworkOrTimeout ? ConnectionStatus.offline : connectionStatus.value,
      message: message,
    );
    if (willRetry) {
      _scheduleRetry(backoff);
    }
    return SubmissionSyncResult(
      confirmed: false,
      status: isConflictOrClientReject
          ? GrievanceReliabilityStatus.draftSaved
          : GrievanceReliabilityStatus.pendingSync,
      message: message,
      pendingRecord: preserved,
    );
  }

  void cancelScheduledRetries() {
    _retryTimer?.cancel();
    _retryTimer = null;
  }

  void resetForAuthChange() {
    cancelScheduledRetries();
    if (!_disposed) {
      connectionStatus.value = ConnectionStatus.online;
      statusMessage.value = null;
      if (!_connectionController.isClosed) {
        _connectionController.add(ConnectionStatus.online);
      }
    }
  }

  void _scheduleRetry(Duration delay) {
    if (_disposed || !_autoScheduleRetries) return;
    _retryTimer?.cancel();
    _retryTimer = Timer(delay, () {
      if (_disposed) return;
      unawaited(retryAllPending());
    });
  }

  /// Manual immediate retry bypassing exponential backoff wait.
  Future<SubmissionSyncResult> retryNow(String idempotencyKey) async {
    final record = await _store.getPendingByIdempotencyKey(idempotencyKey);
    if (record == null) {
      return const SubmissionSyncResult(
        confirmed: false,
        status: GrievanceReliabilityStatus.draftSaved,
        message: 'Pending submission was already cleared or not found.',
      );
    }
    return syncSubmission(record);
  }

  /// Retries all due pending submissions (or all when [force] is true).
  Future<List<SubmissionSyncResult>> retryAllPending({
    String? userId,
    bool force = false,
    bool ignoreBackoff = false,
  }) async {
    final effectiveUserId = userId ?? _activeUserIdProvider?.call();
    if (_activeUserIdProvider != null &&
        (effectiveUserId == null || effectiveUserId.isEmpty)) {
      return const <SubmissionSyncResult>[];
    }
    final pending =
        await _store.listPendingSubmissions(userId: effectiveUserId);
    final now = _clock().toUtc();
    final results = <SubmissionSyncResult>[];
    for (final entry in pending) {
      if (!force) {
        // Non-retryable client/auth errors clear nextRetryAt so background timers stop.
        if (entry.nextRetryAt == null && entry.attemptCount > 0) {
          continue;
        }
        if (!ignoreBackoff && entry.nextRetryAt != null && entry.nextRetryAt!.isAfter(now)) {
          continue;
        }
      }
      results.add(await syncSubmission(entry));
    }
    return results;
  }

  /// Deletes a draft via `DELETE /api/reliability/drafts/{id}` first when online
  /// so already-submitted drafts are never silently wiped locally.
  Future<OfflineDraftDeleteResult> deleteDraftWithResult(String draftId) async {
    final trimmed = draftId.trim();
    if (trimmed.isEmpty) {
      return const OfflineDraftDeleteResult(deleted: false);
    }
    final pending = await _store.getPendingByDraftId(trimmed);
    if (pending != null && isInFlight(pending.idempotencyKey)) {
      return const OfflineDraftDeleteResult(
        deleted: false,
        message: 'Submission is currently syncing. Please wait before deleting.',
      );
    }
    try {
      final response = await _api.delete<dynamic>(
        '/api/reliability/drafts/${Uri.encodeComponent(trimmed)}',
      );
      final code = response.statusCode ?? 0;
      if (code >= 200 && code < 300) {
        await _store.deleteDraft(trimmed);
        await _store.removePendingByDraftId(trimmed);
        if (!_disposed) onStateChanged?.call();
        return const OfflineDraftDeleteResult(
          deleted: true,
          remoteSynced: true,
        );
      }
      return const OfflineDraftDeleteResult(
        deleted: false,
        message: 'Unable to delete draft right now. Please try again.',
      );
    } on ApiException catch (e) {
      if (e.statusCode == 404) {
        // Purely local draft or already removed server-side.
        await _store.deleteDraft(trimmed);
        await _store.removePendingByDraftId(trimmed);
        if (!_disposed) onStateChanged?.call();
        return const OfflineDraftDeleteResult(
          deleted: true,
          remoteSynced: true,
        );
      }
      if (e.isNetworkError || e.isTimeout) {
        if (pending != null) {
          return const OfflineDraftDeleteResult(
            deleted: false,
            message:
                'Cannot confirm deletion while offline because this draft has a pending submission.',
          );
        }
        await _store.deleteDraft(trimmed);
        if (!_disposed) onStateChanged?.call();
        return const OfflineDraftDeleteResult(
          deleted: true,
          remoteSynced: false,
          message:
              'Draft removed on this device. It will still appear on the server until you reconnect.',
        );
      }
      return OfflineDraftDeleteResult(
        deleted: false,
        message: e.message,
      );
    } catch (_) {
      if (pending != null) {
        return const OfflineDraftDeleteResult(
          deleted: false,
          message:
              'Cannot confirm deletion while offline because this draft has a pending submission.',
        );
      }
      await _store.deleteDraft(trimmed);
      if (!_disposed) onStateChanged?.call();
      return const OfflineDraftDeleteResult(
        deleted: true,
        remoteSynced: false,
        message:
            'Draft removed on this device. It will still appear on the server until you reconnect.',
      );
    }
  }

  /// Removes a draft locally and attempts `DELETE /api/reliability/drafts/{id}` when online.
  Future<bool> deleteDraft(String draftId) async {
    final result = await deleteDraftWithResult(draftId);
    return result.deleted && result.remoteSynced;
  }

  void markOfflineSaved() {
    _emitConnection(
      ConnectionStatus.offline,
      message: ReliabilityMessages.offlineSaved,
    );
  }

  void markOnlineConfirmed(String ticketId) {
    _emitConnection(
      ConnectionStatus.online,
      message: ReliabilityMessages.submittedSuccessWithTicket(ticketId),
    );
  }

  static String? _extractTicketId(Map<String, dynamic>? data) {
    if (data == null) return null;
    for (final key in const <String>['ticket_id', 'reference_number']) {
      final direct = data[key]?.toString().trim();
      if (direct != null && direct.isNotEmpty) return direct;
    }
    final ticket = data['ticket'];
    if (ticket is Map<String, dynamic>) {
      for (final key in const <String>['ticket_id', 'reference_number']) {
        final nested = ticket[key]?.toString().trim();
        if (nested != null && nested.isNotEmpty) return nested;
      }
    }
    return null;
  }

  static String? _extractDepartment(Map<String, dynamic>? data) {
    if (data == null) return null;
    final direct = data['department']?.toString().trim();
    if (direct != null && direct.isNotEmpty) return direct;
    final ticket = data['ticket'];
    if (ticket is Map<String, dynamic>) {
      final nested = ticket['department']?.toString().trim();
      if (nested != null && nested.isNotEmpty) return nested;
    }
    return null;
  }

  void dispose() {
    _disposed = true;
    _retryTimer?.cancel();
    _retryTimer = null;
    _connectionController.close();
    connectionStatus.dispose();
    statusMessage.dispose();
  }
}

/// Reactive snapshot of locally saved drafts, pending submissions, and sync status.
@immutable
class OfflineReliabilityState {
  const OfflineReliabilityState({
    this.drafts = const <OfflineDraftRecord>[],
    this.pendingSubmissions = const <PendingSubmissionRecord>[],
    this.connectionStatus = ConnectionStatus.online,
    this.statusMessage,
    this.deleteMessage,
    this.retryingKeys = const <String>{},
    this.deletingDraftIds = const <String>{},
    this.hasLoaded = false,
  });

  final List<OfflineDraftRecord> drafts;
  final List<PendingSubmissionRecord> pendingSubmissions;
  final ConnectionStatus connectionStatus;
  final String? statusMessage;
  final String? deleteMessage;
  final Set<String> retryingKeys;
  final Set<String> deletingDraftIds;
  final bool hasLoaded;

  bool get isOffline => connectionStatus == ConnectionStatus.offline;
  bool get isSyncing => retryingKeys.isNotEmpty;

  OfflineReliabilityState copyWith({
    List<OfflineDraftRecord>? drafts,
    List<PendingSubmissionRecord>? pendingSubmissions,
    ConnectionStatus? connectionStatus,
    String? statusMessage,
    bool clearStatusMessage = false,
    String? deleteMessage,
    bool clearDeleteMessage = false,
    Set<String>? retryingKeys,
    Set<String>? deletingDraftIds,
    bool? hasLoaded,
  }) {
    return OfflineReliabilityState(
      drafts: drafts ?? this.drafts,
      pendingSubmissions: pendingSubmissions ?? this.pendingSubmissions,
      connectionStatus: connectionStatus ?? this.connectionStatus,
      statusMessage:
          clearStatusMessage ? null : (statusMessage ?? this.statusMessage),
      deleteMessage:
          clearDeleteMessage ? null : (deleteMessage ?? this.deleteMessage),
      retryingKeys: retryingKeys ?? this.retryingKeys,
      deletingDraftIds: deletingDraftIds ?? this.deletingDraftIds,
      hasLoaded: hasLoaded ?? this.hasLoaded,
    );
  }
}

final submissionSyncServiceProvider = Provider<SubmissionSyncService>((ref) {
  final store = ref.watch(offlineGrievanceStoreProvider);
  final api = ref.watch(apiClientProvider);
  final service = SubmissionSyncService(
    store: store,
    api: api,
    activeUserIdProvider: () => ref.read(authProvider).user?.id,
  );
  ref.onDispose(service.dispose);
  return service;
});

class OfflineReliabilityNotifier extends Notifier<OfflineReliabilityState> {
  @override
  OfflineReliabilityState build() {
    final service = ref.read(submissionSyncServiceProvider);
    service.onStateChanged = () {
      if (ref.mounted) {
        unawaited(refresh());
      }
    };
    ref.listen<AuthState>(authProvider, (prev, next) {
      final prevUserId = prev?.user?.id;
      final nextUserId = next.user?.id;
      if (prevUserId != nextUserId || prev?.status != next.status) {
        service.resetForAuthChange();
        if (ref.mounted) {
          state = const OfflineReliabilityState(hasLoaded: true);
          if (nextUserId != null && nextUserId.isNotEmpty) {
            unawaited(refresh());
          }
        }
      }
    });
    ref.onDispose(() {
      service.onStateChanged = null;
    });
    final initialUserId = _userId;
    if (initialUserId != null && initialUserId.isNotEmpty) {
      unawaited(refresh());
    }
    return OfflineReliabilityState(
      connectionStatus: service.connectionStatus.value,
      statusMessage: service.statusMessage.value,
      hasLoaded: initialUserId == null || initialUserId.isEmpty,
    );
  }

  OfflineGrievanceStore get _store => ref.read(offlineGrievanceStoreProvider);
  SubmissionSyncService get _service => ref.read(submissionSyncServiceProvider);
  String? get _userId => ref.read(authProvider).user?.id;

  void clearDeleteMessage() {
    if (state.deleteMessage != null) {
      state = state.copyWith(clearDeleteMessage: true);
    }
  }

  Future<void> refresh() async {
    final userId = _userId;
    if (userId == null || userId.isEmpty) {
      if (!ref.mounted) return;
      state = state.copyWith(
        drafts: const <OfflineDraftRecord>[],
        pendingSubmissions: const <PendingSubmissionRecord>[],
        connectionStatus: ConnectionStatus.online,
        clearStatusMessage: true,
        clearDeleteMessage: true,
        retryingKeys: const <String>{},
        deletingDraftIds: const <String>{},
        hasLoaded: true,
      );
      return;
    }
    final rawDrafts = await _store.listDrafts(userId: userId);
    final rawPending = await _store.listPendingSubmissions(userId: userId);
    // Reconcile orphaned SYNCING flags left over from an app restart/kill.
    final pending = rawPending
        .map((p) => (p.status == GrievanceReliabilityStatus.syncing &&
                !_service.isInFlight(p.idempotencyKey))
            ? p.copyWith(status: GrievanceReliabilityStatus.pendingSync)
            : p)
        .toList(growable: false);
    final inFlightDraftIds = pending
        .where((p) => _service.isInFlight(p.idempotencyKey))
        .map((p) => p.draftId)
        .toSet();
    final drafts = rawDrafts
        .map((d) => (d.submissionStatus == GrievanceReliabilityStatus.syncing &&
                !inFlightDraftIds.contains(d.draftId))
            ? d.copyWith(submissionStatus: GrievanceReliabilityStatus.pendingSync)
            : d)
        .toList(growable: false);
    if (!ref.mounted || _userId != userId) return;
    state = state.copyWith(
      drafts: drafts,
      pendingSubmissions: pending,
      connectionStatus: _service.connectionStatus.value,
      statusMessage: _service.statusMessage.value,
      clearStatusMessage: _service.statusMessage.value == null,
      hasLoaded: true,
    );
  }

  Future<void> saveDraft(OfflineDraftRecord record) async {
    final userId = _userId;
    if (userId == null || userId.isEmpty || record.userId != userId) return;
    await _store.saveDraft(record);
    await refresh();
  }

  Future<OfflineDraftDeleteResult> deleteDraft(String draftId) async {
    if (state.deletingDraftIds.contains(draftId)) {
      return const OfflineDraftDeleteResult(deleted: false);
    }
    if (ref.mounted) {
      state = state.copyWith(
        deletingDraftIds: <String>{...state.deletingDraftIds, draftId},
        clearDeleteMessage: true,
      );
    }
    try {
      final result = await _service.deleteDraftWithResult(draftId);
      if (ref.mounted) {
        await refresh();
        if (result.message != null && result.message!.trim().isNotEmpty) {
          state = state.copyWith(deleteMessage: result.message);
        }
      }
      return result;
    } finally {
      if (ref.mounted) {
        final next = <String>{...state.deletingDraftIds}..remove(draftId);
        state = state.copyWith(deletingDraftIds: next);
      }
    }
  }

  Future<SubmissionSyncResult> retrySubmission(String idempotencyKey) async {
    if (ref.mounted) {
      state = state.copyWith(
        retryingKeys: <String>{...state.retryingKeys, idempotencyKey},
      );
    }
    try {
      final result = await _service.retryNow(idempotencyKey);
      if (ref.mounted) {
        await refresh();
      }
      return result;
    } finally {
      if (ref.mounted) {
        final next = <String>{...state.retryingKeys}..remove(idempotencyKey);
        state = state.copyWith(retryingKeys: next);
      }
    }
  }

  Future<List<SubmissionSyncResult>> retryAllPending({bool force = false}) {
    return _service.retryAllPending(userId: _userId, force: force);
  }
}

final offlineReliabilityProvider =
    NotifierProvider<OfflineReliabilityNotifier, OfflineReliabilityState>(
  OfflineReliabilityNotifier.new,
);
