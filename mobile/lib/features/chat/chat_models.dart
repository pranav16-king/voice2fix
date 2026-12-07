import 'package:flutter/foundation.dart';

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
          (json['responsible_department'] ?? json['department'] ?? '').toString(),
      slaDays: (json['sla_days'] is num) ? (json['sla_days'] as num).toInt() : 5,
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
      fileUri: (json['file_uri'] ?? json['file'] ?? json['url'] ?? '').toString(),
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
      changeSource:
          (json['change_source'] ?? json['by'] ?? 'AI_SYSTEM').toString(),
      summary: (json['change'] ??
              json['summary'] ??
              (fields.isNotEmpty
                  ? 'Updated ${fields.join(', ')}'
                  : 'Draft version saved'))
          .toString(),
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
    this.subcategory = '',
    this.descriptionEn = '',
    this.ward = '',
    this.missingDetails = const <String>[],
    this.isPossiblySensitive = false,
    this.confidence = 0.0,
    this.attachments = const <DraftAttachment>[],
    this.changedFields = const <String>[],
    this.previousValues = const <String, String>{},
    this.versions = const <DraftVersionEntry>[],
  });

  final String draftId;
  final String sessionId;
  final int version;
  final String status;
  final String language;
  final String? categoryId;
  final String category;
  final String subcategory;
  final String description;
  final String descriptionEn;
  final String location;
  final String ward;
  final DraftUrgency urgency;
  final List<String> missingDetails;
  final bool isPossiblySensitive;
  final double confidence;
  final List<DraftAttachment> attachments;
  final List<String> changedFields;
  final Map<String, String> previousValues;
  final List<DraftVersionEntry> versions;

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
    String? description,
    String? descriptionEn,
    String? location,
    String? ward,
    DraftUrgency? urgency,
    List<String>? missingDetails,
    bool? isPossiblySensitive,
    double? confidence,
    List<DraftAttachment>? attachments,
    List<String>? changedFields,
    Map<String, String>? previousValues,
    List<DraftVersionEntry>? versions,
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
      description: description ?? this.description,
      descriptionEn: descriptionEn ?? this.descriptionEn,
      location: location ?? this.location,
      ward: ward ?? this.ward,
      urgency: urgency ?? this.urgency,
      missingDetails: missingDetails ?? this.missingDetails,
      isPossiblySensitive: isPossiblySensitive ?? this.isPossiblySensitive,
      confidence: confidence ?? this.confidence,
      attachments: attachments ?? this.attachments,
      changedFields: changedFields ?? this.changedFields,
      previousValues: previousValues ?? this.previousValues,
      versions: versions ?? this.versions,
    );
  }

  factory GrievanceDraft.fromJson(
    Map<String, dynamic> json, {
    GrievanceDraft? previous,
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

    String extractLocation() {
      final rawLoc = json['location'] ?? payload['location'] ?? payload['extracted_location'];
      if (rawLoc is String) return rawLoc.trim();
      if (rawLoc is Map<String, dynamic>) {
        final parts = <String>[
          if (rawLoc['locality'] != null) rawLoc['locality'].toString(),
          if (rawLoc['landmark'] != null) rawLoc['landmark'].toString(),
          if (rawLoc['raw_text'] != null) rawLoc['raw_text'].toString(),
        ].where((s) => s.trim().isNotEmpty).toList();
        if (parts.isNotEmpty) return parts.join(', ');
      }
      return previous?.location ?? '';
    }

    final rawMissing =
        json['missing_details'] ?? payload['missing_details'] ?? json['missing_details_json'];
    final missing = rawMissing is List
        ? rawMissing.map((e) => e.toString()).where((s) => s.isNotEmpty).toList()
        : const <String>[];

    final rawChanged = json['changed_fields'] ?? payload['changed_fields'];
    final changed = rawChanged is List
        ? rawChanged.map((e) => e.toString()).where((s) => s.isNotEmpty).toList()
        : const <String>[];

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

    final newVersion =
        (json['version'] is num) ? (json['version'] as num).toInt() : (previous?.version ?? 1);
    final newLocation = extractLocation();
    final newCategory = pickStr(
      <String>['category', 'suggested_category'],
      previous?.category ?? 'General',
    );
    final newUrgency = DraftUrgencyX.fromRaw(
      pickStr(<String>['urgency'], previous?.urgency.apiValue ?? 'MEDIUM'),
    );
    final newDesc = pickStr(
      <String>['description', 'verbatim_text', 'original_text'],
      previous?.description ?? '',
    );

    final prevDiffs = <String, String>{...?(previous?.previousValues)};
    final computedChanged = <String>[...changed];
    if (previous != null) {
      if (newLocation != previous.location && newLocation.isNotEmpty) {
        prevDiffs['location'] = previous.location;
        if (!computedChanged.contains('location')) computedChanged.add('location');
      }
      if (newUrgency != previous.urgency) {
        prevDiffs['urgency'] = previous.urgency.apiValue;
        if (!computedChanged.contains('urgency')) computedChanged.add('urgency');
      }
      if (newCategory != previous.category) {
        prevDiffs['category'] = previous.category;
        if (!computedChanged.contains('category')) computedChanged.add('category');
      }
      if (newDesc != previous.description && newDesc.isNotEmpty) {
        prevDiffs['description'] = previous.description;
        if (!computedChanged.contains('description')) {
          computedChanged.add('description');
        }
      }
    }

    final finalVersions = versions.isNotEmpty
        ? versions
        : <DraftVersionEntry>[
            ...?previous?.versions,
            if (previous == null || newVersion > previous.version)
              DraftVersionEntry(
                version: newVersion,
                changeSource: previous == null ? 'AI_SYSTEM' : 'CITIZEN',
                summary: previous == null
                    ? 'Draft created by AI intake'
                    : (computedChanged.isNotEmpty
                        ? 'Updated ${computedChanged.join(', ')}'
                        : 'Draft updated to v$newVersion'),
                changedFields: computedChanged,
                timestamp: DateTime.now(),
              ),
          ];

    return GrievanceDraft(
      draftId: pickStr(<String>['draft_id', 'id'], previous?.draftId ?? ''),
      sessionId: pickStr(<String>['session_id'], previous?.sessionId ?? ''),
      version: newVersion,
      status: pickStr(<String>['status'], previous?.status ?? 'DRAFT'),
      language: pickStr(<String>['language', 'detected_language'], previous?.language ?? 'en'),
      categoryId: (json['category_id'] ?? payload['category_id'])?.toString(),
      category: newCategory,
      subcategory: pickStr(<String>['subcategory', 'suggested_subcategory'], previous?.subcategory ?? ''),
      description: newDesc,
      descriptionEn: pickStr(<String>['description_en', 'normalized_english_translation'], newDesc),
      location: newLocation,
      ward: pickStr(<String>['ward', 'ward_estimated'], previous?.ward ?? ''),
      urgency: newUrgency,
      missingDetails: missing,
      isPossiblySensitive:
          json['is_possibly_sensitive'] == true || payload['is_possibly_sensitive'] == true,
      confidence: (json['confidence'] is num)
          ? (json['confidence'] as num).toDouble()
          : (payload['confidence'] is num)
              ? (payload['confidence'] as num).toDouble()
              : (previous?.confidence ?? 0.85),
      attachments: atts.isNotEmpty ? atts : (previous?.attachments ?? const <DraftAttachment>[]),
      changedFields: computedChanged,
      previousValues: prevDiffs,
      versions: finalVersions,
    );
  }
}

