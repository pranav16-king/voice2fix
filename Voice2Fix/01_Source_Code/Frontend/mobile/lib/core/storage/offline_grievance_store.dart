import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/chat/chat_models.dart';
import '../config/api_config.dart';

/// Canonical submission & reliability states for Extension 05.
enum GrievanceReliabilityStatus {
  draftSaved('DRAFT_SAVED', 'Draft Saved'),
  offline('OFFLINE', 'Offline'),
  pendingSync('PENDING_SYNC', 'Pending Submission'),
  syncing('SYNCING', 'Synchronizing'),
  submitted('SUBMITTED', 'Submitted Successfully'),
  awaitingReply('AWAITING_REPLY', 'Awaiting Your Reply'),
  reminderReceived('REMINDER_RECEIVED', 'Reminder Received'),
  humanFollowupRequired('HUMAN_FOLLOWUP_REQUIRED', 'Human Follow-up Required');

  const GrievanceReliabilityStatus(this.apiValue, this.label);

  final String apiValue;
  final String label;

  static GrievanceReliabilityStatus fromRaw(String? raw) {
    final normalized = (raw ?? '').trim().toUpperCase();
    for (final value in GrievanceReliabilityStatus.values) {
      if (value.apiValue == normalized || value.name.toUpperCase() == normalized) {
        return value;
      }
    }
    return GrievanceReliabilityStatus.draftSaved;
  }
}

/// Locally persisted unfinished grievance draft surviving app restarts and offline mode.
@immutable
class OfflineDraftRecord {
  const OfflineDraftRecord({
    required this.draftId,
    required this.userId,
    required this.category,
    required this.subcategory,
    required this.description,
    required this.location,
    required this.requiredFields,
    required this.attachments,
    required this.conversationProgress,
    required this.updatedAt,
    required this.submissionStatus,
    required this.missingDetails,
    this.draftSnapshot,
  });

  final String draftId;
  final String userId;
  final String category;
  final String subcategory;
  final String description;
  final String location;
  final Map<String, dynamic> requiredFields;
  final List<Map<String, dynamic>> attachments;
  final Map<String, dynamic> conversationProgress;
  final DateTime updatedAt;
  final GrievanceReliabilityStatus submissionStatus;
  final List<String> missingDetails;
  final Map<String, dynamic>? draftSnapshot;

  bool get isFinished => submissionStatus == GrievanceReliabilityStatus.submitted;

  bool get isComplete =>
      missingDetails.isEmpty &&
      description.trim().isNotEmpty &&
      location.trim().isNotEmpty;

  String get completionStatus {
    if (submissionStatus == GrievanceReliabilityStatus.submitted) {
      return 'Submitted';
    }
    if (submissionStatus == GrievanceReliabilityStatus.pendingSync ||
        submissionStatus == GrievanceReliabilityStatus.syncing) {
      return 'Queued for submission';
    }
    if (isComplete) return 'Ready to submit';
    final missing = <String>[
      ...missingDetails,
      if (description.trim().isEmpty && !missingDetails.contains('description'))
        'description',
      if (location.trim().isEmpty && !missingDetails.contains('location'))
        'location',
    ];
    if (missing.isEmpty) return 'In progress';
    return 'Missing: ${missing.join(', ')}';
  }

  OfflineDraftRecord copyWith({
    String? userId,
    String? category,
    String? subcategory,
    String? description,
    String? location,
    Map<String, dynamic>? requiredFields,
    List<Map<String, dynamic>>? attachments,
    Map<String, dynamic>? conversationProgress,
    DateTime? updatedAt,
    GrievanceReliabilityStatus? submissionStatus,
    List<String>? missingDetails,
    Map<String, dynamic>? draftSnapshot,
  }) {
    return OfflineDraftRecord(
      draftId: draftId,
      userId: userId ?? this.userId,
      category: category ?? this.category,
      subcategory: subcategory ?? this.subcategory,
      description: description ?? this.description,
      location: location ?? this.location,
      requiredFields: requiredFields ?? this.requiredFields,
      attachments: attachments ?? this.attachments,
      conversationProgress: conversationProgress ?? this.conversationProgress,
      updatedAt: updatedAt ?? this.updatedAt,
      submissionStatus: submissionStatus ?? this.submissionStatus,
      missingDetails: missingDetails ?? this.missingDetails,
      draftSnapshot: draftSnapshot ?? this.draftSnapshot,
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'draft_id': draftId,
      'user_id': userId,
      'category': category,
      'subcategory': subcategory,
      'description': description,
      'location': location,
      'required_fields': requiredFields,
      'attachments': attachments,
      'conversation_progress': conversationProgress,
      'updated_at': updatedAt.toUtc().toIso8601String(),
      'submission_status': submissionStatus.apiValue,
      'missing_details': missingDetails,
      if (draftSnapshot != null) 'draft_snapshot': draftSnapshot,
    };
  }

