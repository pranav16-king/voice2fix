import 'package:flutter/foundation.dart';

/// Evidence attachment linked to a submitted grievance ticket or work order.
@immutable
class TicketAttachment {
  const TicketAttachment({
    required this.id,
    required this.fileUri,
    this.thumbnailUri,
    this.filename,
    this.kind = 'before',
    this.aiObservation,
    this.aiConfidence,
    this.createdAt,
  });

  final String id;
  final String fileUri;
  final String? thumbnailUri;
  final String? filename;
  final String kind; // 'before' | 'after' | 'dispute'
  final String? aiObservation;
  final double? aiConfidence;
  final DateTime? createdAt;

  factory TicketAttachment.fromJson(Map<String, dynamic> json) {
    final vision = json['vision_note_json'] ?? json['ai_note'];
    String? obs;
    double? conf;
    if (vision is Map<String, dynamic>) {
      obs = (vision['observation'] ?? vision['summary'])?.toString();
      final rawConf = vision['confidence'];
      if (rawConf is num) conf = rawConf.toDouble();
    }
    final rawDate = json['created_at'] ?? json['added_at'];
    return TicketAttachment(
      id: (json['att_id'] ?? json['id'] ?? '').toString(),
      fileUri: (json['file_uri'] ?? json['file'] ?? json['url'] ?? '').toString(),
      thumbnailUri: (json['thumbnail_uri'] ?? json['thumb_uri'])?.toString(),
      filename: json['filename']?.toString(),
      kind: (json['kind'] ?? 'before').toString(),
      aiObservation: obs,
      aiConfidence: conf,
      createdAt: rawDate is String ? DateTime.tryParse(rawDate) : null,
    );
  }
}

/// Grievance ticket model hydrated from `/api/grievances` & `/api/grievances/{id}`.
@immutable
class GrievanceTicket {
  const GrievanceTicket({
    required this.ticketId,
    required this.status,
    required this.category,
    this.subcategory = '',
    this.department = '',
    this.departmentId,
    this.draftId,
    this.incidentId,
    this.urgency = 'MEDIUM',
    this.priorityBand = 'MEDIUM',
    this.priorityScore,
    this.description = '',
    this.descriptionScrubbed = '',
    this.summaryEn = '',
    this.language = 'en',
    this.location = '',
    this.broadLocationTaluka = '',
    this.broadLocationLocality = '',
    this.sensitive = false,
    this.identityHiding = false,
    this.restricted = false,
    this.slaDays = 5,
    this.slaDeadline,
    this.wasDisputed = false,
    this.reopenCount = 0,
    this.resolutionText,
    this.beforePhotoUrl,
    this.afterPhotoUrl,
    this.aiVerification,
    this.attachments = const <TicketAttachment>[],
    this.createdAt,
    this.updatedAt,
    this.resolvedAt,
    this.closedAt,
  });

  final String ticketId;
  final String status;
  final String category;
  final String subcategory;
  final String department;
  final String? departmentId;
  final String? draftId;
  final String? incidentId;
  final String urgency;
  final String priorityBand;
  final double? priorityScore;
  final String description;
  final String descriptionScrubbed;
  final String summaryEn;
  final String language;
  final String location;
  final String broadLocationTaluka;
  final String broadLocationLocality;
  final bool sensitive;
  final bool identityHiding;
  final bool restricted;
  final int slaDays;
  final DateTime? slaDeadline;
  final bool wasDisputed;
  final int reopenCount;
  final String? resolutionText;
  final String? beforePhotoUrl;
  final String? afterPhotoUrl;
  final Map<String, dynamic>? aiVerification;
  final List<TicketAttachment> attachments;
  final DateTime? createdAt;
  final DateTime? updatedAt;
  final DateTime? resolvedAt;
  final DateTime? closedAt;

  String get displayTitle {
    if (summaryEn.trim().isNotEmpty) return summaryEn.trim();
    if (descriptionScrubbed.trim().isNotEmpty) return descriptionScrubbed.trim();
    if (description.trim().isNotEmpty) return description.trim();
    if (subcategory.trim().isNotEmpty) return '$category · $subcategory';
    return category;
  }

  String get normalizedStatus => status.trim().toLowerCase();

  bool get isResolvedStage =>
      normalizedStatus == 'resolved' ||
      normalizedStatus == 'resolution_proposed' ||
      normalizedStatus == 'resolved_pending_citizen';

  bool get isClosed =>
      normalizedStatus == 'closed' || normalizedStatus == 'closed_auto';

