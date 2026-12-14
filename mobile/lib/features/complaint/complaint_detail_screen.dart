import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/config/api_config.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/network/api_client.dart';
import '../../core/notifications/notification_service.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import '../auth/auth_provider.dart';
import '../dashboard/dashboard_models.dart';
import '../dashboard/dashboard_provider.dart';

/// Grievance Detail screen (`/complaint/:id`):
/// Status stepper, evidence & after-work photos carousel,
/// Audit Timeline (`AI_SYSTEM` vs `HUMAN`/`DEPARTMENT`),
/// Confirm Resolution & Dispute/Reopen modal.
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
  List<TimelineEvent> _timeline = const <TimelineEvent>[];
  bool _isLoading = true;
  bool _isSubmittingAction = false;
  String? _errorMessage;
  String? _actionBanner;
  FeedbackBannerType _actionType = FeedbackBannerType.success;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _loadAll();
    });
  }

  Future<void> _loadAll() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    final api = ref.read(apiClientProvider);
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
    });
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

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final baseUrl = ref.watch(apiBaseUrlProvider);
    final ticket = _ticket;

    return HealthOsScreenBackground(
      accent: AppScreenAccent.lavender,
      child: Scaffold(
        backgroundColor: Colors.transparent,
        appBar: AppBar(
          backgroundColor: Colors.transparent,
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                strings.complaintDetailsTitle,
                style: context.appText.titleLarge?.copyWith(
                  color: HealthOsTokens.plum900,
                ),
              ),
              Text(
                widget.ticketId,
                style: context.appText.labelSmall?.copyWith(
                  color: HealthOsTokens.lav700,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ),
          actions: const [
            HeaderLanguagePill(),
            SizedBox(width: AppSpacing.s12),
          ],
        ),
        body: RefreshIndicator(
          color: HealthOsTokens.lav700,
          onRefresh: _loadAll,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.s20,
              AppSpacing.s8,
              AppSpacing.s20,
              AppSpacing.s32,
            ),
            children: [
              Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(
                    maxWidth: AppSpacing.maxMobileWidth,
                  ),
                  child: _buildBody(context, strings, baseUrl, ticket),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildBody(
    BuildContext context,
    AppStrings strings,
    String baseUrl,
    GrievanceTicket? ticket,
  ) {
    final colors = context.appColors;

    if (_isLoading && ticket == null) {
      return const ListSkeleton(count: 4);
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

    final canActOnResolution = ticket.isResolvedStage ||
        ticket.normalizedStatus == 'closed_auto' ||
        ticket.normalizedStatus == 'resolved_pending_citizen';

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

        // Ticket Overview Card
        Container(
          padding: const EdgeInsets.all(AppSpacing.s20),
          decoration: BoxDecoration(
            color: colors.surface,
            borderRadius: BorderRadius.circular(AppRadius.lg),
            boxShadow: AppShadows.shadow1,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Wrap(
                      spacing: AppSpacing.s8,
                      runSpacing: AppSpacing.s4,
                      children: [
                        StatusChip.fromStatus(ticket.status, strings),
                        StatusChip.fromStatus(ticket.urgency, strings),
                      ],
                    ),
                  ),
                  if (ticket.slaDeadline != null)
                    Text(
                      'SLA ${ticket.slaDeadline!.day}/${ticket.slaDeadline!.month}',
                      style: context.appText.labelSmall?.copyWith(
                        color: colors.textSecondary,
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.s12),
              TranslatedText(
                ticket.displayTitle,
                style: context.appText.titleLarge,
              ),
              if (ticket.description.trim().isNotEmpty &&
                  ticket.description.trim() != ticket.displayTitle) ...[
                const SizedBox(height: AppSpacing.s8),
                TranslatedText(
                  ticket.description,
                  style: context.appText.bodyMedium,
                ),
              ],
              const SizedBox(height: AppSpacing.s12),
              _DetailMetaRow(
                icon: LucideIcons.building2,
                label: strings.departmentLabel,
                value: ticket.department.isNotEmpty
                    ? ticket.department
                    : (ticket.departmentId ?? '—'),
              ),
              if (ticket.location.trim().isNotEmpty) ...[
                const SizedBox(height: AppSpacing.s4),
                _DetailMetaRow(
                  icon: LucideIcons.mapPin,
                  label: strings.locationField,
                  value: ticket.location,
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s16),

        // Status Stepper
        _StatusStepperCard(ticket: ticket, strings: strings),
        const SizedBox(height: AppSpacing.s16),

        // Confirm or Dispute Resolution Gate
        if (canActOnResolution || ticket.isClosed) ...[
          Container(
            padding: const EdgeInsets.all(AppSpacing.s20),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              boxShadow: AppShadows.shadow1,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  strings.resolutionCheckTitle,
                  style: context.appText.titleLarge,
                ),
                if (ticket.resolutionText != null &&
                    ticket.resolutionText!.trim().isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.s8),
                  TranslatedText(
                    ticket.resolutionText!,
                    style: context.appText.bodyMedium,
                  ),
                ],
                const SizedBox(height: AppSpacing.s16),
                if (!ticket.isClosed) ...[
                  PrimaryButton(
                    label: strings.confirmResolutionButton,
                    leadingIcon: LucideIcons.checkCircle2,
                    isLoading: _isSubmittingAction,
                    onPressed: _confirmResolution,
                  ),
                  const SizedBox(height: AppSpacing.s8),
                ],
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: colors.danger,
                    side: BorderSide(
                      color: colors.danger.withValues(alpha: 0.45),
                    ),
                    minimumSize: const Size.fromHeight(AppSpacing.s48),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(AppRadius.button),
                    ),
                  ),
                  onPressed: _isSubmittingAction ? null : _openDisputeModal,
                  icon: const Icon(LucideIcons.triangleAlert, size: 18),
                  label: Text(strings.disputeResolutionButton),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.s16),
        ],

        // Evidence & Work Photos Carousel
        if (photoItems.isNotEmpty || !ticket.isClosed) ...[
          Container(
            padding: const EdgeInsets.all(AppSpacing.s20),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.lg),
              boxShadow: AppShadows.shadow1,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        strings.evidencePhotosTitle,
                        style: context.appText.titleLarge,
                      ),
                    ),
                    if (!ticket.isClosed)
                      TextButton.icon(
                        onPressed:
                            _isSubmittingAction ? null : _attachAdditionalPhoto,
                        icon: Icon(
                          LucideIcons.plus,
                          size: 16,
                          color: colors.primary,
                        ),
                        label: Text(
                          strings.addPhotoLabel,
                          style: context.appText.labelSmall?.copyWith(
                            color: colors.primary,
                          ),
                        ),
                      ),
                  ],
                ),
                if (photoItems.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.s12),
                  SizedBox(
                  height: 154,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: photoItems.length,
                    separatorBuilder: (_, __) =>
                        const SizedBox(width: AppSpacing.s12),
                    itemBuilder: (ctx, i) {
                      final p = photoItems[i];
                      return SizedBox(
                        width: 170,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(
                              child: ClipRRect(
                                borderRadius:
                                    BorderRadius.circular(AppRadius.md),
                                child: Container(
                                  width: double.infinity,
                                  color: colors.surfaceAlt,
                                  child: Image.network(
                                    p.url,
                                    fit: BoxFit.cover,
                                    errorBuilder: (_, __, ___) => Center(
                                      child: Icon(
                                        LucideIcons.image,
                                        color: colors.textSecondary,
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              p.label,
                              style: context.appText.labelSmall,
                            ),
                            if (p.aiNote != null && p.aiNote!.isNotEmpty)
                              Text(
                                '${strings.aiSummaryUnverified}: ${p.aiNote}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: context.appText.bodySmall,
                              ),
                          ],
                        ),
                      );
                    },
                  ),
                ),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.s16),
        ],

        // Audit Timeline distinguishing AI_SYSTEM vs HUMAN / DEPARTMENT
        Container(
          padding: const EdgeInsets.all(AppSpacing.s20),
          decoration: BoxDecoration(
            color: colors.surface,
            borderRadius: BorderRadius.circular(AppRadius.lg),
            boxShadow: AppShadows.shadow1,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                strings.auditTimelineTitle,
                style: context.appText.titleLarge,
              ),
              const SizedBox(height: AppSpacing.s12),
              if (_timeline.isEmpty)
                Text(
                  strings.aiSummaryUnverified,
                  style: context.appText.bodySmall,
                )
              else
                ...List<Widget>.generate(_timeline.length, (idx) {
                  final ev = _timeline[idx];
                  final isLast = idx == _timeline.length - 1;
                  return Padding(
                    padding: EdgeInsets.only(
                      bottom: isLast ? 0 : AppSpacing.s16,
                    ),
                    child: _TimelineRow(
                      event: ev,
                      strings: strings,
                    ),
                  );
                }),
            ],
          ),
        ),
      ],
    );
  }
}

