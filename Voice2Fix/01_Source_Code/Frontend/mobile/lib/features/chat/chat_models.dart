import 'package:flutter/foundation.dart';

import '../dashboard/dashboard_models.dart';

enum DraftUrgency { low, medium, high, critical }

extension DraftUrgencyX on DraftUrgency {
  String get apiValue {
    switch (this) {
      case DraftUrgency.low:
        return 'LOW';
      case DraftUrgency.medium:
        return 'MEDIUM';
      case DraftUrgency.high:
        return 'HIGH';
      case DraftUrgency.critical:
        return 'CRITICAL';
    }
  }

  static DraftUrgency fromRaw(String? raw) {
    final normalized = (raw ?? '').trim().toUpperCase();
    switch (normalized) {
      case 'LOW':
        return DraftUrgency.low;
      case 'HIGH':
        return DraftUrgency.high;
      case 'CRITICAL':
      case 'SEVERE':
      case 'EMERGENCY':
        return DraftUrgency.critical;
      default:
        return DraftUrgency.medium;
    }
  }
}

/// Civic category entry from `GET /api/categories`.
@immutable
class CategoryOption {
  const CategoryOption({
    required this.categoryId,
    required this.category,
    required this.subcategory,
    this.responsibleDepartment = '',
    this.slaDays = 5,
    this.sensitive = false,
  });

  final String categoryId;
  final String category;
  final String subcategory;
  final String responsibleDepartment;
  final int slaDays;
  final bool sensitive;

  String get displayLabel =>
      subcategory.isNotEmpty ? '$category · $subcategory' : category;

  factory CategoryOption.fromJson(Map<String, dynamic> json) {
    return CategoryOption(
      categoryId: (json['category_id'] ?? json['id'] ?? '').toString(),
      category: (json['category'] ?? '').toString(),
      subcategory: (json['subcategory'] ?? '').toString(),
      responsibleDepartment:
          (json['responsible_department'] ?? json['department'] ?? '')
              .toString(),
      slaDays:
          (json['sla_days'] is num) ? (json['sla_days'] as num).toInt() : 5,
      sensitive: json['sensitive'] == true,
    );
  }
}

/// Evidence photo attached to a draft (compressed, EXIF stripped, optional AI note).
@immutable
class DraftAttachment {
  const DraftAttachment({
    required this.attId,
    required this.filename,
    this.fileUri = '',
    this.thumbnailUri = '',
    this.localBytes,
    this.assetPath,
    this.sizeBytes = 0,
    this.exifStripped = true,
    this.aiObservation,
    this.aiRelevant = true,
    this.aiConfidence,
    this.containsFaces = false,
    this.rotationDeg = 0,
    this.cropped = false,
    this.enhanced = false,
    this.compressed = true,
  });

  final String attId;
  final String filename;
  final String fileUri;
  final String thumbnailUri;
  final Uint8List? localBytes;
  final String? assetPath;
  final int sizeBytes;
  final bool exifStripped;
  final String? aiObservation;
  final bool aiRelevant;
  final double? aiConfidence;
  final bool containsFaces;
  final int rotationDeg;
  final bool cropped;
  final bool enhanced;
  final bool compressed;

  String get formattedSize {
    if (sizeBytes <= 0) return 'Compressed';
    if (sizeBytes < 1024) return '$sizeBytes B';
    if (sizeBytes < 1024 * 1024) {
      return '${(sizeBytes / 1024).round()} KB';
    }
    return '${(sizeBytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }

  DraftAttachment copyWith({
    String? attId,
    String? filename,
    String? fileUri,
    String? thumbnailUri,
    Uint8List? localBytes,
    String? assetPath,
    int? sizeBytes,
    bool? exifStripped,
    String? aiObservation,
    bool? aiRelevant,
    double? aiConfidence,
    bool? containsFaces,
    int? rotationDeg,
    bool? cropped,
    bool? enhanced,
    bool? compressed,
  }) {
    return DraftAttachment(
      attId: attId ?? this.attId,
      filename: filename ?? this.filename,
      fileUri: fileUri ?? this.fileUri,
      thumbnailUri: thumbnailUri ?? this.thumbnailUri,
      localBytes: localBytes ?? this.localBytes,
      assetPath: assetPath ?? this.assetPath,
      sizeBytes: sizeBytes ?? this.sizeBytes,
      exifStripped: exifStripped ?? this.exifStripped,
      aiObservation: aiObservation ?? this.aiObservation,
      aiRelevant: aiRelevant ?? this.aiRelevant,
      aiConfidence: aiConfidence ?? this.aiConfidence,
      containsFaces: containsFaces ?? this.containsFaces,
      rotationDeg: rotationDeg ?? this.rotationDeg,
      cropped: cropped ?? this.cropped,
      enhanced: enhanced ?? this.enhanced,
      compressed: compressed ?? this.compressed,
    );
  }

  factory DraftAttachment.fromJson(Map<String, dynamic> json) {
    final rawVision = json['ai_note'] ?? json['vision_note_json'];
    String? obs;
    bool rel = true;
    double? conf;
    if (rawVision is Map<String, dynamic>) {
      obs = (rawVision['observation'] ?? rawVision['summary'])?.toString();
      if (rawVision['relevant_to_draft'] is bool) {
        rel = rawVision['relevant_to_draft'] as bool;
      }
      if (rawVision['confidence'] is num) {
        conf = (rawVision['confidence'] as num).toDouble();
      }
    }
    return DraftAttachment(
      attId: (json['att_id'] ?? json['id'] ?? '').toString(),
      filename:
          (json['original_filename'] ?? json['filename'] ?? 'evidence.jpg')
              .toString(),
      fileUri:
          (json['file_uri'] ?? json['file'] ?? json['url'] ?? '').toString(),
      thumbnailUri:
          (json['thumbnail_uri'] ?? json['thumb_uri'] ?? json['file_uri'] ?? '')
              .toString(),
      sizeBytes:
          (json['size_bytes'] is num) ? (json['size_bytes'] as num).toInt() : 0,
      exifStripped: json['exif_stripped'] != false,
      aiObservation: obs,
      aiRelevant: rel,
      aiConfidence: conf,
      containsFaces: json['contains_faces'] == true,
    );
  }
}

/// Version history entry tracking every v1 -> v2 -> v3 edit.
@immutable
class DraftVersionEntry {
  const DraftVersionEntry({
    required this.version,
    required this.changeSource,
    required this.summary,
    this.changedFields = const <String>[],
    this.timestamp,
  });