  bool get isSevere =>
      urgency.trim().toUpperCase() == 'HIGH' ||
      urgency.trim().toUpperCase() == 'CRITICAL' ||
      priorityBand.trim().toUpperCase() == 'CRITICAL' ||
      priorityBand.trim().toUpperCase() == 'HIGH';

  GrievanceTicket copyWith({
    String? status,
    String? priorityBand,
    bool? wasDisputed,
    int? reopenCount,
    String? resolutionText,
    List<TicketAttachment>? attachments,
    DateTime? updatedAt,
    DateTime? closedAt,
  }) {
    return GrievanceTicket(
      ticketId: ticketId,
      status: status ?? this.status,
      category: category,
      subcategory: subcategory,
      department: department,
      departmentId: departmentId,
      draftId: draftId,
      incidentId: incidentId,
      urgency: urgency,
      priorityBand: priorityBand ?? this.priorityBand,
      priorityScore: priorityScore,
      description: description,
      descriptionScrubbed: descriptionScrubbed,
      summaryEn: summaryEn,
      language: language,
      location: location,
      broadLocationTaluka: broadLocationTaluka,
      broadLocationLocality: broadLocationLocality,
      sensitive: sensitive,
      identityHiding: identityHiding,
      restricted: restricted,
      slaDays: slaDays,
      slaDeadline: slaDeadline,
      wasDisputed: wasDisputed ?? this.wasDisputed,
      reopenCount: reopenCount ?? this.reopenCount,
      resolutionText: resolutionText ?? this.resolutionText,
      beforePhotoUrl: beforePhotoUrl,
      afterPhotoUrl: afterPhotoUrl,
      aiVerification: aiVerification,
      attachments: attachments ?? this.attachments,
      createdAt: createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
      resolvedAt: resolvedAt,
      closedAt: closedAt ?? this.closedAt,
    );
  }

  factory GrievanceTicket.fromJson(Map<String, dynamic> json) {
    final rawAttachments = json['attachments'];
    final parsedAttachments = <TicketAttachment>[];
    if (rawAttachments is List) {
      for (final item in rawAttachments) {
        if (item is Map<String, dynamic>) {
          parsedAttachments.add(TicketAttachment.fromJson(item));
        }
      }
    }

    final workOrder = json['work_order'] is Map<String, dynamic>
        ? json['work_order'] as Map<String, dynamic>
        : null;
    final rawBefore = json['before_photo_url'] ?? workOrder?['before_photo_url'];
    final rawAfter = json['after_photo_url'] ?? workOrder?['after_photo_url'];
    final rawAiVerification = json['ai_verification'] ??
        json['ai_verification_json'] ??
        workOrder?['ai_verification_json'];

    return GrievanceTicket(
      ticketId: (json['ticket_id'] ?? json['id'] ?? json['grievance_id'] ?? '')
          .toString(),
      status: (json['status'] ?? 'RECEIVED').toString(),
      category: (json['category'] ?? 'General').toString(),
      subcategory: (json['subcategory'] ?? '').toString(),
      department: (json['department'] ?? json['responsible_department'] ?? '')
          .toString(),
      departmentId: json['department_id']?.toString(),
      draftId: json['draft_id']?.toString(),
      incidentId: json['incident_id']?.toString(),
      urgency: (json['urgency'] ?? 'MEDIUM').toString(),
      priorityBand: (json['priority_band'] ??
              json['priority'] ??
              json['urgency'] ??
              'MEDIUM')
          .toString(),
      priorityScore: (json['priority_score'] is num)
          ? (json['priority_score'] as num).toDouble()
          : null,
      description: (json['description'] ?? json['complaint_text'] ?? '').toString(),
      descriptionScrubbed: (json['description_scrubbed'] ??
              json['description'] ??
              json['complaint_text'] ??
              '')
          .toString(),
      summaryEn: (json['summary_en'] ?? json['title'] ?? '').toString(),
      language: (json['language'] ?? 'en').toString(),
      location: (json['location'] ?? json['location_label'] ?? '').toString(),
      broadLocationTaluka: (json['broad_location_taluka'] ?? '').toString(),
      broadLocationLocality: (json['broad_location_locality'] ?? '').toString(),
      sensitive: json['sensitive'] == true,
      identityHiding: json['identity_hiding'] == true,
      restricted: json['restricted'] == true,
      slaDays: (json['sla_days'] is num) ? (json['sla_days'] as num).toInt() : 5,
      slaDeadline: _parseDate(json['sla_deadline']),
      wasDisputed: json['was_disputed'] == true,
      reopenCount: (json['reopen_count'] is num)
          ? (json['reopen_count'] as num).toInt()
          : 0,
      resolutionText: json['resolution_text']?.toString(),
      beforePhotoUrl: rawBefore?.toString(),
      afterPhotoUrl: rawAfter?.toString(),
      aiVerification: rawAiVerification is Map<String, dynamic>
          ? rawAiVerification
          : null,
      attachments: parsedAttachments,
      createdAt: _parseDate(json['created_at']),
      updatedAt: _parseDate(json['updated_at']),
      resolvedAt: _parseDate(json['resolved_at']),
      closedAt: _parseDate(json['closed_at']),
    );
  }