class _PhotoEntry {
  const _PhotoEntry({required this.label, required this.url, this.aiNote});
  final String label;
  final String url;
  final String? aiNote;
}

class _DetailMetaRow extends StatelessWidget {
  const _DetailMetaRow({
    required this.icon,
    required this.label,
    required this.value,
  });

  final IconData icon;
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Row(
      children: [
        Icon(icon, size: 15, color: colors.textSecondary),
        const SizedBox(width: AppSpacing.s8),
        Text('$label: ', style: context.appText.bodySmall),
        Expanded(
          child: Text(
            value,
            style: context.appText.bodyMedium?.copyWith(
              color: colors.textPrimary,
            ),
          ),
        ),
      ],
    );
  }
}

class _StatusStepperCard extends StatelessWidget {
  const _StatusStepperCard({
    required this.ticket,
    required this.strings,
  });

  final GrievanceTicket ticket;
  final AppStrings strings;

  int _activeIndex() {
    switch (ticket.normalizedStatus) {
      case 'received':
      case 'pending':
        return 0;
      case 'in_review':
      case 'human_review':
      case 'human_review_restricted':
        return 1;
      case 'assigned':
        return 2;
      case 'in_progress':
      case 'with_officer':
      case 'reopened':
      case 'reopened_disputed':
        return 3;
      case 'resolved':
      case 'resolution_proposed':
      case 'resolved_pending_citizen':
        return 4;
      case 'closed':
      case 'closed_auto':
        return 5;
      default:
        return 1;
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final stages = <String>[
      strings.stageReported,
      strings.stageScreened,
      strings.stageAssigned,
      strings.stageInProgress,
      strings.stageResolved,
      strings.stageClosed,
    ];
    final currentIdx = _activeIndex();

    return Container(
      padding: const EdgeInsets.all(AppSpacing.s20),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        boxShadow: AppShadows.shadow1,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(strings.statusStepperTitle, style: context.appText.titleMedium),
          const SizedBox(height: AppSpacing.s12),
          _buildStageRow(context, colors, stages, currentIdx, 0, 3),
          const SizedBox(height: AppSpacing.s12),
          _buildStageRow(context, colors, stages, currentIdx, 3, 6),
        ],
      ),
    );
  }

  Widget _buildStageRow(
    BuildContext context,
    AppColors colors,
    List<String> stages,
    int currentIdx,
    int start,
    int end,
  ) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: List<Widget>.generate(end - start, (offset) {
        final i = start + offset;
        final done = i <= currentIdx;
        final active = i == currentIdx;
        final hasPrevInRow = offset > 0;
        final hasNextInRow = offset < (end - start) - 1;

        return Expanded(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Container(
                      height: 1.5,
                      color: hasPrevInRow
                          ? (i <= currentIdx
                              ? HealthOsTokens.lav400
                              : HealthOsTokens.borderHairline)
                          : Colors.transparent,
                    ),
                  ),
                  Container(
                    width: 28,
                    height: 28,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: done
                          ? HealthOsTokens.lav400
                          : HealthOsTokens.amber100,
                    ),
                    child: Center(
                      child: done
                          ? const Icon(
                              LucideIcons.check,
                              size: 14,
                              color: HealthOsTokens.ink900,
                            )
                          : Text(
                              '${i + 1}',
                              style: context.appText.labelMedium?.copyWith(
                                fontSize: 13,
                                fontWeight: FontWeight.w600,
                                color: HealthOsTokens.amber700,
                              ),
                            ),
                    ),
                  ),
                  Expanded(
                    child: Container(
                      height: 1.5,
                      color: hasNextInRow
                          ? (i < currentIdx
                              ? HealthOsTokens.lav400
                              : HealthOsTokens.borderHairline)
                          : Colors.transparent,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 2),
                child: Text(
                  stages[i],
                  textAlign: TextAlign.center,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.bodySmall?.copyWith(
                    color: active
                        ? HealthOsTokens.plum900
                        : colors.textSecondary,
                    fontWeight: active ? FontWeight.w600 : FontWeight.w400,
                    fontSize: 11,
                    height: 1.25,
                  ),
                ),
              ),
            ],
          ),
        );
      }),
    );
  }
}