  final int version;
  final String changeSource;
  final String summary;
  final List<String> changedFields;
  final DateTime? timestamp;

  factory DraftVersionEntry.fromJson(Map<String, dynamic> json) {
    final rawFields = json['changed_fields'] ?? json['changed_fields_json'];
    final fields = rawFields is List
        ? rawFields.map((e) => e.toString()).toList(growable: false)
        : const <String>[];
    final rawTs = json['created_at'] ?? json['timestamp'];
    return DraftVersionEntry(
      version: (json['version'] is num) ? (json['version'] as num).toInt() : 1,
      changeSource: (json['change_source'] ?? json['by'] ?? '').toString(),
      summary: (json['change'] ?? json['summary'] ?? '').toString(),
      changedFields: fields,
      timestamp: rawTs is String ? DateTime.tryParse(rawTs) : null,
    );
  }
}

/// Structured AI grievance draft (`DRF-...`) awaiting explicit citizen confirmation.
@immutable
class GrievanceDraft {
  const GrievanceDraft({
    required this.draftId,
    required this.sessionId,
    required this.version,
    required this.status,
    required this.language,
    required this.category,
    required this.description,
    required this.location,
    required this.urgency,
    this.categoryId,
    this.department = '',
    this.subcategory = '',
    this.descriptionEn = '',
    this.latitude,
    this.longitude,
    this.broadLocationTaluka = '',
    this.broadLocationLocality = '',
    this.ward = '',
    this.missingDetails = const <String>[],
    this.photoDeclined = false,
    this.isPossiblySensitive = false,
    this.confidence = 0.0,
    this.attachments = const <DraftAttachment>[],
    this.changedFields = const <String>[],
    this.previousValues = const <String, String>{},
    this.versions = const <DraftVersionEntry>[],
    this.durationText = '',
    this.issueDurationOriginal = '',
    this.issueDurationIsApprox = false,
    this.affectedHouseholds = '',
    this.affectedPeopleDisplay = '',
    this.affectedHouseholdsCount,
    this.affectedHouseholdsUnit = '',
    this.affectedScope = '',
    this.verbatimTranscript = '',
    this.correctedTranscript = '',
    this.confirmedLanguage = '',
    this.district = '',
    this.landmark = '',
    this.street = '',
    this.conversationState = 'COLLECTING_DETAILS',
    this.canSubmit = true,
    this.readyForReview = false,
    this.instructionCount = 0,
    this.memorySummary = '',
    this.priority,
    this.priorityScore,
    this.severity,
    this.safetyRisk,
    this.priorityReasons = const <String>[],
    this.unknownFactors = const <String>[],
    this.policyVersion,
    this.aiSummary = '',
  });

  final String draftId;
  final String sessionId;
  final int version;
  final String status;
  final String language;
  final String? categoryId;
  final String category;
  final String subcategory;
  final String department;
  final String description;
  final String descriptionEn;
  final String location;
  final double? latitude;
  final double? longitude;
  final String broadLocationTaluka;
  final String broadLocationLocality;
  final String ward;
  final DraftUrgency urgency;
  final List<String> missingDetails;
  final bool photoDeclined;
  final bool isPossiblySensitive;
  final double confidence;
  final List<DraftAttachment> attachments;
  final List<String> changedFields;
  final Map<String, String> previousValues;
  final List<DraftVersionEntry> versions;
  final String durationText;
  final String issueDurationOriginal;
  final bool issueDurationIsApprox;
  final String affectedHouseholds;
  final String affectedPeopleDisplay;
  final int? affectedHouseholdsCount;
  final String affectedHouseholdsUnit;
  final String affectedScope;
  final String verbatimTranscript;
  final String correctedTranscript;
  final String confirmedLanguage;
  final String district;
  final String landmark;
  final String street;
  final String conversationState;
  final bool canSubmit;
  final bool readyForReview;
  final int instructionCount;
  final String memorySummary;
  final DraftUrgency? priority;
  final double? priorityScore;
  final String? severity;
  final String? safetyRisk;
  final List<String> priorityReasons;
  final List<String> unknownFactors;
  final String? policyVersion;
  final String aiSummary;

  DraftUrgency? get displayPriorityOrNull => priority;
  DraftUrgency get displayPriority => priority ?? urgency;

  bool get isCancelled => status.trim().toUpperCase() == 'CANCELLED';
  bool get isConfirmed => status.trim().toUpperCase() == 'CONFIRMED';