  static DateTime? _parseDate(dynamic value) {
    if (value is String && value.trim().isNotEmpty) {
      final raw = value.trim();
      final hasZone = RegExp(r'(Z|[+-]\d\d:\d\d)$', caseSensitive: false).hasMatch(raw);
      final normalized = (raw.contains('T') && !hasZone) ? '${raw}Z' : raw;
      return DateTime.tryParse(normalized);
    }
    return null;
  }
}

/// Audit & status timeline item returned from `/api/grievances/{id}/timeline`.
@immutable
class TimelineEvent {
  const TimelineEvent({
    required this.eventId,
    required this.eventType,
    required this.actor,
    required this.reasoning,
    this.statusFrom,
    this.statusTo,
    this.actorId,
    this.actorRole,
    this.model,
    this.confidence,
    this.ruleApplied,
    this.timestamp,
  });

  final String eventId;
  final String eventType;
  final String actor;
  final String reasoning;
  final String? statusFrom;
  final String? statusTo;
  final String? actorId;
  final String? actorRole;
  final String? model;
  final double? confidence;
  final String? ruleApplied;
  final DateTime? timestamp;

  bool get isAiSystem => actor.trim().toUpperCase() == 'AI_SYSTEM';

  factory TimelineEvent.fromJson(Map<String, dynamic> json) {
    final details = json['details_json'] ?? json['details'];
    String? rule = json['rule_applied']?.toString();
    if (rule == null && details is Map<String, dynamic>) {
      rule = details['rule_applied']?.toString();
    }

    return TimelineEvent(
      eventId: (json['event_id'] ?? json['audit_id'] ?? json['id'] ?? '')
          .toString(),
      eventType: (json['event_type'] ?? json['action'] ?? 'EVENT').toString(),
      actor: (json['actor'] ?? 'SYSTEM').toString(),
      reasoning: (json['reasoning'] ?? json['note'] ?? json['message'] ?? '')
          .toString(),
      statusFrom: json['status_from']?.toString(),
      statusTo: json['status_to']?.toString(),
      actorId: json['actor_id']?.toString(),
      actorRole: json['actor_role']?.toString(),
      model: json['model']?.toString(),
      confidence: (json['confidence'] is num)
          ? (json['confidence'] as num).toDouble()
          : null,
      ruleApplied: rule,
      timestamp: GrievanceTicket._parseDate(
        json['timestamp'] ?? json['created_at'],
      ),
    );
  }
}

@immutable
class CategoryStat {
  const CategoryStat({
    required this.category,
    required this.count,
  });

  final String category;
  final int count;
}

@immutable
class CitizenNotification {
  const CitizenNotification({
    required this.id,
    required this.title,
    required this.body,
    this.ticketId,
    this.unread = true,
    this.restricted = false,
    this.createdAt,
  });

  final String id;
  final String title;
  final String body;
  final String? ticketId;
  final bool unread;
  final bool restricted;
  final DateTime? createdAt;

  CitizenNotification copyWith({bool? unread}) {
    return CitizenNotification(
      id: id,
      title: title,
      body: body,
      ticketId: ticketId,
      unread: unread ?? this.unread,
      restricted: restricted,
      createdAt: createdAt,
    );
  }

  factory CitizenNotification.fromJson(Map<String, dynamic> json) {
    return CitizenNotification(
      id: (json['notification_id'] ?? json['id'] ?? '').toString(),
      title: (json['subject'] ?? json['title'] ?? 'Ticket update').toString(),
      body: (json['body'] ?? json['message'] ?? '').toString(),
      ticketId: json['ticket_id']?.toString(),
      unread: json['read_at'] == null && json['unread'] != false,
      restricted: json['restricted_redacted'] == true || json['restricted'] == true,
      createdAt: GrievanceTicket._parseDate(json['created_at']),
    );
  }
}

