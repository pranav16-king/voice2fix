import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:intl/intl.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/config/api_config.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/network/api_client.dart';
import '../../core/notifications/notification_service.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../auth/auth_provider.dart';
import '../chat/chat_provider.dart';
import '../chat/voice_hardware_service.dart';
import '../dashboard/dashboard_models.dart';
import '../dashboard/dashboard_provider.dart';
import '../shell/main_shell_screen.dart';
import 'escalation_card.dart';
import 'missing_information_card.dart';
import 'task_progress_card.dart';

/// Grievance Detail Sheet (`/complaint/:id`) styled after HealthOS lavender sheet
/// (DESIGN.md Section 2.4 `[data-theme="lavender"]`, Section 7.7–7.10).
class ComplaintDetailScreen extends ConsumerStatefulWidget {
  const ComplaintDetailScreen({
    super.key,
    required this.ticketId,
  });

  final String ticketId;

  @override
  ConsumerState<ComplaintDetailScreen> createState() =>
      _ComplaintDetailScreenState();
}

class _ComplaintDetailScreenState extends ConsumerState<ComplaintDetailScreen> {
  final ImagePicker _imagePicker = ImagePicker();

  GrievanceTicket? _ticket;
  Map<String, dynamic>? _escalation;
  Map<String, dynamic>? _tasks;
  List<Map<String, dynamic>> _missing = const <Map<String, dynamic>>[];
  List<Map<String, dynamic>> _incidentCandidates = const <Map<String, dynamic>>[];
  bool _isSubmittingIncidentFeedback = false;
  List<TimelineEvent> _timeline = const <TimelineEvent>[];
  bool _isLoading = true;
  bool _isSubmittingAction = false;
  bool _isSpeaking = false;
  bool _detailsExpanded = false;
  String? _errorMessage;
  String? _actionBanner;
  FeedbackBannerType _actionType = FeedbackBannerType.success;
  Timer? _slaTimer;
  DateTime _now = DateTime.now();

  String _formatReverseSla(DateTime deadline) {
    final diff = deadline.toUtc().difference(_now.toUtc());
    final abs = diff.abs();
    final days = abs.inDays;
    final hours = abs.inHours % 24;
    final mins = abs.inMinutes % 60;
    final secs = abs.inSeconds % 60;
    String two(int n) => n.toString().padLeft(2, '0');
    final span = days > 0
        ? '${days}d ${two(hours)}h ${two(mins)}m ${two(secs)}s'
        : hours > 0
            ? '${two(hours)}h ${two(mins)}m ${two(secs)}s'
            : '${two(mins)}m ${two(secs)}s';
    return diff.isNegative ? 'Overdue $span' : '$span left';
  }