/// Live AI analysis summary returned for every spoken or typed message.
@immutable
class LiveVoiceAnalysis {
  const LiveVoiceAnalysis({
    required this.detectedLanguage,
    this.transcript = '',
    this.category = '',
    this.subcategory = '',
    this.department = '',
    this.urgency = 'MEDIUM',
    this.location = '',
    this.confidence = 0.0,
    this.sttProvider = 'text_input',
    this.model = '',
  });

  final String detectedLanguage;
  final String transcript;
  final String category;
  final String subcategory;
  final String department;
  final String urgency;
  final String location;
  final double confidence;
  final String sttProvider;
  final String model;

  factory LiveVoiceAnalysis.fromJson(Map<String, dynamic> json) {
    return LiveVoiceAnalysis(
      detectedLanguage: (json['detected_language'] ?? 'en').toString(),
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
    );
  }
}

enum ChatSender { bot, user, system }

enum ChatMessageKind { text, voice, draft, ticket }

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
    this.analysis,
    this.voicePath,
    this.voiceDurationSeconds = 0,
    this.transcript,
    this.waveformBars = const <double>[0.35, 0.7, 0.5, 0.9, 0.4, 0.8, 0.6, 0.45],
    this.draftId,
    this.ticketId,
    this.department,
    this.isPending = false,
    this.isFailed = false,
    this.queuedOffline = false,
  });

  final String id;
  final ChatSender sender;
  final ChatMessageKind kind;
  final DateTime timestamp;
  final String text;
  final String? textEn;
  final String? speakText;
  final LiveVoiceAnalysis? analysis;
  final String? voicePath;
  final int voiceDurationSeconds;
  final String? transcript;
  final List<double> waveformBars;
  final String? draftId;
  final String? ticketId;
  final String? department;
  final bool isPending;
  final bool isFailed;
  final bool queuedOffline;

  ChatMessage copyWith({
    String? text,
    String? textEn,
    String? speakText,
    LiveVoiceAnalysis? analysis,
    String? transcript,
    String? draftId,
    String? ticketId,
    String? department,
    bool? isPending,
    bool? isFailed,
    bool? queuedOffline,
  }) {
    return ChatMessage(
      id: id,
      sender: sender,
      kind: kind,
      timestamp: timestamp,
      text: text ?? this.text,
      textEn: textEn ?? this.textEn,
      speakText: speakText ?? this.speakText,
      analysis: analysis ?? this.analysis,
      voicePath: voicePath,
      voiceDurationSeconds: voiceDurationSeconds,
      transcript: transcript ?? this.transcript,
      waveformBars: waveformBars,
      draftId: draftId ?? this.draftId,
      ticketId: ticketId ?? this.ticketId,
      department: department ?? this.department,
      isPending: isPending ?? this.isPending,
      isFailed: isFailed ?? this.isFailed,
      queuedOffline: queuedOffline ?? this.queuedOffline,
    );
  }
}