  String get categoryDisplay =>
      subcategory.isNotEmpty ? '$category · $subcategory' : category;

  GrievanceDraft copyWith({
    String? draftId,
    String? sessionId,
    int? version,
    String? status,
    String? language,
    String? categoryId,
    String? category,
    String? subcategory,
    String? department,
    String? description,
    String? descriptionEn,
    String? location,
    String? broadLocationTaluka,
    String? broadLocationLocality,
    String? ward,
    DraftUrgency? urgency,
    List<String>? missingDetails,
    bool? photoDeclined,
    bool? isPossiblySensitive,
    double? confidence,
    List<DraftAttachment>? attachments,
    List<String>? changedFields,
    Map<String, String>? previousValues,
    List<DraftVersionEntry>? versions,
    String? durationText,
    String? issueDurationOriginal,
    bool? issueDurationIsApprox,
    String? affectedHouseholds,
    String? affectedPeopleDisplay,
    int? affectedHouseholdsCount,
    String? affectedHouseholdsUnit,
    String? affectedScope,
    String? verbatimTranscript,
    String? correctedTranscript,
    String? confirmedLanguage,
    String? district,
    String? landmark,
    String? street,
    String? conversationState,
    bool? canSubmit,
    bool? readyForReview,
    int? instructionCount,
    String? memorySummary,
    DraftUrgency? priority,
    double? priorityScore,
    String? severity,
    String? safetyRisk,
    List<String>? priorityReasons,
    List<String>? unknownFactors,
    String? policyVersion,
    String? aiSummary,
  }) {
    return GrievanceDraft(
      draftId: draftId ?? this.draftId,
      sessionId: sessionId ?? this.sessionId,
      version: version ?? this.version,
      status: status ?? this.status,
      language: language ?? this.language,
      categoryId: categoryId ?? this.categoryId,
      category: category ?? this.category,
      subcategory: subcategory ?? this.subcategory,
      department: department ?? (categoryId == null || categoryId == this.categoryId ? this.department : ''),
      description: description ?? this.description,
      descriptionEn: descriptionEn ?? this.descriptionEn,
      location: location ?? this.location,
      latitude: latitude,
      longitude: longitude,
      broadLocationTaluka: broadLocationTaluka ?? this.broadLocationTaluka,
      broadLocationLocality:
          broadLocationLocality ?? this.broadLocationLocality,
      ward: ward ?? this.ward,
      urgency: urgency ?? this.urgency,
      missingDetails: missingDetails ?? this.missingDetails,
      photoDeclined: photoDeclined ?? this.photoDeclined,
      isPossiblySensitive: isPossiblySensitive ?? this.isPossiblySensitive,
      confidence: confidence ?? this.confidence,
      attachments: attachments ?? this.attachments,
      changedFields: changedFields ?? this.changedFields,
      previousValues: previousValues ?? this.previousValues,
      versions: versions ?? this.versions,
      durationText: durationText ?? this.durationText,
      issueDurationOriginal:
          issueDurationOriginal ?? this.issueDurationOriginal,
      issueDurationIsApprox:
          issueDurationIsApprox ?? this.issueDurationIsApprox,
      affectedHouseholds: affectedHouseholds ?? this.affectedHouseholds,
      affectedPeopleDisplay:
          affectedPeopleDisplay ?? this.affectedPeopleDisplay,
      affectedHouseholdsCount:
          affectedHouseholdsCount ?? this.affectedHouseholdsCount,
      affectedHouseholdsUnit:
          affectedHouseholdsUnit ?? this.affectedHouseholdsUnit,
      affectedScope: affectedScope ?? this.affectedScope,
      verbatimTranscript: verbatimTranscript ?? this.verbatimTranscript,
      correctedTranscript: correctedTranscript ?? this.correctedTranscript,
      confirmedLanguage: confirmedLanguage ?? this.confirmedLanguage,
      district: district ?? this.district,
      landmark: landmark ?? this.landmark,
      street: street ?? this.street,
      conversationState: conversationState ?? this.conversationState,
      canSubmit: canSubmit ?? this.canSubmit,
      readyForReview: readyForReview ?? this.readyForReview,
      instructionCount: instructionCount ?? this.instructionCount,
      memorySummary: memorySummary ?? this.memorySummary,
      priority: priority ?? this.priority,
      priorityScore: priorityScore ?? this.priorityScore,
      severity: severity ?? this.severity,
      safetyRisk: safetyRisk ?? this.safetyRisk,
      priorityReasons: priorityReasons ?? this.priorityReasons,
      unknownFactors: unknownFactors ?? this.unknownFactors,
      policyVersion: policyVersion ?? this.policyVersion,
      aiSummary: aiSummary ?? this.aiSummary,
    );
  }