  @override
  void initState() {
    super.initState();
    _slaTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      final t = _ticket;
      if (!mounted || t == null || t.slaDeadline == null) return;
      final s = t.status.toUpperCase();
      if (s == 'CLOSED' ||
          s == 'CLOSED_AUTO' ||
          s == 'RESOLVED' ||
          s == 'RESOLVED_PENDING_CITIZEN' ||
          s == 'COMPLETED') {
        return;
      }
      setState(() => _now = DateTime.now());
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _loadAll();
    });
  }

  @override
  void dispose() {
    _slaTimer?.cancel();
    if (_isSpeaking) {
      unawaited(ref.read(voiceHardwareServiceProvider).stopSpeaking());
    }
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    final api = ref.read(apiClientProvider);
    unawaited(_loadEscalation());
    unawaited(_loadTasks());
    unawaited(_loadMissing());
    unawaited(_loadIncidentCandidates());
    GrievanceTicket? loadedTicket;
    List<TimelineEvent> loadedTimeline = const <TimelineEvent>[];
    String? errMsg;

    await Future.wait<void>(<Future<void>>[
      api.get<dynamic>('/api/grievances/${widget.ticketId}').then((res) {
        final data = res.data;
        if (data is Map<String, dynamic>) {
          final raw = data['ticket'] is Map<String, dynamic>
              ? data['ticket'] as Map<String, dynamic>
              : data;
          loadedTicket = GrievanceTicket.fromJson(raw);
        }
      }).catchError((Object err) {
        errMsg = err is ApiException
            ? err.message
            : 'Unable to load complaint details.';
      }),
      api
          .get<dynamic>('/api/grievances/${widget.ticketId}/timeline')
          .then((res) {
        final data = res.data;
        List<dynamic>? rawList;
        if (data is List) {
          rawList = data;
        } else if (data is Map<String, dynamic>) {
          final candidate = data['timeline'] ?? data['events'] ?? data['items'];
          if (candidate is List) rawList = candidate;
        }
        if (rawList != null) {
          loadedTimeline = rawList
              .whereType<Map<String, dynamic>>()
              .map(TimelineEvent.fromJson)
              .toList(growable: false);
        }
      }).catchError((_) {
        // Timeline gracefully stays empty if unavailable.
      }),
    ]);

    if (!mounted) return;
    setState(() {
      _ticket = loadedTicket;
      _timeline = loadedTimeline;
      _isLoading = false;
      _errorMessage = loadedTicket == null ? (errMsg ?? 'Not found') : null;
      if (loadedTicket != null &&
          ((loadedTicket!.beforePhotoUrl?.isNotEmpty ?? false) ||
              (loadedTicket!.afterPhotoUrl?.isNotEmpty ?? false) ||
              loadedTicket!.attachments.isNotEmpty)) {
        _detailsExpanded = true;
      }
    });
  }

  /// Optional extra: the screen works without it, so failures are ignored.
  Future<void> _loadEscalation() async {
    try {
      final res = await ref
          .read(apiClientProvider)
          .get<dynamic>('/api/grievances/${widget.ticketId}/escalations');
      final data = res.data;
      if (mounted && data is Map<String, dynamic>) {
        setState(() => _escalation = data);
      }
    } catch (_) {}
  }

  Future<void> _loadTasks() async {
    try {
      final res = await ref
          .read(apiClientProvider)
          .get<dynamic>('/api/grievances/${widget.ticketId}/tasks');
      final data = res.data;
      if (mounted && data is Map<String, dynamic>) {
        setState(() => _tasks = data);
      }
    } catch (_) {}
  }

  List<Map<String, dynamic>> _fieldsOf(dynamic data) =>
      data is Map<String, dynamic>
          ? (data['fields'] as List<dynamic>? ?? const <dynamic>[])
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[];

  Future<void> _loadMissing() async {
    try {
      final res = await ref.read(apiClientProvider).get<dynamic>(
          '/api/grievances/${widget.ticketId}/missing-information');
      if (mounted) setState(() => _missing = _fieldsOf(res.data));
    } catch (_) {}
  }

  Future<String?> _sendMissing(Map<String, String> answers) async {
    try {
      final res = await ref.read(apiClientProvider).post<dynamic>(
        '/api/grievances/${widget.ticketId}/missing-information',
        data: <String, dynamic>{'answers': answers},
      );
      if (mounted) setState(() => _missing = _fieldsOf(res.data));
      return null;
    } on ApiException catch (err) {
      return err.message;
    } catch (_) {
      return 'Could not send. Check your connection and try again.';
    }
  }

  Future<void> _loadIncidentCandidates() async {
    try {
      final res = await ref.read(apiClientProvider).get<dynamic>(
            '/api/grievances/${widget.ticketId}/incident-candidates',
          );
      final raw = res.data is Map<String, dynamic>
          ? (res.data as Map<String, dynamic>)['suggestions']
          : null;
      if (mounted && raw is List) {
        setState(() => _incidentCandidates = raw
            .whereType<Map<String, dynamic>>()
            .toList(growable: false));
      }
    } catch (_) {}
  }

  Future<void> _submitIncidentFeedback(String suggestionId, String decision) async {
    setState(() => _isSubmittingIncidentFeedback = true);
    try {
      await ref.read(apiClientProvider).post<dynamic>(
            '/api/grievances/${widget.ticketId}/incident-feedback',
            data: <String, dynamic>{'suggestion_id': suggestionId, 'decision': decision},
          );
      await _loadIncidentCandidates();
      if (mounted) {
        setState(() {
          _actionBanner = 'Your incident match feedback was sent to the review team.';
          _actionType = FeedbackBannerType.success;
        });
      }
    } catch (error) {
      if (mounted) {
        setState(() {
          _actionBanner = error is ApiException ? error.message : 'Unable to send your response.';
          _actionType = FeedbackBannerType.error;
        });
      }
    } finally {
      if (mounted) setState(() => _isSubmittingIncidentFeedback = false);
    }
  }

  Future<void> _confirmResolution() async {
    final strings = ref.read(stringsProvider);
    setState(() => _isSubmittingAction = true);
    try {
      final res = await ref.read(apiClientProvider).post<dynamic>(
            '/api/grievances/${widget.ticketId}/confirm-resolution',
            data: const <String, dynamic>{
              'note': 'Citizen confirmed satisfactory resolution.',
            },
          );
      if (res.data is Map<String, dynamic> &&
          (res.data as Map<String, dynamic>)['ticket']
              is Map<String, dynamic>) {
        final updated = GrievanceTicket.fromJson(
          (res.data as Map<String, dynamic>)['ticket'] as Map<String, dynamic>,
        );
        ref.read(dashboardProvider.notifier).upsertTicket(updated);
      }
      if (!mounted) return;
      final closedNotif = CitizenNotification(
        id: 'NOTIF-${widget.ticketId}-CLOSED',
        title: '${widget.ticketId} · ${strings.statusClosed}',
        body: strings.resolutionConfirmedBanner,
        ticketId: widget.ticketId,
        unread: false,
        createdAt: DateTime.now(),
      );
      ref.read(dashboardProvider.notifier).pushIncomingNotification(closedNotif);
      if (ref.read(authProvider).user?.channels['push'] != false) {
        await ref.read(notificationServiceProvider).showLocalNotification(
              dedupeKey: closedNotif.id,
              title: closedNotif.title,
              body: closedNotif.body,
              ticketId: widget.ticketId,
            );
      }
      if (!mounted) return;
      setState(() {
        _isSubmittingAction = false;
        _actionBanner = strings.resolutionConfirmedBanner;
        _actionType = FeedbackBannerType.success;
      });
      await _loadAll();
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _isSubmittingAction = false;
        _actionBanner = e.message;
        _actionType = FeedbackBannerType.error;
      });
    }
  }

  Future<void> _attachAdditionalPhoto() async {
    final strings = ref.read(stringsProvider);
    try {
      final picked = await _imagePicker.pickImage(
        source: ImageSource.gallery,
        imageQuality: 80,
      );
      if (picked == null || !mounted) return;
      final bytes = await picked.readAsBytes();
      setState(() => _isSubmittingAction = true);
      await ref.read(apiClientProvider).uploadMultipart<dynamic>(
        '/api/grievances/${widget.ticketId}/attachments?analyse=true',
        files: <MultipartFileEntry>[
          MultipartFileEntry(
            fieldName: 'file',
            filename: picked.name.isNotEmpty ? picked.name : 'evidence.jpg',
            bytes: bytes,
          ),
        ],
      );
      if (!mounted) return;
      setState(() {
        _isSubmittingAction = false;
        _detailsExpanded = true;
        _actionBanner = strings.addPhotoLabel;
        _actionType = FeedbackBannerType.success;
      });
      await _loadAll();
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _isSubmittingAction = false;
        _actionBanner = e.message;
        _actionType = FeedbackBannerType.error;
      });
    } catch (_) {
      if (mounted) {
        setState(() => _isSubmittingAction = false);
      }
    }
  }

  Future<void> _openDisputeModal() async {
    final strings = ref.read(stringsProvider);

    final disputed = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (ctx) => HealthOsBottomSheetFrame(
        accent: AppScreenAccent.lavender,
        padding: EdgeInsets.zero,
        child: _DisputeModalSheet(
          ticketId: widget.ticketId,
          imagePicker: _imagePicker,
        ),
      ),
    );

    if (disputed == true && mounted) {
      final reopenNotif = CitizenNotification(
        id: 'NOTIF-${widget.ticketId}-REOPENED-${DateTime.now().millisecondsSinceEpoch}',
        title: '${widget.ticketId} · ${strings.statusReopened}',
        body: strings.ticketReopenedBanner,
        ticketId: widget.ticketId,
        unread: true,
        createdAt: DateTime.now(),
      );
      ref.read(dashboardProvider.notifier).pushIncomingNotification(reopenNotif);
      if (ref.read(authProvider).user?.channels['push'] != false) {
        await ref.read(notificationServiceProvider).showLocalNotification(
              dedupeKey: reopenNotif.id,
              title: reopenNotif.title,
              body: reopenNotif.body,
              ticketId: widget.ticketId,
            );
      }
      if (!mounted) return;
      setState(() {
        _isSubmittingAction = false;
        _actionBanner = strings.ticketReopenedBanner;
        _actionType = FeedbackBannerType.info;
      });
      await _loadAll();
    } else if (mounted) {
      setState(() => _isSubmittingAction = false);
    }
  }

  Future<void> _toggleListenAudio(
    GrievanceTicket ticket,
    AppStrings strings,
  ) async {
    final notifier = ref.read(chatProvider.notifier);
    if (_isSpeaking) {
      await notifier.stopSpeaking();
      if (mounted) setState(() => _isSpeaking = false);
      return;
    }

    final dept = ticket.department.isNotEmpty
        ? ticket.department
        : (ticket.departmentId ?? '');
    final parts = <String>[
      ticket.displayTitle,
      if (dept.isNotEmpty) '${strings.departmentLabel}: $dept',
      '${strings.priorityField}: ${ticket.priorityBand}',
      if (ticket.resolutionText != null && ticket.resolutionText!.isNotEmpty)
        ticket.resolutionText!,
    ];

    setState(() => _isSpeaking = true);
    final langCode = ref.read(localeProvider).code;
    await notifier.readAloud(parts.join('. '), languageCode: langCode);
    if (mounted) {
      setState(() => _isSpeaking = false);
    }
  }

  void _askAiAboutTicket() {
    final ticketId = _ticket?.ticketId ?? widget.ticketId;
    ref.read(shellTabIndexProvider.notifier).setTab(2);
    unawaited(
      ref
          .read(chatProvider.notifier)
          .sendTextMessage('Check status and explain updates for $ticketId'),
    );
    _closeSheet();
  }

  void _copyTicketId() {
    final strings = ref.read(stringsProvider);
    Clipboard.setData(ClipboardData(text: widget.ticketId));
    setState(() {
      _actionBanner = strings.copiedIdBanner;
      _actionType = FeedbackBannerType.info;
    });
  }

  void _closeSheet() {
    if (Navigator.of(context).canPop()) {
      Navigator.of(context).maybePop();
    }
  }

  void _openPhotoPreview(_PhotoEntry entry) {
    showDialog<void>(
      context: context,
      barrierColor: HealthOsTokens.ink900.withValues(alpha: 0.78),
      builder: (ctx) => Dialog(
        backgroundColor: Colors.transparent,
        insetPadding: const EdgeInsets.all(AppSpacing.s16),
        child: Stack(
          alignment: Alignment.center,
          children: [
            InteractiveViewer(
              minScale: 0.8,
              maxScale: 4.0,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(AppRadius.lg),
                child: Image.network(
                  entry.url,
                  fit: BoxFit.contain,
                  errorBuilder: (_, __, ___) => Container(
                    padding: const EdgeInsets.all(AppSpacing.s32),
                    color: HealthOsTokens.bgSurface,
                    child: const Icon(LucideIcons.image, size: 42),
                  ),
                ),
              ),
            ),
            Positioned(
              top: 8,
              right: 8,
              child: HealthOsCircleIconButton(
                icon: LucideIcons.x,
                size: 36,
                backgroundColor: HealthOsTokens.bgSurface,
                onPressed: () => Navigator.of(ctx).pop(),
              ),
            ),
          ],
        ),
      ),
    );
  }

  int _stageIndexFor(GrievanceTicket ticket) {
    switch (ticket.normalizedStatus) {
      case 'received':
      case 'pending':
        return 1;
      case 'in_review':
      case 'human_review':
      case 'human_review_restricted':
        return 2;
      case 'assigned':
        return 3;
      case 'in_progress':
      case 'with_officer':
      case 'reopened':
      case 'reopened_disputed':
        return 4;
      case 'resolved':
      case 'resolution_proposed':
      case 'resolved_pending_citizen':
        return 5;
      case 'closed':
      case 'closed_auto':
        return 6;
      default:
        return 2;
    }
  }

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final baseUrl = ref.watch(apiBaseUrlProvider);
    final ticket = _ticket;
    const colors = AppColors.lavender;
    final isOverlay = ModalRoute.of(context)?.opaque == false;
    final topInset = MediaQuery.paddingOf(context).top;
    final peekHeight = isOverlay ? (topInset + 22) : (topInset + 38);
    final stageNumber = ticket == null ? 1 : _stageIndexFor(ticket);

    return Theme(
      data: Theme.of(context).copyWith(
        extensions: <ThemeExtension<dynamic>>[colors],
        colorScheme: Theme.of(context).colorScheme.copyWith(
              primary: colors.accent,
              onPrimary: colors.onPrimary,
              secondary: colors.accentInk,
            ),
      ),
      child: Scaffold(
        backgroundColor: isOverlay
            ? Colors.transparent
            : HealthOsTokens.mauve500.withValues(alpha: 0.92),
        body: Column(
          children: [
            // Dimmed mauve backdrop strip / peek of underlying view
            GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: _closeSheet,
              child: Container(
                height: peekHeight,
                width: double.infinity,
                padding: EdgeInsets.fromLTRB(
                  AppSpacing.s20,
                  topInset + 6,
                  AppSpacing.s20,
                  6,
                ),
                alignment: Alignment.bottomLeft,
                child: isOverlay
                    ? const SizedBox.shrink()
                    : Center(
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(
                            maxWidth: AppSpacing.maxMobileWidth,
                          ),
                          child: Row(
                            children: [
                              Container(
                                width: 8,
                                height: 8,
                                decoration: BoxDecoration(
                                  color: Colors.white.withValues(alpha: 0.5),
                                  shape: BoxShape.circle,
                                ),
                              ),
                              const SizedBox(width: AppSpacing.s8),
                              Text(
                                strings.complaintDetailsTitle,
                                style: context.appText.bodySmall?.copyWith(
                                  color: Colors.white.withValues(alpha: 0.72),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
              ),
            ),
            // Rising HealthOS Lavender Bottom Sheet
            Expanded(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(
                    maxWidth: AppSpacing.maxMobileWidth,
                  ),
                  child: Container(
                    decoration: const BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [
                          HealthOsTokens.bgScreen,
                          HealthOsTokens.bgScreenEnd,
                        ],
                      ),
                      borderRadius: BorderRadius.vertical(
                        top: Radius.circular(AppRadius.xl),
                      ),
                      boxShadow: AppShadows.sheetTop,
                    ),
                    child: ClipRRect(
                      borderRadius: const BorderRadius.vertical(
                        top: Radius.circular(AppRadius.xl),
                      ),
                      child: Stack(
                        children: [
                          // Subtle top radial lavender wash inside sheet
                          Positioned(
                            top: -40,
                            left: 0,
                            right: 0,
                            height: 220,
                            child: IgnorePointer(
                              child: DecoratedBox(
                                decoration: BoxDecoration(
                                  gradient: RadialGradient(
                                    center: Alignment.topCenter,
                                    radius: 1.0,
                                    colors: [
                                      HealthOsTokens.lav50
                                          .withValues(alpha: 0.85),
                                      HealthOsTokens.lav50
                                          .withValues(alpha: 0.0),
                                    ],
                                  ),
                                ),
                              ),
                            ),
                          ),
                          Column(
                            children: [
                              const SizedBox(height: AppSpacing.s8),
                              Center(
                                child: Container(
                                  width: 36,
                                  height: 4,
                                  decoration: BoxDecoration(
                                    color: HealthOsTokens.sheetHandle,
                                    borderRadius:
                                        BorderRadius.circular(AppRadius.full),
                                  ),
                                ),
                              ),
                              _SheetTopHeader(
                                stageLabel: strings
                                    .stageOfLabel(stageNumber, 6)
                                    .toUpperCase(),
                                ticketId: widget.ticketId,
                                onCopyId: _copyTicketId,
                                onClose: _closeSheet,
                                closeTooltip: strings.closeLabel,
                              ),
                              Expanded(
                                child: RefreshIndicator(
                                  color: HealthOsTokens.lav700,
                                  onRefresh: _loadAll,
                                  child: ListView(
                                    padding: const EdgeInsets.fromLTRB(
                                      AppSpacing.s20,
                                      AppSpacing.s8,
                                      AppSpacing.s20,
                                      AppSpacing.s24,
                                    ),
                                    children: [
                                      _buildSheetContent(
                                        context,
                                        strings,
                                        baseUrl,
                                        ticket,
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                              if (ticket != null)
                                _StickyBottomCtaBar(
                                  ticket: ticket,
                                  strings: strings,
                                  isSubmitting: _isSubmittingAction,
                                  onConfirmResolution: _confirmResolution,
                                  onDisputeResolution: _openDisputeModal,
                                  onAskAi: _askAiAboutTicket,
                                  onAddPhoto: _attachAdditionalPhoto,
                                ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSheetContent(
    BuildContext context,
    AppStrings strings,
    String baseUrl,
    GrievanceTicket? ticket,
  ) {
    if (_isLoading && ticket == null) {
      return const ListSkeleton(count: 3);
    }

    if (_errorMessage != null && ticket == null) {
      return ErrorRetryCard(
        message: _errorMessage!,
        retryLabel: strings.retryLabel,
        onRetry: _loadAll,
      );
    }

    if (ticket == null) {
      return EmptyStateCard(
        icon: LucideIcons.fileWarning,
        title: strings.errUnexpected,
      );
    }

    final photoItems = <_PhotoEntry>[
      if (ticket.beforePhotoUrl != null && ticket.beforePhotoUrl!.isNotEmpty)
        _PhotoEntry(
          label: strings.beforeLabel,
          url: ApiConfig.resolveMediaUrl(baseUrl, ticket.beforePhotoUrl!),
        ),
      if (ticket.afterPhotoUrl != null && ticket.afterPhotoUrl!.isNotEmpty)
        _PhotoEntry(
          label: strings.afterWorkLabel,
          url: ApiConfig.resolveMediaUrl(baseUrl, ticket.afterPhotoUrl!),
        ),
      ...ticket.attachments.map(
        (att) => _PhotoEntry(
          label: att.kind == 'after' ? strings.afterWorkLabel : strings.beforeLabel,
          url: ApiConfig.resolveMediaUrl(baseUrl, att.fileUri),
          aiNote: att.aiObservation,
        ),
      ),
    ];

    final hasSeparateDescription = ticket.description.trim().isNotEmpty &&
        ticket.description.trim() != ticket.displayTitle;
    final slaChipText = '${ticket.slaDays}d';
    final statusUpper = ticket.status.toUpperCase();
    final isClosed = statusUpper == 'CLOSED' ||
        statusUpper == 'CLOSED_AUTO' ||
        statusUpper == 'RESOLVED' ||
        statusUpper == 'RESOLVED_PENDING_CITIZEN' ||
        statusUpper == 'COMPLETED';
    final slaShort = isClosed
        ? 'Completed'
        : (ticket.slaDeadline != null
            ? _formatReverseSla(ticket.slaDeadline!)
            : '${ticket.slaDays}d SLA');
    final deptName = ticket.department.isNotEmpty
        ? ticket.department
        : (ticket.departmentId ?? '—');
    final locationSummary = _formatLocation(ticket);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_actionBanner != null) ...[
          FeedbackBanner(message: _actionBanner!, type: _actionType),
          const SizedBox(height: AppSpacing.s12),
        ],
        if (ticket.sensitive || ticket.identityHiding) ...[
          FeedbackBanner(
            message: strings.sensitiveNotice,
            type: FeedbackBannerType.info,
          ),
          const SizedBox(height: AppSpacing.s12),
        ],

        // Headline H1 (--plum-900 #2E1F47, 26-28/32, w500)
        TranslatedText(
          ticket.displayTitle,
          maxLines: _detailsExpanded ? 8 : 3,
          overflow: TextOverflow.ellipsis,
          style: context.appText.headlineLarge?.copyWith(
            fontSize: 26,
            height: 32 / 26,
            fontWeight: FontWeight.w500,
            letterSpacing: -0.26,
            color: HealthOsTokens.plum900,
          ),
        ),
        if (hasSeparateDescription) ...[
          const SizedBox(height: AppSpacing.s8),
          TranslatedText(
            ticket.description,
            maxLines: _detailsExpanded ? 10 : 3,
            overflow: TextOverflow.ellipsis,
            style: context.appText.bodyMedium?.copyWith(
              color: HealthOsTokens.ink600,
            ),
          ),
        ],
        const SizedBox(height: AppSpacing.s16),

        // Inline Listen Pill + Status & Priority Pills (single compact strip)
        Wrap(
          spacing: AppSpacing.s8,
          runSpacing: AppSpacing.s8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            _ListenAudioPill(
              isPlaying: _isSpeaking,
              label:
                  '${_isSpeaking ? strings.stopSpeakingLabel : strings.listenLabel} · $slaChipText',
              onTap: () => _toggleListenAudio(ticket, strings),
            ),
            StatusChip.fromStatus(ticket.status, strings),
            HealthOsChip(
              label: ticket.priorityBand,
              variant: HealthOsChipVariant.statusLavender,
              customBg: ticket.isSevere
                  ? HealthOsTokens.dangerBg
                  : HealthOsTokens.lav100,
              customFg: ticket.isSevere
                  ? HealthOsTokens.danger
                  : HealthOsTokens.lav700,
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.s12),

        // Full-width Expandable Routing, 8-Param Summary & Evidence Pill Card
        _RoutingAccordionCard(
          ticket: ticket,
          strings: strings,
          departmentName: deptName,
          locationSummary: locationSummary,
          slaShort: slaShort,
          photoItems: photoItems,
          isExpanded: _detailsExpanded,
          isSubmitting: _isSubmittingAction,
          onToggle: () => setState(() => _detailsExpanded = !_detailsExpanded),
          onCopyId: _copyTicketId,
          onAddPhoto: ticket.isClosed ? null : _attachAdditionalPhoto,
          onOpenPhoto: _openPhotoPreview,
        ),
        const SizedBox(height: AppSpacing.s16),

        // Resolution Summary Callout when officer proposed/submitted resolution
        if (ticket.resolutionText != null &&
            ticket.resolutionText!.trim().isNotEmpty) ...[
          Container(
            padding: const EdgeInsets.all(AppSpacing.s16),
            decoration: BoxDecoration(
              color: HealthOsTokens.lav50,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              border: Border.all(color: HealthOsTokens.lav300.withValues(alpha: 0.6)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  strings.resolutionCheckTitle.toUpperCase(),
                  style: context.appText.labelSmall?.copyWith(
                    color: HealthOsTokens.lav700,
                  ),
                ),
                const SizedBox(height: AppSpacing.s4),
                TranslatedText(
                  ticket.resolutionText!,
                  style: context.appText.bodyMedium?.copyWith(
                    color: HealthOsTokens.plum900,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.s16),
        ],

        if (_incidentCandidates.isNotEmpty)
          _CitizenIncidentMatchCard(
            candidates: _incidentCandidates,
            isSubmitting: _isSubmittingIncidentFeedback,
            onDecision: _submitIncidentFeedback,
          ),
        _CitizenNextActionCard(ticket: ticket, tasks: _tasks),
        if (_escalation != null) EscalationCard(data: _escalation!),
        if (_missing.isNotEmpty)
          MissingInformationCard(fields: _missing, onSubmit: _sendMissing),
        if (_tasks != null) TaskProgressCard(data: _tasks!),

        // Unified White Plan & Audit Timeline Card (24px radius, shadow-1)
        _UnifiedResolutionPlanCard(
          ticket: ticket,
          timeline: _timeline,
          activeStageIndex: _stageIndexFor(ticket) - 1,
          strings: strings,
        ),
      ],
    );
  }

  String _formatLocation(GrievanceTicket ticket) {
    final parts = <String>[
      if (ticket.broadLocationLocality.trim().isNotEmpty)
        ticket.broadLocationLocality.trim(),
      if (ticket.broadLocationTaluka.trim().isNotEmpty)
        ticket.broadLocationTaluka.trim(),
    ];
    if (parts.isNotEmpty) return parts.join(', ');
    if (ticket.location.trim().isNotEmpty) return ticket.location.trim();
    return '—';
  }
}

class _CitizenIncidentMatchCard extends StatelessWidget {
  const _CitizenIncidentMatchCard({
    required this.candidates,
    required this.isSubmitting,
    required this.onDecision,
  });

  final List<Map<String, dynamic>> candidates;
  final bool isSubmitting;
  final Future<void> Function(String suggestionId, String decision) onDecision;

  String _feedbackLabel(dynamic value) {
    switch (value?.toString()) {
      case 'SAME_INCIDENT': return 'Same incident';
      case 'SEPARATE_ISSUE': return 'Separate issue';
      case 'UNSURE': return 'Not sure';
      default: return '';
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: AppSpacing.s16),
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: HealthOsTokens.bgSurface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: HealthOsTokens.borderHairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TranslatedText('Does this look like the same incident?', style: context.appText.headlineSmall),
          const SizedBox(height: AppSpacing.s4),
          TranslatedText(
            'Your answer helps the review team group reports correctly. An officer will make the final decision.',
            style: context.appText.bodySmall,
          ),
          const SizedBox(height: AppSpacing.s12),
          for (final candidate in candidates) ...[
            TranslatedText(
              '${candidate['category'] ?? 'Civic issue'} · ${candidate['location'] ?? 'Nearby area'}',
              style: context.appText.labelLarge,
            ),
            TranslatedText('${candidate['report_count'] ?? 1} related report(s)', style: context.appText.bodySmall),
            const SizedBox(height: AppSpacing.s8),
            Wrap(
              spacing: AppSpacing.s8,
              runSpacing: AppSpacing.s8,
              children: [
                OutlinedButton(
                  onPressed: isSubmitting ? null : () => onDecision(candidate['suggestion_id'].toString(), 'SAME_INCIDENT'),
                  child: const TranslatedText('Same incident'),
                ),
                OutlinedButton(
                  onPressed: isSubmitting ? null : () => onDecision(candidate['suggestion_id'].toString(), 'SEPARATE_ISSUE'),
                  child: const TranslatedText('Separate issue'),
                ),
                TextButton(
                  onPressed: isSubmitting ? null : () => onDecision(candidate['suggestion_id'].toString(), 'UNSURE'),
                  child: const TranslatedText('Not sure'),
                ),
              ],
            ),
            if (candidate['citizen_feedback'] != null)
              TranslatedText('Your response: ${_feedbackLabel(candidate['citizen_feedback'])}', style: context.appText.bodySmall),
            const SizedBox(height: AppSpacing.s8),
          ],
        ],
      ),
    );
  }
}

class _CitizenNextActionCard extends StatelessWidget {
  const _CitizenNextActionCard({required this.ticket, required this.tasks});

  final GrievanceTicket ticket;
  final Map<String, dynamic>? tasks;

  @override
  Widget build(BuildContext context) {
    final rows = (tasks?['tasks'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .toList(growable: false);
    Map<String, dynamic>? active;
    for (final row in rows) {
      if (row['status']?.toString().toUpperCase() == 'IN_PROGRESS') {
        active = row;
        break;
      }
    }
    if (active == null) {
      for (final row in rows) {
        if (row['status']?.toString().toUpperCase() != 'COMPLETED') {
          active = row;
          break;
        }
      }
    }
    final waiting = active?['waiting_for'] is List
        ? (active!['waiting_for'] as List).whereType<String>().join(', ')
        : '';
    final status = ticket.status.toUpperCase();
    String action;
    if (active != null) {
      final taskStatus = active['status']?.toString().toUpperCase();
      final department = active['department']?.toString() ?? ticket.department;
      final title = active['title']?.toString() ?? 'this complaint';
      if (taskStatus == 'IN_PROGRESS') {
        action = '$department is working on $title.';
      } else if (taskStatus == 'WAITING') {
        action = waiting.isEmpty
            ? '$department is waiting for a required hand-off.'
            : '$department will continue after $waiting completes its step.';
      } else {
        action = '$department is the next department expected to work on $title.';
      }
    } else if (status == 'RESOLVED_PENDING_CITIZEN' || status == 'RESOLUTION_PROPOSED') {
      action = 'Review the proposed resolution, then confirm it or report that the issue remains.';
    } else if (status == 'RESOLVED' || status == 'CLOSED' ||
        status == 'CLOSED_AUTO' || status == 'COMPLETED') {
      action = 'This complaint is marked resolved. Review the update and share feedback if needed.';
    } else {
      action = 'Your complaint is with ${ticket.department} for review. The latest status will appear here.';
    }
    final due = DateTime.tryParse(active?['deadline']?.toString() ?? '') ?? ticket.slaDeadline;

    return Container(
      margin: const EdgeInsets.only(bottom: AppSpacing.s16),
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: HealthOsTokens.bgSurface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: HealthOsTokens.borderHairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TranslatedText('Next action', style: context.appText.headlineSmall),
          const SizedBox(height: AppSpacing.s4),
          TranslatedText(action, style: context.appText.bodyMedium),
          if (due != null && !ticket.isResolvedStage && !ticket.isClosed)
            TranslatedText(
              'Target date: ${DateFormat.yMMMd().format(due.toLocal())}',
              style: context.appText.bodySmall,
            ),
        ],
      ),
    );
  }
}

class _SheetTopHeader extends StatelessWidget {
  const _SheetTopHeader({
    required this.stageLabel,
    required this.ticketId,
    required this.onCopyId,
    required this.onClose,
    required this.closeTooltip,
  });

  final String stageLabel;
  final String ticketId;
  final VoidCallback onCopyId;
  final VoidCallback onClose;
  final String closeTooltip;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.s20,
        AppSpacing.s8,
        AppSpacing.s16,
        AppSpacing.s4,
      ),
      child: Row(
        children: [
          const Icon(
            LucideIcons.toggleRight,
            size: 20,
            color: HealthOsTokens.ink900,
          ),
          const SizedBox(width: AppSpacing.s8),
          Expanded(
            child: InkWell(
              onTap: onCopyId,
              borderRadius: BorderRadius.circular(AppRadius.xs),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Flexible(
                      child: Text(
                        '$stageLabel · $ticketId',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.appText.labelSmall?.copyWith(
                          color: HealthOsTokens.ink600,
                          fontWeight: FontWeight.w600,
                          letterSpacing: 0.66,
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
                      ),
                    ),
                    const SizedBox(width: 4),
                    const Icon(
                      LucideIcons.copy,
                      size: 11,
                      color: HealthOsTokens.ink500,
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(width: AppSpacing.s8),
          HealthOsCircleIconButton(
            icon: LucideIcons.x,
            size: 36,
            iconSize: 18,
            tooltip: closeTooltip,
            onPressed: onClose,
          ),
        ],
      ),
    );
  }
}

class _ListenAudioPill extends StatelessWidget {
  const _ListenAudioPill({
    required this.isPlaying,
    required this.label,
    required this.onTap,
  });

  final bool isPlaying;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: () {
          HapticFeedback.selectionClick();
          onTap();
        },
        borderRadius: BorderRadius.circular(AppRadius.full),
        child: AnimatedContainer(
          duration: AppMotion.fast,
          height: 32,
          padding: const EdgeInsets.fromLTRB(4, 0, 12, 0),
          decoration: BoxDecoration(
            color: isPlaying ? HealthOsTokens.lav100 : HealthOsTokens.bgSurface,
            borderRadius: BorderRadius.circular(AppRadius.full),
            border: Border.all(
              color: isPlaying
                  ? HealthOsTokens.lav300
                  : HealthOsTokens.borderHairline,
            ),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 24,
                height: 24,
                decoration: BoxDecoration(
                  color: isPlaying
                      ? HealthOsTokens.lav700
                      : HealthOsTokens.ink800,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  isPlaying ? LucideIcons.square : LucideIcons.play,
                  size: 10,
                  color: HealthOsTokens.onDark,
                ),
              ),
              const SizedBox(width: 8),
              _MiniWaveformDots(active: isPlaying),
              const SizedBox(width: 8),
              Text(
                label,
                style: context.appText.labelMedium?.copyWith(
                  fontSize: 12,
                  fontWeight: FontWeight.w500,
                  color: HealthOsTokens.ink900,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MiniWaveformDots extends StatelessWidget {
  const _MiniWaveformDots({required this.active});

  final bool active;

  @override
  Widget build(BuildContext context) {
    const heights = <double>[4, 8, 11, 6, 4];
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        for (int i = 0; i < heights.length; i++) ...[
          Container(
            width: 2.5,
            height: active ? (heights[i] + (i.isEven ? 2 : -1)) : heights[i],
            decoration: BoxDecoration(
              color: active ? HealthOsTokens.lav700 : HealthOsTokens.plum900,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          if (i < heights.length - 1) const SizedBox(width: 2.5),
        ],
      ],
    );
  }
}

class _RoutingAccordionCard extends StatelessWidget {
  const _RoutingAccordionCard({
    required this.ticket,
    required this.strings,
    required this.departmentName,
    required this.locationSummary,
    required this.slaShort,
    required this.photoItems,
    required this.isExpanded,
    required this.isSubmitting,
    required this.onToggle,
    required this.onCopyId,
    required this.onAddPhoto,
    required this.onOpenPhoto,
  });

  final GrievanceTicket ticket;
  final AppStrings strings;
  final String departmentName;
  final String locationSummary;
  final String slaShort;
  final List<_PhotoEntry> photoItems;
  final bool isExpanded;
  final bool isSubmitting;
  final VoidCallback onToggle;
  final VoidCallback onCopyId;
  final VoidCallback? onAddPhoto;
  final ValueChanged<_PhotoEntry> onOpenPhoto;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: HealthOsTokens.bgSurface,
        borderRadius: BorderRadius.circular(
          isExpanded ? AppRadius.lg : AppRadius.md,
        ),
        border: Border.all(color: HealthOsTokens.borderHairline),
        boxShadow: AppShadows.shadow1,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Material(
            color: Colors.transparent,
            borderRadius: BorderRadius.circular(
              isExpanded ? AppRadius.lg : AppRadius.md,
            ),
            child: InkWell(
              onTap: onToggle,
              borderRadius: BorderRadius.circular(
                isExpanded ? AppRadius.lg : AppRadius.md,
              ),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s16,
                  vertical: 11,
                ),
                child: Row(
                  children: [
                    const Icon(
                      LucideIcons.barChart2,
                      size: 16,
                      color: HealthOsTokens.amber700,
                    ),
                    const SizedBox(width: AppSpacing.s8),
                    Expanded(
                      child: RichText(
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        text: TextSpan(
                          style: context.appText.bodySmall?.copyWith(
                            fontSize: 13,
                            color: HealthOsTokens.ink600,
                          ),
                          children: [
                            TextSpan(
                              text: departmentName,
                              style: const TextStyle(
                                fontWeight: FontWeight.w600,
                                color: HealthOsTokens.ink900,
                              ),
                            ),
                            TextSpan(text: ' · $locationSummary'),
                            if (photoItems.isNotEmpty)
                              TextSpan(
                                text: ' · ${photoItems.length} photo(s)',
                              ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.s8),
                    Icon(
                      isExpanded
                          ? LucideIcons.chevronUp
                          : LucideIcons.chevronDown,
                      size: 16,
                      color: HealthOsTokens.ink500,
                    ),
                  ],
                ),
              ),
            ),
          ),
          AnimatedCrossFade(
            firstChild: const SizedBox.shrink(),
            secondChild: Padding(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.s16,
                0,
                AppSpacing.s16,
                AppSpacing.s16,
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Divider(
                    color: HealthOsTokens.borderHairline,
                    indent: 0,
                    endIndent: 0,
                    height: 16,
                  ),
                  Row(
                    children: [
                      Expanded(
                        child: _ParamCell(
                          label: strings.categoryField,
                          value: ticket.category,
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s12),
                      Expanded(
                        child: _ParamCell(
                          label: strings.subcategoryField,
                          value: ticket.subcategory.trim().isNotEmpty
                              ? ticket.subcategory
                              : '—',
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.s12),
                  Row(
                    children: [
                      Expanded(
                        child: _ParamCell(
                          label: strings.talukaField,
                          value: ticket.broadLocationTaluka.trim().isNotEmpty
                              ? ticket.broadLocationTaluka
                              : '—',
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s12),
                      Expanded(
                        child: _ParamCell(
                          label: strings.localityField,
                          value: ticket.broadLocationLocality.trim().isNotEmpty
                              ? ticket.broadLocationLocality
                              : (ticket.location.trim().isNotEmpty
                                  ? ticket.location
                                  : '—'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.s12),
                  Row(
                    children: [
                      Expanded(
                        child: _ParamCell(
                          label: strings.grievanceIdField,
                          value: ticket.ticketId,
                          onTap: onCopyId,
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s12),
                      Expanded(
                        child: _ParamCell(
                          label: strings.slaDeadlineLabel,
                          value: slaShort,
                        ),
                      ),
                    ],
                  ),
                  if (photoItems.isNotEmpty || onAddPhoto != null) ...[
                    const SizedBox(height: AppSpacing.s16),
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            strings.evidencePhotosTitle,
                            style: context.appText.titleSmall?.copyWith(
                              color: HealthOsTokens.ink900,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                        if (onAddPhoto != null)
                          TextButton.icon(
                            onPressed: isSubmitting ? null : onAddPhoto,
                            icon: const Icon(
                              LucideIcons.plus,
                              size: 14,
                              color: HealthOsTokens.lav700,
                            ),
                            label: Text(
                              strings.addPhotoLabel,
                              style: context.appText.labelMedium?.copyWith(
                                color: HealthOsTokens.lav700,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                      ],
                    ),
                    if (photoItems.isNotEmpty) ...[
                      const SizedBox(height: AppSpacing.s8),
                      SizedBox(
                        height: 120,
                        child: ListView.separated(
                          scrollDirection: Axis.horizontal,
                          itemCount: photoItems.length,
                          separatorBuilder: (_, __) =>
                              const SizedBox(width: AppSpacing.s12),
                          itemBuilder: (ctx, i) {
                            final p = photoItems[i];
                            return GestureDetector(
                              onTap: () => onOpenPhoto(p),
                              child: SizedBox(
                                width: 132,
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Expanded(
                                      child: ClipRRect(
                                        borderRadius: BorderRadius.circular(
                                          AppRadius.sm,
                                        ),
                                        child: Container(
                                          width: double.infinity,
                                          color: HealthOsTokens.bgSurfaceMuted,
                                          child: Image.network(
                                            p.url,
                                            fit: BoxFit.cover,
                                            errorBuilder: (_, __, ___) =>
                                                const Center(
                                              child: Icon(
                                                LucideIcons.image,
                                                color: HealthOsTokens.ink500,
                                              ),
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                    const SizedBox(height: 4),
                                    Text(
                                      p.label,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: context.appText.labelSmall,
                                    ),
                                  ],
                                ),
                              ),
                            );
                          },
                        ),
                      ),
                    ],
                  ],
                ],
              ),
            ),
            crossFadeState: isExpanded
                ? CrossFadeState.showSecond
                : CrossFadeState.showFirst,
            duration: AppMotion.fast,
            sizeCurve: AppMotion.easeOut,
          ),
        ],
      ),
    );
  }
}

class _ParamCell extends StatelessWidget {
  const _ParamCell({
    required this.label,
    required this.value,
    this.onTap,
  });

  final String label;
  final String value;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final child = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label.toUpperCase(),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: context.appText.labelSmall?.copyWith(
            color: HealthOsTokens.amber700,
          ),
        ),
        const SizedBox(height: 2),
        Text(
          value,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: context.appText.bodyMedium?.copyWith(
            color: HealthOsTokens.ink900,
            fontWeight: FontWeight.w500,
          ),
        ),
      ],
    );
    if (onTap != null) {
      return InkWell(onTap: onTap, child: child);
    }
    return child;
  }
}

class _UnifiedResolutionPlanCard extends StatelessWidget {
  const _UnifiedResolutionPlanCard({
    required this.ticket,
    required this.timeline,
    required this.activeStageIndex,
    required this.strings,
  });

  final GrievanceTicket ticket;
  final List<TimelineEvent> timeline;
  final int activeStageIndex;
  final AppStrings strings;

  @override
  Widget build(BuildContext context) {
    final stages = <({String title, String subtitle})>[
      (
        title: strings.stageReported,
        subtitle: ticket.createdAt != null
            ? DateFormat('d MMM yyyy · HH:mm').format(ticket.createdAt!)
            : ticket.ticketId,
      ),
      (
        title: strings.stageScreened,
        subtitle: '${ticket.category}${ticket.subcategory.isNotEmpty ? ' · ${ticket.subcategory}' : ''}',
      ),
      (
        title: strings.stageAssigned,
        subtitle: ticket.department.isNotEmpty
            ? ticket.department
            : (ticket.departmentId ?? strings.departmentLabel),
      ),
      (
        title: strings.stageInProgress,
        subtitle: ticket.wasDisputed
            ? strings.ticketReopenedBanner
            : '${ticket.slaDays}d SLA',
      ),
      (
        title: strings.stageResolved,
        subtitle: (ticket.resolutionText != null &&
                ticket.resolutionText!.trim().isNotEmpty)
            ? ticket.resolutionText!.trim()
            : strings.resolutionCheckTitle,
      ),
      (
        title: strings.stageClosed,
        subtitle: ticket.closedAt != null
            ? DateFormat('d MMM yyyy').format(ticket.closedAt!)
            : strings.resolutionConfirmedBanner,
      ),
    ];

    return HealthOsCard(
      padding: const EdgeInsets.all(AppSpacing.s20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  strings.statusStepperTitle,
                  style: context.appText.headlineSmall?.copyWith(
                    fontSize: 20,
                    fontWeight: FontWeight.w500,
                    color: HealthOsTokens.ink900,
                  ),
                ),
              ),
              HealthOsChip(
                label: strings.stepsCountLabel(stages.length),
                variant: HealthOsChipVariant.statusLavender,
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.s16),
          for (int i = 0; i < stages.length; i++)
            _VerticalStepItem(
              stepNumber: i + 1,
              isCompleted: i < activeStageIndex || ticket.isClosed,
              isCurrent: i == activeStageIndex && !ticket.isClosed,
              isLast: i == stages.length - 1,
              overline: i < activeStageIndex || ticket.isClosed
                  ? strings.completedStageLabel.toUpperCase()
                  : (i == activeStageIndex
                      ? strings.currentStageLabel.toUpperCase()
                      : strings.upcomingStageLabel.toUpperCase()),
              title: stages[i].title,
              description: stages[i].subtitle,
            ),
          const SizedBox(height: AppSpacing.s8),
          const Divider(
            color: HealthOsTokens.borderHairline,
            indent: 0,
            endIndent: 0,
            height: 24,
          ),
          Row(
            children: [
              Expanded(
                child: Text(
                  strings.auditTimelineTitle,
                  style: context.appText.titleMedium?.copyWith(
                    fontWeight: FontWeight.w600,
                    color: HealthOsTokens.ink900,
                  ),
                ),
              ),
              if (timeline.isNotEmpty)
                HealthOsChip(
                  label: strings.stepsCountLabel(timeline.length),
                  variant: HealthOsChipVariant.statusLavender,
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.s12),
          if (timeline.isEmpty)
            Text(
              strings.aiSummaryUnverified,
              style: context.appText.bodySmall,
            )
          else
            for (int i = 0; i < timeline.length; i++)
              _TimelineStepRow(
                stepNumber: i + 1,
                isLast: i == timeline.length - 1,
                event: timeline[i],
                strings: strings,
              ),
        ],
      ),
    );
  }
}

class _VerticalStepItem extends StatelessWidget {
  const _VerticalStepItem({
    required this.stepNumber,
    required this.isCompleted,
    required this.isCurrent,
    required this.isLast,
    required this.overline,
    required this.title,
    required this.description,
  });

  final int stepNumber;
  final bool isCompleted;
  final bool isCurrent;
  final bool isLast;
  final String overline;
  final String title;
  final String description;

  @override
  Widget build(BuildContext context) {
    final badgeBg = isCompleted
        ? HealthOsTokens.lav400
        : (isCurrent ? HealthOsTokens.amber100 : HealthOsTokens.bgSurfaceMuted);
    final badgeFg = isCompleted
        ? HealthOsTokens.ink900
        : (isCurrent ? HealthOsTokens.amber700 : HealthOsTokens.ink500);

    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            width: 28,
            child: Column(
              children: [
                Container(
                  width: 28,
                  height: 28,
                  decoration: BoxDecoration(
                    color: badgeBg,
                    shape: BoxShape.circle,
                  ),
                  child: Center(
                    child: isCompleted
                        ? const Icon(
                            LucideIcons.check,
                            size: 14,
                            color: HealthOsTokens.ink900,
                          )
                        : Text(
                            '$stepNumber',
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: badgeFg,
                              fontFeatures: const [
                                FontFeature.tabularFigures(),
                              ],
                            ),
                          ),
                  ),
                ),
                if (!isLast)
                  Expanded(
                    child: Container(
                      width: 1,
                      margin: const EdgeInsets.symmetric(vertical: 4),
                      color: HealthOsTokens.borderHairline,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.s12),
          Expanded(
            child: Padding(
              padding: EdgeInsets.only(bottom: isLast ? 4 : AppSpacing.s16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    overline,
                    style: context.appText.labelSmall?.copyWith(
                      color: isCurrent
                          ? HealthOsTokens.lav700
                          : HealthOsTokens.amber700,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    title,
                    style: context.appText.titleMedium?.copyWith(
                      fontWeight: FontWeight.w600,
                      color: HealthOsTokens.ink900,
                    ),
                  ),
                  const SizedBox(height: 2),
                  TranslatedText(
                    description,
                    style: context.appText.bodyMedium?.copyWith(
                      color: HealthOsTokens.ink600,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _TimelineStepRow extends StatelessWidget {
  const _TimelineStepRow({
    required this.stepNumber,
    required this.isLast,
    required this.event,
    required this.strings,
  });

  final int stepNumber;
  final bool isLast;
  final TimelineEvent event;
  final AppStrings strings;

  @override
  Widget build(BuildContext context) {
    final tsLabel = event.timestamp != null
        ? DateFormat('d MMM · HH:mm').format(event.timestamp!)
        : null;

    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            width: 28,
            child: Column(
              children: [
                Container(
                  width: 28,
                  height: 28,
                  decoration: const BoxDecoration(
                    color: HealthOsTokens.amber100,
                    shape: BoxShape.circle,
                  ),
                  child: Center(
                    child: Text(
                      '$stepNumber',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: HealthOsTokens.amber700,
                        fontFeatures: [FontFeature.tabularFigures()],
                      ),
                    ),
                  ),
                ),
                if (!isLast)
                  Expanded(
                    child: Container(
                      width: 1,
                      margin: const EdgeInsets.symmetric(vertical: 4),
                      color: HealthOsTokens.borderHairline,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.s12),
          Expanded(
            child: Padding(
              padding: EdgeInsets.only(bottom: isLast ? 0 : AppSpacing.s16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.s8,
                    runSpacing: AppSpacing.s4,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      ActorBadge(actor: event.actor, strings: strings),
                      if (tsLabel != null)
                        Text(
                          tsLabel,
                          style: context.appText.bodySmall?.copyWith(
                            color: HealthOsTokens.ink500,
                            fontFeatures: const [FontFeature.tabularFigures()],
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.s4),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          event.eventType,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: context.appText.titleMedium?.copyWith(
                            fontWeight: FontWeight.w600,
                            color: HealthOsTokens.ink900,
                          ),
                        ),
                      ),
                      if (event.isAiSystem && event.confidence != null)
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 8,
                            vertical: 2,
                          ),
                          decoration: BoxDecoration(
                            color: HealthOsTokens.lav100,
                            borderRadius: BorderRadius.circular(AppRadius.full),
                          ),
                          child: Text(
                            event.confidence!.toStringAsFixed(2),
                            style: context.appText.labelMedium?.copyWith(
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                              color: HealthOsTokens.lav700,
                              fontFeatures: const [
                                FontFeature.tabularFigures(),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                  if (event.isAiSystem &&
                      (event.model != null || event.ruleApplied != null)) ...[
                    const SizedBox(height: 2),
                    Text(
                      [
                        if (event.model != null && event.model!.isNotEmpty)
                          'Model: ${event.model}',
                        if (event.ruleApplied != null &&
                            event.ruleApplied!.isNotEmpty)
                          'Rule: ${event.ruleApplied}',
                      ].join(' · '),
                      style: context.appText.bodySmall?.copyWith(
                        color: HealthOsTokens.ink500,
                      ),
                    ),
                  ],
                  if (event.reasoning.trim().isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.s4),
                    TranslatedText(
                      event.reasoning,
                      style: context.appText.bodyMedium?.copyWith(
                        color: HealthOsTokens.ink600,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _StickyBottomCtaBar extends StatelessWidget {
  const _StickyBottomCtaBar({
    required this.ticket,
    required this.strings,
    required this.isSubmitting,
    required this.onConfirmResolution,
    required this.onDisputeResolution,
    required this.onAskAi,
    required this.onAddPhoto,
  });

  final GrievanceTicket ticket;
  final AppStrings strings;
  final bool isSubmitting;
  final VoidCallback onConfirmResolution;
  final VoidCallback onDisputeResolution;
  final VoidCallback onAskAi;
  final VoidCallback onAddPhoto;

  @override
  Widget build(BuildContext context) {
    final canActOnResolution = ticket.isResolvedStage ||
        ticket.normalizedStatus == 'closed_auto' ||
        ticket.normalizedStatus == 'resolved_pending_citizen';
    final safeBottom = MediaQuery.paddingOf(context).bottom;

    return Container(
      decoration: const BoxDecoration(
        color: HealthOsTokens.bgScreen,
        border: Border(
          top: BorderSide(color: HealthOsTokens.borderHairline, width: 1),
        ),
      ),
      padding: EdgeInsets.fromLTRB(
        AppSpacing.s16,
        AppSpacing.s12,
        AppSpacing.s16,
        AppSpacing.s12 + safeBottom,
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            maxWidth: AppSpacing.maxMobileWidth,
          ),
          child: Row(
            children: [
              if (canActOnResolution && !ticket.isClosed) ...[
                Expanded(
                  flex: 10,
                  child: SecondaryButton(
                    label: strings.disputeResolutionButton,
                    onPressed: isSubmitting ? null : onDisputeResolution,
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Expanded(
                  flex: 11,
                  child: PrimaryButton(
                    label: strings.confirmResolutionButton,
                    leadingIcon: LucideIcons.checkCircle2,
                    isLoading: isSubmitting,
                    onPressed: onConfirmResolution,
                  ),
                ),
              ] else ...[
                Expanded(
                  flex: 9,
                  child: SecondaryButton(
                    label: strings.askAiLabel,
                    leadingWidget: const Voice2FixLogoMark(size: 22),
                    onPressed: isSubmitting ? null : onAskAi,
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Expanded(
                  flex: 12,
                  child: ticket.isClosed
                      ? PrimaryButton(
                          label: strings.disputeResolutionButton,
                          leadingIcon: LucideIcons.rotateCcw,
                          onPressed:
                              isSubmitting ? null : onDisputeResolution,
                        )
                      : PrimaryButton(
                          label: strings.addPhotoLabel,
                          leadingIcon: LucideIcons.camera,
                          isLoading: isSubmitting,
                          onPressed: onAddPhoto,
                        ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _PhotoEntry {
  const _PhotoEntry({required this.label, required this.url, this.aiNote});
  final String label;
  final String url;
  final String? aiNote;
}

class _DisputeModalSheet extends ConsumerStatefulWidget {
  const _DisputeModalSheet({
    required this.ticketId,
    required this.imagePicker,
  });

  final String ticketId;
  final ImagePicker imagePicker;

  @override
  ConsumerState<_DisputeModalSheet> createState() => _DisputeModalSheetState();
}

class _DisputeModalSheetState extends ConsumerState<_DisputeModalSheet> {
  final TextEditingController _reasonController = TextEditingController();
  Uint8List? _selectedPhotoBytes;
  String? _selectedPhotoName;
  String? _localErr;
  bool _submitting = false;

  @override
  void dispose() {
    _reasonController.dispose();
    super.dispose();
  }

  Future<void> _pickCounterPhoto() async {
    try {
      final picked = await widget.imagePicker.pickImage(
        source: ImageSource.gallery,
        imageQuality: 80,
      );
      if (picked != null) {
        final bytes = await picked.readAsBytes();
        if (!mounted) return;
        setState(() {
          _selectedPhotoBytes = bytes;
          _selectedPhotoName = picked.name;
        });
      }
    } catch (_) {
      // Safe fallback if picker unavailable on platform/test.
    }
  }

  Future<void> _submitDispute() async {
    final strings = ref.read(stringsProvider);
    final reason = _reasonController.text.trim();
    if (reason.length < 3) {
      setState(() => _localErr = strings.disputeReasonHint);
      return;
    }

    setState(() {
      _submitting = true;
      _localErr = null;
    });

    try {
      final api = ref.read(apiClientProvider);
      final dispRes = await api.post<dynamic>(
        '/api/grievances/${widget.ticketId}/dispute',
        data: <String, dynamic>{'reason': reason},
      );
      if (dispRes.data is Map<String, dynamic> &&
          (dispRes.data as Map<String, dynamic>)['ticket']
              is Map<String, dynamic>) {
        final updated = GrievanceTicket.fromJson(
          (dispRes.data as Map<String, dynamic>)['ticket']
              as Map<String, dynamic>,
        );
        ref.read(dashboardProvider.notifier).upsertTicket(updated);
      }
      // Evidence goes up after the dispute: closed tickets refuse attachments until reopened.
      if (_selectedPhotoBytes != null) {
        try {
          await api.uploadMultipart<dynamic>(
            '/api/grievances/${widget.ticketId}/attachments',
            files: <MultipartFileEntry>[
              MultipartFileEntry(
                fieldName: 'file',
                filename: _selectedPhotoName ?? 'dispute.jpg',
                bytes: _selectedPhotoBytes,
              ),
            ],
          );
        } catch (_) {
          // The dispute is already recorded; the photo can be added from the complaint screen.
          if (mounted) {
            ScaffoldMessenger.maybeOf(context)?.showSnackBar(
              const SnackBar(content: Text('Dispute sent. The photo could not be uploaded, please add it again.')),
            );
          }
        }
      }
      if (mounted) Navigator.of(context).pop(true);
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _submitting = false;
          _localErr = e.message;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _submitting = false;
          _localErr = strings.errUnexpected;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = ref.watch(stringsProvider);

    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          AppSpacing.s20,
          AppSpacing.s16,
          AppSpacing.s20,
          MediaQuery.viewInsetsOf(context).bottom + AppSpacing.s20,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              strings.disputeModalTitle,
              style: context.appText.headlineMedium,
            ),
            const SizedBox(height: AppSpacing.s4),
            Text(
              strings.disputeModalSubtitle,
              style: context.appText.bodySmall,
            ),
            const SizedBox(height: AppSpacing.s16),
            if (_localErr != null) ...[
              FeedbackBanner(
                message: _localErr!,
                type: FeedbackBannerType.error,
              ),
              const SizedBox(height: AppSpacing.s12),
            ],
            AppTextField(
              label: strings.disputeReasonLabel,
              hintText: strings.disputeReasonHint,
              controller: _reasonController,
              maxLines: 3,
            ),
            const SizedBox(height: AppSpacing.s12),
            SecondaryButton(
              label: _selectedPhotoName ?? strings.attachPhotoTooltip,
              leadingIcon: LucideIcons.camera,
              onPressed: _submitting ? null : _pickCounterPhoto,
            ),
            const SizedBox(height: AppSpacing.s16),
            FilledButton.icon(
              style: FilledButton.styleFrom(
                backgroundColor: colors.danger,
                foregroundColor: Colors.white,
                minimumSize: const Size.fromHeight(AppSpacing.s48),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(AppRadius.button),
                ),
              ),
              onPressed: _submitting ? null : _submitDispute,
              icon: const Icon(LucideIcons.rotateCcw, size: 18),
              label: Text(strings.disputeSubmitButton),
            ),
          ],
        ),
      ),
    );
  }
}