/// Aggregated summary returned from `GET /api/citizen/dashboard`.
@immutable
class DashboardSummary {
  const DashboardSummary({
    required this.total,
    required this.pending,
    required this.inProgress,
    required this.resolved,
    required this.severe,
    this.trendLabel,
    this.sparkline = const <int>[],
    this.byCategory = const <CategoryStat>[],
    this.recentTickets = const <GrievanceTicket>[],
    this.notifications = const <CitizenNotification>[],
  });

  final int total;
  final int pending;
  final int inProgress;
  final int resolved;
  final int severe;
  final String? trendLabel;
  final List<int> sparkline;
  final List<CategoryStat> byCategory;
  final List<GrievanceTicket> recentTickets;
  final List<CitizenNotification> notifications;

  factory DashboardSummary.fromJson(
    Map<String, dynamic> json, {
    List<GrievanceTicket> fallbackTickets = const <GrievanceTicket>[],
  }) {
    final counts = json['counts'] is Map<String, dynamic>
        ? json['counts'] as Map<String, dynamic>
        : json;

    int readInt(List<String> keys, int fallback) {
      for (final k in keys) {
        final v = counts[k] ?? json[k];
        if (v is num) return v.toInt();
      }
      return fallback;
    }

    final recentList = <GrievanceTicket>[];
    final rawRecent = json['recent_complaints'] ??
        json['recent_tickets'] ??
        json['recent'] ??
        json['tickets'];
    if (rawRecent is List) {
      for (final item in rawRecent) {
        if (item is Map<String, dynamic>) {
          recentList.add(GrievanceTicket.fromJson(item));
        }
      }
    }
    final tickets = recentList.isNotEmpty ? recentList : fallbackTickets;

    final categoryList = <CategoryStat>[];
    final rawCategories = json['by_category'] ?? json['categories'];
    if (rawCategories is List) {
      for (final item in rawCategories) {
        if (item is Map<String, dynamic>) {
          categoryList.add(
            CategoryStat(
              category: (item['category'] ?? item['name'] ?? 'Other').toString(),
              count: (item['count'] is num) ? (item['count'] as num).toInt() : 0,
            ),
          );
        }
      }
    } else if (rawCategories is Map<String, dynamic>) {
      for (final entry in rawCategories.entries) {
        if (entry.value is num) {
          categoryList.add(
            CategoryStat(
              category: entry.key,
              count: (entry.value as num).toInt(),
            ),
          );
        }
      }
    } else if (tickets.isNotEmpty) {
      final grouped = <String, int>{};
      for (final t in tickets) {
        grouped[t.category] = (grouped[t.category] ?? 0) + 1;
      }
      for (final entry in grouped.entries) {
        categoryList.add(CategoryStat(category: entry.key, count: entry.value));
      }
    }

    final sparklineList = <int>[];
    final rawSpark = json['sparkline'] ?? json['daily_counts'];
    if (rawSpark is List) {
      for (final item in rawSpark) {
        if (item is num) sparklineList.add(item.toInt());
      }
    }

    final notifList = <CitizenNotification>[];
    final rawNotifs = json['notifications'] ?? json['updates'];
    if (rawNotifs is List) {
      for (final item in rawNotifs) {
        if (item is Map<String, dynamic>) {
          notifList.add(CitizenNotification.fromJson(item));
        }
      }
    }

    // Derive counts cleanly from tickets if summary fields weren't provided.
    final derivedTotal = tickets.length;
    final derivedPending = tickets.where((t) {
      final s = t.normalizedStatus;
      return s == 'received' || s == 'pending' || s == 'in_review';
    }).length;
    final derivedInProgress = tickets.where((t) {
      final s = t.normalizedStatus;
      return s == 'assigned' ||
          s == 'in_progress' ||
          s == 'with_officer' ||
          s == 'reopened' ||
          s == 'reopened_disputed';
    }).length;
    final derivedResolved =
        tickets.where((t) => t.isResolvedStage || t.isClosed).length;
    final derivedSevere = tickets.where((t) => t.isSevere).length;

    return DashboardSummary(
      total: readInt(
        <String>['total', 'total_complaints', 'total_tickets'],
        derivedTotal,
      ),
      pending: readInt(<String>['pending', 'pending_count'], derivedPending),
      inProgress:
          readInt(<String>['in_progress', 'in_progress_count'], derivedInProgress),
      resolved: readInt(<String>['resolved', 'resolved_count'], derivedResolved),
      severe: readInt(<String>['severe', 'severe_count', 'critical'], derivedSevere),
      trendLabel: (json['trend_label'] ?? json['delta_label'])?.toString(),
      sparkline: sparklineList,
      byCategory: categoryList,
      recentTickets: tickets,
      notifications: notifList,
    );
  }
}