  factory GrievanceDraft.fromJson(
    Map<String, dynamic> json, {
    GrievanceDraft? previous,
    Map<String, dynamic>? analysis,
    List<CategoryOption> catalog = const [],
  }) {
    final payload = (json['payload'] is Map<String, dynamic>)
        ? json['payload'] as Map<String, dynamic>
        : (json['payload_json'] is Map<String, dynamic>)
            ? json['payload_json'] as Map<String, dynamic>
            : (json['structured_payload'] is Map<String, dynamic>)
                ? json['structured_payload'] as Map<String, dynamic>
                : json;

    String pickStr(List<String> keys, [String fallback = '']) {
      for (final k in keys) {
        final v = json[k] ?? payload[k];
        if (v != null && v.toString().trim().isNotEmpty) {
          return v.toString().trim();
        }
      }
      return fallback;
    }

    bool hasAnyKey(List<String> keys) =>
        keys.any((k) => json.containsKey(k) || payload.containsKey(k));

    String pickClearableStr(List<String> keys, String fallback) {
      for (final k in keys) {
        if (json.containsKey(k)) {
          return json[k]?.toString().trim() ?? '';
        }
        if (payload.containsKey(k)) {
          return payload[k]?.toString().trim() ?? '';
        }
      }
      return fallback;
    }

    double? parseFiniteDouble(dynamic raw) {
      if (raw is num) {
        final v = raw.toDouble();
        return v.isFinite ? v : null;
      }
      final s = raw?.toString().trim() ?? '';
      if (s.isEmpty) return null;
      final v = double.tryParse(s);
      return (v != null && v.isFinite) ? v : null;
    }

    final incomingDraftId = pickStr(<String>['draft_id', 'id'], '');
    // Only inherit fallback fields/history/attachments from the same draft ID.
    final effPrev = (previous != null &&
            (incomingDraftId.isEmpty ||
                previous.draftId.isEmpty ||
                previous.draftId == incomingDraftId))
        ? previous
        : null;

    String extractLocation() {
      final rawLoc = json['location'] ??
          payload['location'] ??
          payload['extracted_location'];
      if (rawLoc is String) return rawLoc.trim();
      if (rawLoc is Map<String, dynamic>) {
        final parts = <String>[
          if (rawLoc['locality'] != null) rawLoc['locality'].toString(),
          if (rawLoc['landmark'] != null) rawLoc['landmark'].toString(),
          if (rawLoc['raw_text'] != null) rawLoc['raw_text'].toString(),
        ].where((s) => s.trim().isNotEmpty).toList();
        if (parts.isNotEmpty) return parts.join(', ');
      }
      return effPrev?.location ?? '';
    }

    final rawMissing = json['missing_details'] ??
        payload['missing_details'] ??
        json['missing_details_json'];
    final missing = rawMissing is List
        ? rawMissing
            .map((e) => e.toString())
            .where((s) => s.isNotEmpty)
            .toList()
        : const <String>[];

    final rawChanged = json['changed_fields'] ?? payload['changed_fields'];
    final changed = rawChanged is List
        ? rawChanged
            .map((e) => e.toString())
            .where((s) => s.isNotEmpty)
            .toList()
        : const <String>[];

    final hasAttachmentsField =
        json.containsKey('attachments') && json['attachments'] is List;
    final rawAtts = json['attachments'];
    final atts = <DraftAttachment>[];
    if (rawAtts is List) {
      for (final a in rawAtts) {
        if (a is Map<String, dynamic>) {
          atts.add(DraftAttachment.fromJson(a));
        }
      }
    }

    final rawHistory = json['history'] ?? json['versions'];
    final versions = <DraftVersionEntry>[];
    if (rawHistory is List) {
      for (final h in rawHistory) {
        if (h is Map<String, dynamic>) {
          versions.add(DraftVersionEntry.fromJson(h));
        }
      }
    }

    final newVersion = (json['version'] is num)
        ? (json['version'] as num).toInt()
        : (effPrev?.version ?? 1);
    final newLocation = extractLocation();
    final newCategoryId = (json['category_id'] ?? payload['category_id'])?.toString();
    final validLeaf = newCategoryId != null &&
        newCategoryId.isNotEmpty &&
        newCategoryId != 'UNMAPPED';
    final sameLeaf = validLeaf &&
        effPrev != null &&
        effPrev.categoryId == newCategoryId;
    // Older servers put the resolved department only on the enclosing turn.
    final turnDepartment = validLeaf && analysis != null && analysis['category_id'] == newCategoryId
        ? (analysis['department']?.toString().trim() ?? '')
        : '';
    final matchingDepartment = validLeaf
        ? catalog.where((entry) => entry.categoryId == newCategoryId)
            .firstOrNull?.responsibleDepartment
        : null;
    final department = json.containsKey('department')
        ? json['department']?.toString().trim() ?? ''
        : turnDepartment.isNotEmpty
            ? turnDepartment
            : pickStr(['responsible_department', 'department'],
                matchingDepartment ?? (sameLeaf ? effPrev.department : ''));
    final newCategory = pickStr(
      <String>['category', 'suggested_category'],
      sameLeaf ? effPrev.category : '',
    );
    final newUrgency = DraftUrgencyX.fromRaw(
      pickStr(<String>['urgency'], effPrev?.urgency.apiValue ?? 'MEDIUM'),
    );
    final rawPriority = pickStr(
      <String>['priority', 'priority_band'],
      '',
    );
    final snap = json['analysis_snapshot'] is Map<String, dynamic>
        ? json['analysis_snapshot'] as Map<String, dynamic>
        : (payload['analysis_snapshot'] is Map<String, dynamic>
            ? payload['analysis_snapshot'] as Map<String, dynamic>
            : const <String, dynamic>{});
    final resolvedPriorityStr = rawPriority.isNotEmpty
        ? rawPriority
        : (snap['priority']?.toString().trim() ?? '');
    final resolvedUpper = resolvedPriorityStr.toUpperCase();
    final newPriority = (resolvedUpper == 'LOW' ||
            resolvedUpper == 'MEDIUM' ||
            resolvedUpper == 'HIGH' ||
            resolvedUpper == 'CRITICAL')
        ? DraftUrgencyX.fromRaw(resolvedPriorityStr)
        : null;
    final rawPriScore = json['priority_score'] ?? snap['priority_score'];
    final newPriorityScore = parseFiniteDouble(rawPriScore) ??
        effPrev?.priorityScore;
    final rawReasons = json['priority_reasons'] ?? snap['priority_reasons'];
    final newReasons = rawReasons is List
        ? rawReasons.map((e) => e.toString()).where((e) => e.isNotEmpty).toList()
        : (effPrev?.priorityReasons ?? const <String>[]);
    final rawUnknowns = json['unknown_factors'] ?? snap['unknown_factors'];
    final newUnknowns = rawUnknowns is List
        ? rawUnknowns.map((e) => e.toString()).where((e) => e.isNotEmpty).toList()
        : (effPrev?.unknownFactors ?? const <String>[]);
    final newDesc = pickStr(
      <String>['description', 'verbatim_text', 'original_text'],
      effPrev?.description ?? '',
    );

    final prevDiffs = <String, String>{...?(effPrev?.previousValues)};
    final computedChanged = <String>[...changed];
    if (effPrev != null) {
      if (newLocation != effPrev.location && newLocation.isNotEmpty) {
        prevDiffs['location'] = effPrev.location;
        if (!computedChanged.contains('location')) {
          computedChanged.add('location');
        }
      }
      if (newUrgency != effPrev.urgency) {
        prevDiffs['urgency'] = effPrev.urgency.apiValue;
        if (!computedChanged.contains('urgency')) {
          computedChanged.add('urgency');
        }
      }
      if (newCategory != effPrev.category) {
        prevDiffs['category'] = effPrev.category;
        if (!computedChanged.contains('category')) {
          computedChanged.add('category');
        }
      }
      if (newDesc != effPrev.description && newDesc.isNotEmpty) {
        prevDiffs['description'] = effPrev.description;
        if (!computedChanged.contains('description')) {
          computedChanged.add('description');
        }
      }
    }

    final finalVersions = versions.isNotEmpty
        ? versions
        : (effPrev?.versions ?? const <DraftVersionEntry>[]);
    final resolvedLanguage = pickStr(
      <String>['language', 'detected_language'],
      effPrev?.language ?? 'en',
    );
    final resolvedConfirmedLanguage = pickStr(
      <String>['confirmed_speech_language', 'draft_language', 'language'],
      effPrev?.confirmedLanguage.isNotEmpty == true
          ? effPrev!.confirmedLanguage
          : resolvedLanguage,
    );
    final rawConfidence = json['confidence'] ?? payload['confidence'];
    final resolvedConfidence =
        parseFiniteDouble(rawConfidence) ?? (effPrev?.confidence ?? 0.0);

    return GrievanceDraft(
      draftId: incomingDraftId.isNotEmpty
          ? incomingDraftId
          : (effPrev?.draftId ?? ''),
      sessionId: pickStr(<String>['session_id'], effPrev?.sessionId ?? ''),
      version: newVersion,
      status: pickStr(<String>['status'], effPrev?.status ?? 'DRAFT'),
      language: resolvedLanguage,
      categoryId: newCategoryId,
      department: department,
      category: newCategory,
      subcategory: pickStr(<String>['subcategory', 'suggested_subcategory'],
          sameLeaf ? effPrev.subcategory : ''),
      description: newDesc,
      descriptionEn: pickStr(
          <String>['description_en', 'normalized_english_translation'],
          newDesc),
      location: newLocation,
      latitude: parseFiniteDouble(json['latitude'] ?? payload['latitude']),
      longitude: parseFiniteDouble(json['longitude'] ?? payload['longitude']),
      broadLocationTaluka: pickClearableStr(
        <String>['broad_location_taluka', 'taluka'],
        effPrev?.broadLocationTaluka ?? '',
      ),
      broadLocationLocality: pickClearableStr(
        <String>['broad_location_locality', 'locality'],
        effPrev?.broadLocationLocality ?? '',
      ),
      ward: pickClearableStr(
        <String>['ward', 'ward_estimated'],
        effPrev?.ward ?? '',
      ),
      urgency: newUrgency,
      missingDetails: missing,
      photoDeclined: json['photo_declined'] == true ||
          payload['photo_declined'] == true ||
          (effPrev?.photoDeclined == true && atts.isEmpty),
      isPossiblySensitive: json['is_possibly_sensitive'] == true ||
          payload['is_possibly_sensitive'] == true,
      confidence: resolvedConfidence,
      attachments: hasAttachmentsField
          ? atts
          : (atts.isNotEmpty
              ? atts
              : (effPrev?.attachments ?? const <DraftAttachment>[])),
      changedFields: computedChanged,
      previousValues: prevDiffs,
      versions: finalVersions,
      durationText: () {
        final durObj = json['issue_duration'] ??
            payload['issue_duration'] ??
            snap['issue_duration'];
        if (durObj is Map<String, dynamic> &&
            (durObj['display'] ?? '').toString().trim().isNotEmpty) {
          return durObj['display'].toString().trim();
        }
        return pickClearableStr(
          <String>['duration_text'],
          effPrev?.durationText ?? '',
        );
      }(),
      issueDurationOriginal: () {
        final durObj = json['issue_duration'] ??
            payload['issue_duration'] ??
            snap['issue_duration'];
        if (durObj is Map<String, dynamic>) {
          return (durObj['original_text'] ?? '').toString().trim();
        }
        return effPrev?.issueDurationOriginal ?? '';
      }(),
      issueDurationIsApprox: () {
        final durObj = json['issue_duration'] ??
            payload['issue_duration'] ??
            snap['issue_duration'];
        if (durObj is Map<String, dynamic>) {
          return durObj['is_approximate'] == true;
        }
        return effPrev?.issueDurationIsApprox ?? false;
      }(),
      affectedPeopleDisplay: () {
        final pObj = json['affected_people'] ??
            payload['affected_people'] ??
            snap['affected_people'];
        if (pObj is Map<String, dynamic>) {
          final disp = (pObj['display'] ?? '').toString().trim();
          if (disp.isNotEmpty) return disp;
          final mn = pObj['minimum'];
          final mx = pObj['maximum'];
          final cnt = pObj['count'];
          final approx = pObj['is_approximate'] == true;
          if (pObj['qualifier'] == 'more_than' && mn is num && mn > 0) {
            return 'More than ${mn.toInt()} people';
          }
          if (mn is num && mx is num && mn > 0 && mx >= mn) {
            return '${approx ? 'Approximately ' : ''}${mn.toInt()}–${mx.toInt()} people';
          }
          if (cnt is num && cnt > 0) {
            final n = cnt.toInt();
            return '${approx ? 'Approximately ' : ''}$n ${n == 1 ? 'person' : 'people'}';
          }
        }
        if (hasAnyKey(const <String>['affected_people'])) {
          return '';
        }
        return effPrev?.affectedPeopleDisplay ?? '';
      }(),
      affectedHouseholdsCount: () {
        final rawHh = json['affected_households'] ??
            payload['affected_households'] ??
            snap['affected_households'];
        if (rawHh is num && rawHh.isFinite && rawHh > 0) return rawHh.toInt();
        final parsed = int.tryParse(rawHh?.toString().trim() ?? '');
        if (parsed != null && parsed > 0) return parsed;
        if (hasAnyKey(const <String>['affected_households'])) {
          return null;
        }
        return effPrev?.affectedHouseholdsCount;
      }(),
      affectedHouseholdsUnit: pickClearableStr(
        <String>['affected_households_unit'],
        snap['affected_households_unit']?.toString() ??
            effPrev?.affectedHouseholdsUnit ??
            '',
      ),
      affectedScope: pickClearableStr(
        <String>['affected_scope'],
        snap['affected_scope']?.toString() ?? effPrev?.affectedScope ?? '',
      ),
      affectedHouseholds: pickClearableStr(
        <String>['affected_scope', 'affected_households'],
        effPrev?.affectedHouseholds ?? '',
      ),
      verbatimTranscript: pickStr(
        <String>['verbatim_transcript'],
        effPrev?.verbatimTranscript ?? '',
      ),
      correctedTranscript: pickStr(
        <String>['corrected_transcript'],
        effPrev?.correctedTranscript ?? '',
      ),
      confirmedLanguage: resolvedConfirmedLanguage,
      district: pickStr(<String>['district'], effPrev?.district ?? ''),
      landmark: pickStr(<String>['landmark'], effPrev?.landmark ?? ''),
      street: pickStr(<String>['street'], effPrev?.street ?? ''),
      conversationState: pickStr(
        <String>['conversation_state'],
        effPrev?.conversationState ?? 'COLLECTING_DETAILS',
      ),
      canSubmit: json['can_submit'] is bool
          ? json['can_submit'] as bool
          : (newLocation.trim().isNotEmpty && newDesc.trim().isNotEmpty),
      readyForReview: json['ready_for_review'] == true,
      instructionCount: (json['instruction_count'] is num)
          ? (json['instruction_count'] as num).toInt()
          : (effPrev?.instructionCount ?? 0),
      memorySummary:
          pickStr(<String>['memory_summary'], effPrev?.memorySummary ?? ''),
      priority: newPriority,
      priorityScore: newPriorityScore,
      severity: pickStr(<String>['severity'], snap['severity']?.toString() ?? ''),
      safetyRisk: pickStr(<String>['safety_risk'], snap['safety_risk']?.toString() ?? ''),
      priorityReasons: newReasons,
      unknownFactors: newUnknowns,
      policyVersion: pickStr(<String>['policy_version'], snap['policy_version']?.toString() ?? ''),
      aiSummary: pickStr(<String>['ai_summary'], snap['ai_summary']?.toString() ?? ''),
    );
  }
}

/// Individual backend AI agent stage recorded during query or grievance processing.
@immutable
class AgentTraceStep {
  const AgentTraceStep({
    required this.id,
    required this.agent,
    this.tool = '',
    this.status = 'completed',
    this.detail = '',
    this.durationMs = 0,
  });