class _TimelineRow extends StatelessWidget {
  const _TimelineRow({
    required this.event,
    required this.strings,
  });

  final TimelineEvent event;
  final AppStrings strings;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s12),
      decoration: BoxDecoration(
        color: HealthOsTokens.bgSurfaceMuted,
        borderRadius: BorderRadius.circular(AppRadius.md),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              ActorBadge(actor: event.actor, strings: strings),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Text(
                  event.eventType,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.titleMedium,
                ),
              ),
              if (event.isAiSystem && event.confidence != null)
                Text(
                  event.confidence!.toStringAsFixed(2),
                  style: context.appText.labelSmall?.copyWith(
                    color: colors.primary,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
            ],
          ),
          if (event.isAiSystem &&
              (event.model != null || event.ruleApplied != null)) ...[
            const SizedBox(height: 4),
            Text(
              [
                if (event.model != null && event.model!.isNotEmpty)
                  'Model: ${event.model}',
                if (event.ruleApplied != null && event.ruleApplied!.isNotEmpty)
                  'Rule: ${event.ruleApplied}',
              ].join(' · '),
              style: context.appText.labelSmall?.copyWith(
                color: colors.textSecondary,
              ),
            ),
          ],
          if (event.reasoning.trim().isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s4),
            TranslatedText(
              event.reasoning,
              style: context.appText.bodyMedium,
            ),
          ],
        ],
      ),
    );
  }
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
      if (_selectedPhotoBytes != null) {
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
      }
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