  factory OfflineDraftRecord.fromJson(Map<String, dynamic> json) {
    final rawReq = json['required_fields'];
    final rawAtts = json['attachments'];
    final rawProgress = json['conversation_progress'];
    final rawMissing = json['missing_details'];
    final rawSnapshot = json['draft_snapshot'];
    final rawUpdated = json['updated_at']?.toString();

    return OfflineDraftRecord(
      draftId: (json['draft_id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      category: (json['category'] ?? '').toString(),
      subcategory: (json['subcategory'] ?? '').toString(),
      description: (json['description'] ?? '').toString(),
      location: (json['location'] ?? '').toString(),
      requiredFields: rawReq is Map<String, dynamic>
          ? Map<String, dynamic>.from(rawReq)
          : const <String, dynamic>{},
      attachments: rawAtts is List
          ? rawAtts
              .whereType<Map<String, dynamic>>()
              .map(Map<String, dynamic>.from)
              .toList(growable: false)
          : const <Map<String, dynamic>>[],
      conversationProgress: rawProgress is Map<String, dynamic>
          ? Map<String, dynamic>.from(rawProgress)
          : const <String, dynamic>{},
      updatedAt: (rawUpdated != null ? DateTime.tryParse(rawUpdated) : null) ??
          DateTime.fromMillisecondsSinceEpoch(0, isUtc: true),
      submissionStatus: GrievanceReliabilityStatus.fromRaw(
        json['submission_status']?.toString(),
      ),
      missingDetails: rawMissing is List
          ? rawMissing
              .map((e) => e.toString())
              .where((e) => e.isNotEmpty)
              .toList(growable: false)
          : const <String>[],
      draftSnapshot: rawSnapshot is Map<String, dynamic>
          ? Map<String, dynamic>.from(rawSnapshot)
          : null,
    );
  }

  /// Builds a persistent offline record from an active [GrievanceDraft].
  factory OfflineDraftRecord.fromGrievanceDraft(
    GrievanceDraft draft, {
    required String userId,
    GrievanceReliabilityStatus status = GrievanceReliabilityStatus.draftSaved,
    Map<String, dynamic> conversationProgress = const <String, dynamic>{},
    DateTime? now,
  }) {
    final attachmentMeta = draft.attachments
        .map((a) => <String, dynamic>{
              'att_id': a.attId,
              'filename': a.filename,
              'file_uri': a.fileUri,
              'thumbnail_uri': a.thumbnailUri,
              'size_bytes': a.sizeBytes,
              'exif_stripped': a.exifStripped,
              'contains_faces': a.containsFaces,
            })
        .toList(growable: false);

    final snapshot = <String, dynamic>{
      'draft_id': draft.draftId,
      'session_id': draft.sessionId,
      'version': draft.version,
      'status': draft.status,
      'language': draft.language,
      'category_id': draft.categoryId,
      'category': draft.category,
      'subcategory': draft.subcategory,
      'department': draft.department,
      'description': draft.description,
      'description_en': draft.descriptionEn,
      'location': draft.location,
      if (draft.latitude != null) 'latitude': draft.latitude,
      if (draft.longitude != null) 'longitude': draft.longitude,
      'broad_location_taluka': draft.broadLocationTaluka,
      'broad_location_locality': draft.broadLocationLocality,
      'ward': draft.ward,
      'urgency': draft.urgency.apiValue,
      'missing_details': draft.missingDetails,
      'photo_declined': draft.photoDeclined,
      'is_possibly_sensitive': draft.isPossiblySensitive,
      'confidence': draft.confidence,
      'attachments': attachmentMeta,
      'duration_text': draft.durationText,
      if (draft.affectedHouseholdsCount != null)
        'affected_households': draft.affectedHouseholdsCount,
      'affected_households_unit': draft.affectedHouseholdsUnit,
      'affected_scope': draft.affectedScope,
      if (draft.affectedPeopleDisplay.isNotEmpty)
        'affected_people': <String, dynamic>{
          'display': draft.affectedPeopleDisplay,
        },
      'verbatim_transcript': draft.verbatimTranscript,
      'corrected_transcript': draft.correctedTranscript,
      'confirmed_speech_language': draft.confirmedLanguage,
      'district': draft.district,
      'landmark': draft.landmark,
      'street': draft.street,
      'conversation_state': draft.conversationState,
      'can_submit': draft.canSubmit,
      'ready_for_review': draft.readyForReview,
      'instruction_count': draft.instructionCount,
      'memory_summary': draft.memorySummary,
      if (draft.priority != null) 'priority': draft.priority!.apiValue,
      if (draft.priorityScore != null) 'priority_score': draft.priorityScore,
      'severity': draft.severity ?? '',
      'safety_risk': draft.safetyRisk ?? '',
      'priority_reasons': draft.priorityReasons,
      'unknown_factors': draft.unknownFactors,
      'policy_version': draft.policyVersion ?? '',
      'ai_summary': draft.aiSummary,
    };

    return OfflineDraftRecord(
      draftId: draft.draftId,
      userId: userId,
      category: draft.category,
      subcategory: draft.subcategory,
      description: draft.description,
      location: draft.location,
      requiredFields: <String, dynamic>{
        'category_id': draft.categoryId,
        'category': draft.category,
        'subcategory': draft.subcategory,
        'department': draft.department,
        'location': draft.location,
        'ward': draft.ward,
        'urgency': draft.urgency.apiValue,
        'description': draft.description,
        if (draft.latitude != null) 'latitude': draft.latitude,
        if (draft.longitude != null) 'longitude': draft.longitude,
      },
      attachments: attachmentMeta,
      conversationProgress: <String, dynamic>{
        'session_id': draft.sessionId,
        'conversation_state': draft.conversationState,
        'ready_for_review': draft.readyForReview,
        'version': draft.version,
        ...conversationProgress,
      },
      updatedAt: (now ?? DateTime.now()).toUtc(),
      submissionStatus: status,
      missingDetails: List<String>.unmodifiable(draft.missingDetails),
      draftSnapshot: snapshot,
    );
  }

  /// Restores this persisted record into a [GrievanceDraft] preserving its exact `draft_id`.
  GrievanceDraft toGrievanceDraft() {
    final base = draftSnapshot != null
        ? Map<String, dynamic>.from(draftSnapshot!)
        : <String, dynamic>{
            'draft_id': draftId,
            'session_id': conversationProgress['session_id']?.toString() ?? '',
            'version': conversationProgress['version'] ?? 1,
            'status': submissionStatus == GrievanceReliabilityStatus.submitted
                ? 'CONFIRMED'
                : 'DRAFT',
            'category': category,
            'subcategory': subcategory,
            'description': description,
            'location': location,
            'missing_details': missingDetails,
            'attachments': attachments,
            'urgency': requiredFields['urgency'] ?? 'MEDIUM',
          };
    base['draft_id'] = draftId;
    return GrievanceDraft.fromJson(base);
  }
}

/// Locally queued submission awaiting server confirmation (`ticket_id`).
///
/// The `idempotencyKey` is immutable after creation so retries always reuse the
/// exact same key generated once before the first submission attempt.
/// `serverTicketId` remains null until confirmed by HTTP 200 with `ticket_id`.
@immutable
class PendingSubmissionRecord {
  const PendingSubmissionRecord({
    required this.idempotencyKey,
    required this.draftId,
    required this.userId,
    required this.payload,
    required this.attemptCount,
    required this.status,
    this.lastRetryAt,
    this.nextRetryAt,
    this.serverTicketId,
    this.lastError,
  }) : assert(idempotencyKey != '');

  final String idempotencyKey;
  final String draftId;
  final String userId;
  final Map<String, dynamic> payload;
  final int attemptCount;
  final DateTime? lastRetryAt;
  final DateTime? nextRetryAt;
  final GrievanceReliabilityStatus status;
  final String? serverTicketId;
  final String? lastError;

  /// Intentionally excludes `idempotencyKey` so it cannot mutate across retries.
  PendingSubmissionRecord copyWith({
    Map<String, dynamic>? payload,
    int? attemptCount,
    DateTime? lastRetryAt,
    DateTime? nextRetryAt,
    bool clearNextRetryAt = false,
    GrievanceReliabilityStatus? status,
    String? serverTicketId,
    String? lastError,
    bool clearLastError = false,
  }) {
    return PendingSubmissionRecord(
      idempotencyKey: idempotencyKey,
      draftId: draftId,
      userId: userId,
      payload: payload ?? this.payload,
      attemptCount: attemptCount ?? this.attemptCount,
      lastRetryAt: lastRetryAt ?? this.lastRetryAt,
      nextRetryAt:
          clearNextRetryAt ? null : (nextRetryAt ?? this.nextRetryAt),
      status: status ?? this.status,
      serverTicketId: serverTicketId ?? this.serverTicketId,
      lastError: clearLastError ? null : (lastError ?? this.lastError),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'idempotency_key': idempotencyKey,
      'draft_id': draftId,
      'user_id': userId,
      'payload': payload,
      'attempt_count': attemptCount,
      if (lastRetryAt != null)
        'last_retry_at': lastRetryAt!.toUtc().toIso8601String(),
      if (nextRetryAt != null)
        'next_retry_at': nextRetryAt!.toUtc().toIso8601String(),
      'status': status.apiValue,
      if (serverTicketId != null && serverTicketId!.isNotEmpty)
        'server_ticket_id': serverTicketId,
      if (lastError != null && lastError!.isNotEmpty) 'last_error': lastError,
    };
  }

  factory PendingSubmissionRecord.fromJson(Map<String, dynamic> json) {
    final rawPayload = json['payload'];
    final rawLast = json['last_retry_at']?.toString();
    final rawNext = json['next_retry_at']?.toString();
    final rawTicket = json['server_ticket_id']?.toString().trim();
    final rawError = json['last_error']?.toString().trim();

    return PendingSubmissionRecord(
      idempotencyKey: (json['idempotency_key'] ?? '').toString(),
      draftId: (json['draft_id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      payload: rawPayload is Map<String, dynamic>
          ? Map<String, dynamic>.from(rawPayload)
          : const <String, dynamic>{},
      attemptCount: (json['attempt_count'] is num)
          ? (json['attempt_count'] as num).toInt()
          : 0,
      lastRetryAt: rawLast != null ? DateTime.tryParse(rawLast) : null,
      nextRetryAt: rawNext != null ? DateTime.tryParse(rawNext) : null,
      status: GrievanceReliabilityStatus.fromRaw(json['status']?.toString()),
      serverTicketId:
          (rawTicket != null && rawTicket.isNotEmpty) ? rawTicket : null,
      lastError: (rawError != null && rawError.isNotEmpty) ? rawError : null,
    );
  }
}

/// Persistent `SharedPreferences`-backed store for offline drafts and pending submissions.
///
/// Never generates local `GRV-...` reference numbers and never marks a submission
/// as submitted without a server-confirmed `ticket_id`.
class OfflineGrievanceStore {
  OfflineGrievanceStore({SharedPreferences? prefs}) : _prefs = prefs;

  static const String draftsStorageKey = 'voice2fix_offline_drafts_v1';
  static const String pendingStorageKey = 'voice2fix_pending_submissions_v1';

  SharedPreferences? _prefs;
  Future<void> _opChain = Future<void>.value();
  static final Random _secureRandom = _createSecureRandom();

  /// Serializes read-modify-write mutations so concurrent calls never lose writes
  /// or mint duplicate idempotency keys for the same `draftId`.
  Future<T> _serialized<T>(Future<T> Function() action) {
    final completer = Completer<T>();
    _opChain = _opChain.then((_) async {
      try {
        completer.complete(await action());
      } catch (err, stack) {
        completer.completeError(err, stack);
      }
    });
    return completer.future;
  }

  static Random _createSecureRandom() {
    try {
      return Random.secure();
    } catch (_) {
      return Random();
    }
  }

  /// Generates a UUID v4 idempotency key (never a `GRV-...` ticket ID).
  static String generateIdempotencyKey() {
    final bytes = List<int>.generate(16, (_) => _secureRandom.nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    String hex(int b) => b.toRadixString(16).padLeft(2, '0');
    final h = bytes.map(hex).join();
    return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20, 32)}';
  }

  Future<SharedPreferences> _getPrefs() async {
    return _prefs ??= await SharedPreferences.getInstance();
  }

  Future<List<Map<String, dynamic>>> _readList(String key) async {
    final prefs = await _getPrefs();
    final raw = prefs.getString(key);
    if (raw == null || raw.trim().isEmpty) return <Map<String, dynamic>>[];
    try {
      final decoded = jsonDecode(raw);
      if (decoded is! List) return <Map<String, dynamic>>[];
      return decoded
          .whereType<Map<String, dynamic>>()
          .map(Map<String, dynamic>.from)
          .toList(growable: true);
    } catch (_) {
      return <Map<String, dynamic>>[];
    }
  }

  Future<void> _writeList(String key, List<Map<String, dynamic>> items) async {
    final prefs = await _getPrefs();
    await prefs.setString(key, jsonEncode(items));
  }

  Future<List<OfflineDraftRecord>> listDrafts({
    String? userId,
    bool includeSubmitted = false,
  }) async {
    final rows = await _readList(draftsStorageKey);
    final drafts = rows
        .map(OfflineDraftRecord.fromJson)
        .where((d) => d.draftId.isNotEmpty)
        .where((d) => userId == null || (userId.isNotEmpty && d.userId == userId))
        .where((d) => includeSubmitted || !d.isFinished)
        .toList(growable: true);
    drafts.sort((a, b) => b.updatedAt.compareTo(a.updatedAt));
    return List<OfflineDraftRecord>.unmodifiable(drafts);
  }

  Future<OfflineDraftRecord?> getDraft(String draftId) async {
    if (draftId.trim().isEmpty) return null;
    final rows = await _readList(draftsStorageKey);
    for (final row in rows) {
      final record = OfflineDraftRecord.fromJson(row);
      if (record.draftId == draftId) return record;
    }
    return null;
  }

  Future<void> saveDraft(OfflineDraftRecord draft) async {
    if (draft.draftId.trim().isEmpty) return;
    await _serialized(() async {
      final rows = await _readList(draftsStorageKey);
      rows.removeWhere((row) => row['draft_id']?.toString() == draft.draftId);
      rows.insert(0, draft.toJson());
      await _writeList(draftsStorageKey, rows);
    });
  }

  Future<void> updateDraftStatus(
    String draftId,
    GrievanceReliabilityStatus status, {
    DateTime? updatedAt,
  }) async {
    if (draftId.trim().isEmpty) return;
    await _serialized(() async {
      final rows = await _readList(draftsStorageKey);
      final idx = rows.indexWhere((row) => row['draft_id']?.toString() == draftId);
      if (idx == -1) return;
      final existing = OfflineDraftRecord.fromJson(rows[idx]);
      rows.removeAt(idx);
      rows.insert(
        0,
        existing
            .copyWith(
              submissionStatus: status,
              updatedAt: (updatedAt ?? DateTime.now()).toUtc(),
            )
            .toJson(),
      );
      await _writeList(draftsStorageKey, rows);
    });
  }

  Future<void> deleteDraft(String draftId) async {
    if (draftId.trim().isEmpty) return;
    await _serialized(() async {
      final rows = await _readList(draftsStorageKey);
      rows.removeWhere((row) => row['draft_id']?.toString() == draftId);
      await _writeList(draftsStorageKey, rows);
    });
  }

  Future<List<PendingSubmissionRecord>> listPendingSubmissions({
    String? userId,
  }) async {
    final rows = await _readList(pendingStorageKey);
    final pending = rows
        .map(PendingSubmissionRecord.fromJson)
        .where((p) => p.idempotencyKey.isNotEmpty && p.draftId.isNotEmpty)
        .where((p) => userId == null || (userId.isNotEmpty && p.userId == userId))
        .toList(growable: true);
    pending.sort((a, b) {
      final aTime = a.lastRetryAt ?? a.nextRetryAt ?? DateTime.fromMillisecondsSinceEpoch(0);
      final bTime = b.lastRetryAt ?? b.nextRetryAt ?? DateTime.fromMillisecondsSinceEpoch(0);
      return bTime.compareTo(aTime);
    });
    return List<PendingSubmissionRecord>.unmodifiable(pending);
  }

  Future<PendingSubmissionRecord?> getPendingByDraftId(String draftId) async {
    if (draftId.trim().isEmpty) return null;
    final rows = await _readList(pendingStorageKey);
    for (final row in rows) {
      final record = PendingSubmissionRecord.fromJson(row);
      if (record.draftId == draftId && record.idempotencyKey.isNotEmpty) {
        return record;
      }
    }
    return null;
  }

  Future<PendingSubmissionRecord?> getPendingByIdempotencyKey(
    String idempotencyKey,
  ) async {
    if (idempotencyKey.trim().isEmpty) return null;
    final rows = await _readList(pendingStorageKey);
    for (final row in rows) {
      final record = PendingSubmissionRecord.fromJson(row);
      if (record.idempotencyKey == idempotencyKey) return record;
    }
    return null;
  }

  /// Creates a `PENDING_SYNC` entry with a brand-new `idempotency_key` ONCE,
  /// or returns the existing record untouched if one already exists for [draftId].
  Future<PendingSubmissionRecord> enqueueOrGetPending({
    required String draftId,
    required String userId,
    required Map<String, dynamic> payload,
    GrievanceReliabilityStatus status = GrievanceReliabilityStatus.pendingSync,
  }) {
    return _serialized(() async {
      final rows = await _readList(pendingStorageKey);
      for (final row in rows) {
        final existing = PendingSubmissionRecord.fromJson(row);
        if (existing.draftId == draftId && existing.idempotencyKey.isNotEmpty) {
          return existing;
        }
      }
      final record = PendingSubmissionRecord(
        idempotencyKey: generateIdempotencyKey(),
        draftId: draftId,
        userId: userId,
        payload: Map<String, dynamic>.from(payload),
        attemptCount: 0,
        status: status,
        serverTicketId: null,
      );
      rows.insert(0, record.toJson());
      await _writeList(pendingStorageKey, rows);
      return record;
    });
  }

  Future<void> savePending(PendingSubmissionRecord record) async {
    if (record.idempotencyKey.trim().isEmpty) return;
    await _serialized(() async {
      final rows = await _readList(pendingStorageKey);
      rows.removeWhere(
        (row) => row['idempotency_key']?.toString() == record.idempotencyKey,
      );
      rows.insert(0, record.toJson());
      await _writeList(pendingStorageKey, rows);
    });
  }

  /// Removes a pending submission ONLY after confirmed server receipt with `ticket_id`.
  Future<void> removePending(String idempotencyKey) async {
    if (idempotencyKey.trim().isEmpty) return;
    await _serialized(() async {
      final rows = await _readList(pendingStorageKey);
      rows.removeWhere(
        (row) => row['idempotency_key']?.toString() == idempotencyKey,
      );
      await _writeList(pendingStorageKey, rows);
    });
  }

  /// Removes any pending submission associated with an explicitly deleted draft.
  Future<void> removePendingByDraftId(String draftId) async {
    if (draftId.trim().isEmpty) return;
    await _serialized(() async {
      final rows = await _readList(pendingStorageKey);
      rows.removeWhere((row) => row['draft_id']?.toString() == draftId);
      await _writeList(pendingStorageKey, rows);
    });
  }
}

final offlineGrievanceStoreProvider = Provider<OfflineGrievanceStore>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return OfflineGrievanceStore(prefs: prefs);
});