  final String id;
  final String agent;
  final String tool;
  final String status;
  final String detail;
  final int durationMs;

  factory AgentTraceStep.fromJson(Map<String, dynamic> json) {
    return AgentTraceStep(
      id: (json['id'] ?? '').toString(),
      agent: (json['agent'] ?? '').toString(),
      tool: (json['tool'] ?? '').toString(),
      status: (json['status'] ?? 'completed').toString(),
      detail: (json['detail'] ?? '').toString(),
      durationMs: (json['duration_ms'] is num)
          ? (json['duration_ms'] as num).toInt()
          : 0,
    );
  }
}

/// Live AI analysis summary returned for every spoken or typed message.
@immutable
class LiveVoiceAnalysis {
  const LiveVoiceAnalysis({
    required this.detectedLanguage,
    this.intent = 'grievance',
    this.transcript = '',
    this.category = '',
    this.subcategory = '',
    this.department = '',
    this.urgency = 'MEDIUM',
    this.location = '',
    this.confidence = 0.0,
    this.sttProvider = 'text_input',
    this.model = '',
    this.agentSteps = const <AgentTraceStep>[],
    this.securityEventId,
    this.promptInjectionDetected = false,
    this.securityNotice,
    this.blockedActions = const <String>[],
  });

  final String detectedLanguage;
  final String intent;
  final String transcript;
  final String category;
  final String subcategory;
  final String department;
  final String urgency;
  final String location;
  final double confidence;
  final String sttProvider;
  final String model;
  final List<AgentTraceStep> agentSteps;
  final String? securityEventId;
  final bool promptInjectionDetected;
  final String? securityNotice;
  final List<String> blockedActions;

  bool get isQuery => intent.trim().toLowerCase() == 'query';
  bool get isSecurityBlocked =>
      intent.trim().toLowerCase() == 'security_blocked';
  bool get hasSecurityWarning =>
      promptInjectionDetected ||
      (securityNotice != null && securityNotice!.trim().isNotEmpty) ||
      blockedActions.isNotEmpty;

  factory LiveVoiceAnalysis.fromJson(
    Map<String, dynamic> json, {
    List<AgentTraceStep>? agentSteps,
    String? fallbackSecurityEventId,
    bool fallbackPromptInjectionDetected = false,
    String? fallbackSecurityNotice,
    List<String> fallbackBlockedActions = const <String>[],
  }) {
    final parsedSteps = agentSteps ??
        (json['agent_steps'] is List
            ? (json['agent_steps'] as List<dynamic>)
                .whereType<Map<String, dynamic>>()
                .map(AgentTraceStep.fromJson)
                .toList(growable: false)
            : const <AgentTraceStep>[]);
    final rawBlocked = json['blocked_actions'];
    final parsedBlocked = rawBlocked is List
        ? rawBlocked
            .map((e) => e.toString().trim())
            .where((e) => e.isNotEmpty)
            .toList(growable: false)
        : const <String>[];
    final rawNotice = json['security_notice']?.toString().trim();
    final rawEventId = json['security_event_id']?.toString().trim();
    final fallbackNotice = fallbackSecurityNotice?.trim();
    final fallbackEventId = fallbackSecurityEventId?.trim();
    return LiveVoiceAnalysis(
      detectedLanguage: (json['detected_language'] ?? 'en').toString(),
      intent: (json['intent'] ?? 'grievance').toString(),
      transcript: (json['transcript'] ?? '').toString(),
      category: (json['category'] ?? '').toString(),
      subcategory: (json['subcategory'] ?? '').toString(),
      department: (json['department'] ?? '').toString(),
      urgency: (json['urgency'] ?? 'MEDIUM').toString(),
      location: (json['location'] ?? '').toString(),
      confidence: (json['confidence'] is num)
          ? (json['confidence'] as num).toDouble()
          : 0.0,
      sttProvider: (json['stt_provider'] ?? 'text_input').toString(),
      model: (json['model'] ?? '').toString(),
      agentSteps: parsedSteps,
      securityEventId: (rawEventId != null && rawEventId.isNotEmpty)
          ? rawEventId
          : (fallbackEventId != null && fallbackEventId.isNotEmpty
              ? fallbackEventId
              : null),
      promptInjectionDetected: json['prompt_injection_detected'] == true ||
          fallbackPromptInjectionDetected,
      securityNotice: (rawNotice != null && rawNotice.isNotEmpty)
          ? rawNotice
          : (fallbackNotice != null && fallbackNotice.isNotEmpty
              ? fallbackNotice
              : null),
      blockedActions: parsedBlocked.isNotEmpty
          ? parsedBlocked
          : fallbackBlockedActions,
    );
  }
}

enum ChatSender { bot, user, system }

enum ChatMessageKind { text, draft, ticket }

@immutable
class RecentChatSession {
  const RecentChatSession({
    required this.sessionId,
    required this.title,
    required this.updatedAt,
    this.messageCount = 0,
  });

  final String sessionId;
  final String title;
  final DateTime updatedAt;
  final int messageCount;

  factory RecentChatSession.fromJson(Map<String, dynamic> json) {
    return RecentChatSession(
      sessionId: (json['session_id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      updatedAt: DateTime.tryParse((json['updated_at'] ?? '').toString()) ??
          DateTime.fromMillisecondsSinceEpoch(0),
      messageCount: json['message_count'] is num
          ? (json['message_count'] as num).toInt()
          : 0,
    );
  }
}

/// Conversation item rendered in Voice Chat & Modify Draft chat timelines.
@immutable
class ChatMessage {
  const ChatMessage({
    required this.id,
    required this.sender,
    required this.kind,
    required this.timestamp,
    this.text = '',
    this.textEn,
    this.speakText,
    this.intent,
    this.analysis,
    this.agentSteps = const <AgentTraceStep>[],
    this.transcript,
    this.draftId,
    this.ticketId,
    this.department,
    this.liveTicket,
    this.isPending = false,
    this.isFailed = false,
    this.queuedOffline = false,
    this.isVoiceTurn = false,
    this.voiceReplyOnly = false,
    this.securityNotice,
    this.blockedActions = const <String>[],
  });

  final String id;
  final ChatSender sender;
  final ChatMessageKind kind;
  final DateTime timestamp;
  final String text;
  final String? textEn;
  final String? speakText;
  final String? intent;
  final LiveVoiceAnalysis? analysis;
  final List<AgentTraceStep> agentSteps;
  final String? transcript;
  final String? draftId;
  final String? ticketId;
  final String? department;
  final GrievanceTicket? liveTicket;
  final bool isPending;
  final bool isFailed;
  final bool queuedOffline;
  final bool isVoiceTurn;
  final bool voiceReplyOnly;
  final String? securityNotice;
  final List<String> blockedActions;

  factory ChatMessage.fromStoredJson(Map<String, dynamic> json) {
    final metadata = json['metadata'] is Map<String, dynamic>
        ? json['metadata'] as Map<String, dynamic>
        : const <String, dynamic>{};
    final sender = switch ((json['sender'] ?? '').toString()) {
      'user' => ChatSender.user,
      'system' => ChatSender.system,
      _ => ChatSender.bot,
    };
    final rawKind = (json['kind'] ?? 'text').toString();
    final kind = switch (rawKind) {
      'draft' => ChatMessageKind.draft,
      'ticket' => ChatMessageKind.ticket,
      _ => ChatMessageKind.text,
    };
    final wasVoiceSource = rawKind == 'voice' ||
        metadata['source_mode']?.toString().toUpperCase() == 'VOICE';
    final rawSteps = metadata['agent_steps'];
    final steps = rawSteps is List
        ? rawSteps
            .whereType<Map<String, dynamic>>()
            .map(AgentTraceStep.fromJson)
            .toList(growable: false)
        : const <AgentTraceStep>[];
    final rawAnalysis = metadata['analysis'];
    final rawLiveTicket = json['live_ticket'];
    final rawNotice = (metadata['security_notice'] ??
            (rawAnalysis is Map<String, dynamic>
                ? rawAnalysis['security_notice']
                : null))
        ?.toString()
        .trim();
    final rawBlocked = metadata['blocked_actions'] ??
        (rawAnalysis is Map<String, dynamic>
            ? rawAnalysis['blocked_actions']
            : null);
    final blockedActions = rawBlocked is List
        ? rawBlocked
            .map((e) => e.toString().trim())
            .where((e) => e.isNotEmpty)
            .toList(growable: false)
        : const <String>[];
    return ChatMessage(
      id: (json['id'] ?? '').toString(),
      sender: sender,
      kind: kind,
      timestamp: DateTime.tryParse((json['created_at'] ?? '').toString()) ??
          DateTime.fromMillisecondsSinceEpoch(0),
      text: (json['text'] ?? '').toString(),
      transcript: wasVoiceSource ? (json['text'] ?? '').toString() : null,
      speakText: metadata['speak_text']?.toString(),
      intent: metadata['intent']?.toString(),
      analysis: rawAnalysis is Map<String, dynamic>
          ? LiveVoiceAnalysis.fromJson(
              rawAnalysis,
              agentSteps: steps,
              fallbackSecurityNotice: rawNotice,
              fallbackBlockedActions: blockedActions,
            )
          : null,
      agentSteps: steps,
      draftId: metadata['draft_id']?.toString(),
      ticketId: metadata['ticket_id']?.toString(),
      department: metadata['department']?.toString(),
      liveTicket: rawLiveTicket is Map<String, dynamic>
          ? GrievanceTicket.fromJson(rawLiveTicket)
          : null,
      isVoiceTurn: sender == ChatSender.user && wasVoiceSource,
      voiceReplyOnly: sender == ChatSender.bot && wasVoiceSource,
      securityNotice:
          (rawNotice != null && rawNotice.isNotEmpty) ? rawNotice : null,
      blockedActions: blockedActions,
    );
  }

  ChatMessage copyWith({
    String? text,
    String? textEn,
    String? speakText,
    String? intent,
    LiveVoiceAnalysis? analysis,
    List<AgentTraceStep>? agentSteps,
    String? transcript,
    String? draftId,
    String? ticketId,
    String? department,
    GrievanceTicket? liveTicket,
    bool? isPending,
    bool? isFailed,
    bool? queuedOffline,
    bool? isVoiceTurn,
    bool? voiceReplyOnly,
    String? securityNotice,
    List<String>? blockedActions,
  }) {
    return ChatMessage(
      id: id,
      sender: sender,
      kind: kind,
      timestamp: timestamp,
      text: text ?? this.text,
      textEn: textEn ?? this.textEn,
      speakText: speakText ?? this.speakText,
      intent: intent ?? this.intent,
      analysis: analysis ?? this.analysis,
      agentSteps: agentSteps ?? this.agentSteps,
      transcript: transcript ?? this.transcript,
      draftId: draftId ?? this.draftId,
      ticketId: ticketId ?? this.ticketId,
      department: department ?? this.department,
      liveTicket: liveTicket ?? this.liveTicket,
      isPending: isPending ?? this.isPending,
      isFailed: isFailed ?? this.isFailed,
      queuedOffline: queuedOffline ?? this.queuedOffline,
      isVoiceTurn: isVoiceTurn ?? this.isVoiceTurn,
      voiceReplyOnly: voiceReplyOnly ?? this.voiceReplyOnly,
      securityNotice: securityNotice ?? this.securityNotice,
      blockedActions: blockedActions ?? this.blockedActions,
    );
  }
}
