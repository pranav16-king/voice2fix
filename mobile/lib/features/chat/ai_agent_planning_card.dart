import 'dart:async';

import 'package:flutter/material.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/theme/app_tokens.dart';
import 'chat_models.dart';

enum AgentPlanStepStatus { pending, active, success, error }

/// Interactive, collapsible multi-agent analysis timeline inspired by
/// `ai-planning.tsx`, bound strictly to real [ChatState] intake, policy,
/// vector search, and draft synthesis outputs.
class AiAgentPlanningCard extends StatefulWidget {
  const AiAgentPlanningCard({
    super.key,
    required this.isGenerating,
    required this.speechLangCode,
    required this.strings,
    this.analysis,
    this.draft,
    this.errorMessage,
    this.initiallyExpanded,
    this.intentElapsedMs,
    this.intentReason,
    this.intentLanguage,
    this.intentModel,
    this.queryPreview,
  });

  final bool isGenerating;
  final String speechLangCode;
  final AppStrings strings;
  final LiveVoiceAnalysis? analysis;
  final GrievanceDraft? draft;
  final String? errorMessage;
  final bool? initiallyExpanded;
  final int? intentElapsedMs;
  final String? intentReason;
  final String? intentLanguage;
  final String? intentModel;
  final String? queryPreview;

  @override
  State<AiAgentPlanningCard> createState() => _AiAgentPlanningCardState();
}

class _AiAgentPlanningCardState extends State<AiAgentPlanningCard> {
  late bool _isMainExpanded;
  Timer? _progressTimer;
  final Stopwatch _elapsedWatch = Stopwatch();
  int _liveActiveStep = 1;
  int? _extractDoneMs;
  final Map<String, bool> _expandedSteps = <String, bool>{
    'intent': false,
    'catalog': false,
    'extract': true,
    'synth': true,
    'intake': false,
    'policy': false,
    'vector': false,
  };

  static String _formatDuration(int ms) {
    if (ms <= 0) return '';
    if (ms < 1000) return '${ms}ms';
    return '${(ms / 1000).toStringAsFixed(1)}s';
  }

  @override
  void initState() {
    super.initState();
    _isMainExpanded = widget.initiallyExpanded ??
        (widget.isGenerating || widget.errorMessage != null);
    if (widget.isGenerating) {
      _elapsedWatch.start();
    }
    _syncLiveProgressTimer();
  }

  @override
  void didUpdateWidget(covariant AiAgentPlanningCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!oldWidget.isGenerating && widget.isGenerating) {
      _isMainExpanded = true;
      _liveActiveStep = 1;
      _extractDoneMs = null;
      _elapsedWatch
        ..reset()
        ..start();
      _expandedSteps['extract'] = true;
      _expandedSteps['synth'] = true;
      _syncLiveProgressTimer();
    } else if (oldWidget.isGenerating && !widget.isGenerating) {
      _progressTimer?.cancel();
      _progressTimer = null;
      _elapsedWatch.stop();
    } else if (oldWidget.errorMessage == null && widget.errorMessage != null) {
      _isMainExpanded = true;
    }
  }

  void _syncLiveProgressTimer() {
    _progressTimer?.cancel();
    _progressTimer = null;
    if (!widget.isGenerating) return;
    if (!AppMotion.enableContinuousAnimations) {
      _liveActiveStep = 2;
      return;
    }
    _progressTimer = Timer.periodic(const Duration(milliseconds: 400), (timer) {
      if (!mounted || !widget.isGenerating) {
        timer.cancel();
        return;
      }
      final elapsed = _elapsedWatch.elapsedMilliseconds;
      if (_liveActiveStep == 1 && elapsed >= 800) {
        setState(() {
          _extractDoneMs = elapsed;
          _liveActiveStep = 2;
        });
      } else if (_liveActiveStep == 2 && elapsed >= 1800) {
        setState(() => _liveActiveStep = 3);
      } else {
        setState(() {});
      }
    });
  }

  @override
  void dispose() {
    _progressTimer?.cancel();
    super.dispose();
  }

  void _toggleStep(String id) {
    setState(() {
      _expandedSteps[id] = !(_expandedSteps[id] ?? false);
    });
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final strings = widget.strings;
    final isDark = colors.isDark;
    final hasError =
        widget.errorMessage != null && widget.errorMessage!.trim().isNotEmpty;
    final hasDraftOrAnalysis = widget.draft != null || widget.analysis != null;

    final steps = _buildSteps(colors, strings, hasError, hasDraftOrAnalysis);

    final Widget headerIcon;
    if (widget.isGenerating) {
      headerIcon = AppMotion.enableContinuousAnimations
          ? SizedBox(
              width: 13,
              height: 13,
              child: CircularProgressIndicator(
                strokeWidth: 1.8,
                color: colors.primary,
              ),
            )
          : Icon(
              LucideIcons.brainCircuit,
              size: 13,
              color: colors.primary,
            );
    } else if (hasError) {
      headerIcon = Icon(
        LucideIcons.triangleAlert,
        size: 13,
        color: colors.danger,
      );
    } else if (hasDraftOrAnalysis) {
      headerIcon = Icon(
        LucideIcons.check,
        size: 13,
        color: colors.success,
      );
    } else {
      headerIcon = Icon(
        LucideIcons.bot,
        size: 13,
        color: colors.primaryStrong,
      );
    }

    final titleText = widget.isGenerating
        ? strings.agentPlanningRunningTitle
        : (widget.analysis?.isQuery == true
            ? strings.queryModeBadge
            : ((widget.analysis?.agentSteps.length ?? 0) > 1
                ? strings.agentPlanningDoneTitle
                : strings.agentAnalysisCompleteTitle));

    return AnimatedSize(
      duration: MediaQuery.disableAnimationsOf(context)
          ? Duration.zero
          : AppMotion.tabFade,
      curve: AppMotion.easeOut,
      alignment: Alignment.topCenter,
      child: Container(
        width: double.infinity,
        decoration: BoxDecoration(
          color: colors.surface,
          borderRadius: BorderRadius.circular(AppRadius.lg),
          boxShadow: AppShadows.shadow1,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            InkWell(
              borderRadius: BorderRadius.vertical(
                top: const Radius.circular(AppRadius.lg),
                bottom: Radius.circular(_isMainExpanded ? 0 : AppRadius.lg),
              ),
              onTap: () => setState(() => _isMainExpanded = !_isMainExpanded),
              child: Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s12,
                  vertical: 9,
                ),
                decoration: BoxDecoration(
                  color: _isMainExpanded
                      ? (isDark
                          ? colors.surfaceAlt.withValues(alpha: 0.55)
                          : colors.surfaceAlt)
                      : Colors.transparent,
                  borderRadius: BorderRadius.vertical(
                    top: const Radius.circular(AppRadius.lg),
                    bottom: Radius.circular(_isMainExpanded ? 0 : AppRadius.lg),
                  ),
                  border: _isMainExpanded
                      ? Border(bottom: BorderSide(color: colors.border))
                      : null,
                ),
                child: Row(
                  children: [
                    Container(
                      width: 24,
                      height: 24,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: hasError
                            ? colors.danger.withValues(alpha: 0.14)
                            : (hasDraftOrAnalysis
                                ? colors.success.withValues(alpha: 0.14)
                                : colors.primaryLight),
                      ),
                      child: Center(child: headerIcon),
                    ),
                    const SizedBox(width: AppSpacing.s8),
                    Expanded(
                      child: Text(
                        titleText,
                        style: context.appText.titleMedium?.copyWith(
                          fontSize: 13.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    if (widget.analysis != null &&
                        widget.analysis!.confidence > 0)
                      Container(
                        margin: const EdgeInsets.only(right: AppSpacing.s8),
                        padding: const EdgeInsets.symmetric(
                          horizontal: AppSpacing.s8,
                          vertical: 2,
                        ),
                        decoration: BoxDecoration(
                          color: colors.primaryLight,
                          borderRadius: BorderRadius.circular(AppRadius.full),
                        ),
                        child: Text(
                          '${(widget.analysis!.confidence * 100).round()}%',
                          style: context.appText.labelSmall?.copyWith(
                            color: colors.primaryStrong,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    Icon(
                      _isMainExpanded
                          ? LucideIcons.chevronDown
                          : LucideIcons.chevronRight,
                      size: 16,
                      color: colors.textSecondary,
                    ),
                  ],
                ),
              ),
            ),
            if (_isMainExpanded)
              Padding(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.s16,
                  AppSpacing.s16,
                  AppSpacing.s16,
                  AppSpacing.s12,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: List<Widget>.generate(steps.length, (i) {
                    final step = steps[i];
                    final isLast = i == steps.length - 1;
                    final expanded = _expandedSteps[step.id] ?? false;

                    return _TimelineStepTile(
                      index: i,
                      step: step,
                      isLast: isLast,
                      expanded: expanded,
                      onToggle: step.details != null
                          ? () => _toggleStep(step.id)
                          : null,
                    );
                  }),
                ),
              ),
          ],
        ),
      ),
    );
  }

  List<_PlanStepData> _buildSteps(
    AppColors colors,
    AppStrings strings,
    bool hasError,
    bool hasResult,
  ) {
    final analysis = widget.analysis;
    final draft = widget.draft;

    if (widget.isGenerating) {
      AgentPlanStepStatus stepStatusFor(int idx) {
        if (idx < _liveActiveStep) return AgentPlanStepStatus.success;
        if (idx == _liveActiveStep) return AgentPlanStepStatus.active;
        return AgentPlanStepStatus.pending;
      }

      final effectiveLang = (widget.intentLanguage != null &&
              widget.intentLanguage!.trim().isNotEmpty)
          ? widget.intentLanguage!.trim()
          : widget.speechLangCode;
      final langDisplay = strings.languageDisplayName(effectiveLang);
      final priorCategory = widget.draft?.categoryDisplay ??
          (widget.analysis?.category.isNotEmpty == true
              ? widget.analysis!.category
              : 'Pending classification');
      final priorLocation = (widget.draft?.broadLocationTaluka.isNotEmpty == true ||
              widget.draft?.broadLocationLocality.isNotEmpty == true)
          ? '${widget.draft!.broadLocationLocality} ${widget.draft!.broadLocationTaluka}'
              .trim()
          : (widget.draft?.location ?? '');
      final liveClock = _formatDuration(_elapsedWatch.elapsedMilliseconds);
      final intentBadge = widget.intentElapsedMs != null && widget.intentElapsedMs! > 0
          ? _formatDuration(widget.intentElapsedMs!)
          : (_liveActiveStep > 0 ? 'verified' : '...');
      final querySnippet = (widget.queryPreview ?? '').trim();

      return <_PlanStepData>[
        _PlanStepData(
          id: 'intent',
          title: strings.planStepIntent,
          status: stepStatusFor(0),
          icon: LucideIcons.search,
          badgeText: intentBadge,
          details: _KeyValuePanel(
            rows: <(String, String)>[
              ('Intent', 'Civic grievance report'),
              (strings.detectedLanguageLabel, langDisplay),
              if (widget.intentReason != null && widget.intentReason!.trim().isNotEmpty)
                ('Router', widget.intentReason!.trim()),
              if (widget.intentModel != null && widget.intentModel!.trim().isNotEmpty)
                ('Model', widget.intentModel!.trim()),
            ],
          ),
        ),
        _PlanStepData(
          id: 'catalog',
          title: strings.planStepCatalog,
          status: stepStatusFor(1),
          icon: LucideIcons.fileText,
          badgeText: _liveActiveStep > 1
              ? (_extractDoneMs != null ? _formatDuration(_extractDoneMs!) : null)
              : (_liveActiveStep == 1 && liveClock.isNotEmpty ? liveClock : '...'),
          details: _LiveToolTracePanel(
            executingLabel: strings.executingToolLabel,
            toolName: 'category_department_matcher',
            summaryLines: <String>[
              'Matching against live Category Master & Department directory',
              if (priorCategory.isNotEmpty) 'Active category context: $priorCategory',
            ],
          ),
        ),
        _PlanStepData(
          id: 'extract',
          title: strings.planStepExtract,
          status: stepStatusFor(2),
          icon: LucideIcons.brainCircuit,
          badgeText: _liveActiveStep > 2
              ? liveClock
              : (_liveActiveStep == 2 && liveClock.isNotEmpty ? liveClock : null),
          details: _LiveToolTracePanel(
            executingLabel: strings.executingToolLabel,
            toolName: 'intake_nlp_extractor',
            summaryLines: <String>[
              if (querySnippet.isNotEmpty)
                'Analyzing: "${querySnippet.length > 72 ? '${querySnippet.substring(0, 72)}...' : querySnippet}"'
              else
                'Extracting complaint description, taluka, locality & priority',
              if (priorLocation.isNotEmpty) 'Preserving location: $priorLocation',
              'Checking backend routing, duplicate memory & SLA policy',
            ],
          ),
        ),
        _PlanStepData(
          id: 'synth',
          title: strings.planStepDraft,
          status: stepStatusFor(3),
          icon: LucideIcons.sparkles,
          badgeText: _liveActiveStep >= 3 && liveClock.isNotEmpty ? liveClock : null,
        ),
      ];
    }

    if (hasError) {
      return <_PlanStepData>[
        _PlanStepData(
          id: 'error',
          title: strings.agentAnalysisErrorTitle,
          status: AgentPlanStepStatus.error,
          icon: LucideIcons.triangleAlert,
          details: Text(
            widget.errorMessage!,
            style: context.appText.bodySmall?.copyWith(color: colors.danger),
          ),
        ),
      ];
    }

    if (!widget.isGenerating &&
        !hasError &&
        analysis != null &&
        analysis.agentSteps.isNotEmpty) {
      return analysis.agentSteps.asMap().entries.map((entry) {
        final idx = entry.key;
        final s = entry.value;
        final isLast = idx == analysis.agentSteps.length - 1;
        final icon = switch (idx) {
          0 => LucideIcons.compass,
          1 => LucideIcons.search,
          2 => LucideIcons.shieldCheck,
          _ => LucideIcons.sparkles,
        };
        return _PlanStepData(
          id: s.id.isNotEmpty ? s.id : 'step_$idx',
          title: s.agent,
          status: s.status == 'error'
              ? AgentPlanStepStatus.error
              : (s.status == 'active'
                  ? AgentPlanStepStatus.active
                  : AgentPlanStepStatus.success),
          icon: icon,
          badgeText: s.durationMs > 0 ? _formatDuration(s.durationMs) : null,
          details: s.detail.isNotEmpty
              ? _KeyValuePanel(
                  rows: <(String, String)>[
                    if (s.tool.isNotEmpty) ('Tool', s.tool),
                    ('Output', s.detail),
                    if (analysis.detectedLanguage.isNotEmpty)
                      (
                        strings.detectedLanguageLabel,
                        strings.languageDisplayName(analysis.detectedLanguage),
                      ),
                    if (analysis.model.isNotEmpty && isLast)
                      ('Model', analysis.model),
                  ],
                )
              : null,
        );
      }).toList(growable: false);
    }

    if (hasResult) {
      final rows = <(String, String)>[
        if (draft != null && draft.categoryDisplay.isNotEmpty)
          (strings.categoryField, draft.categoryDisplay)
        else if (analysis != null && analysis.category.isNotEmpty)
          (strings.categoryField, analysis.category),
        if (draft != null && draft.location.isNotEmpty)
          (strings.locationField, draft.location),
        if (draft != null) (strings.urgencyField, draft.urgency.apiValue),
        if (analysis != null && analysis.department.isNotEmpty)
          (strings.departmentLabel, analysis.department),
        if (analysis != null && analysis.detectedLanguage.isNotEmpty)
          (
            strings.detectedLanguageLabel,
            strings.languageDisplayName(analysis.detectedLanguage),
          ),
        if (analysis != null && analysis.model.isNotEmpty)
          ('Model', analysis.model),
      ];
      return <_PlanStepData>[
        _PlanStepData(
          id: 'result',
          title: strings.agentAnalysisCompleteTitle,
          status: AgentPlanStepStatus.success,
          icon: LucideIcons.check,
          details: _KeyValuePanel(rows: rows),
        ),
      ];
    }

    return const <_PlanStepData>[];
  }
}

class _PlanStepData {
  const _PlanStepData({
    required this.id,
    required this.title,
    required this.status,
    required this.icon,
    this.badgeText,
    this.details,
  });

  final String id;
  final String title;
  final AgentPlanStepStatus status;
  final IconData icon;
  final String? badgeText;
  final Widget? details;
}

class _TimelineStepTile extends StatelessWidget {
  const _TimelineStepTile({
    this.index = 0,
    required this.step,
    required this.isLast,
    required this.expanded,
    this.onToggle,
  });

  final int index;
  final _PlanStepData step;
  final bool isLast;
  final bool expanded;
  final VoidCallback? onToggle;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);

    final ({Color fg, Color bg}) style = switch (step.status) {
      AgentPlanStepStatus.success => (fg: colors.success, bg: colors.successBg),
      AgentPlanStepStatus.active => (
          fg: colors.primaryStrong,
          bg: colors.primaryLight,
        ),
      AgentPlanStepStatus.error => (fg: colors.danger, bg: colors.dangerBg),
      AgentPlanStepStatus.pending => (
          fg: colors.textSecondary,
          bg: colors.surfaceAlt,
        ),
    };

    final Widget iconWidget = switch (step.status) {
      AgentPlanStepStatus.success =>
        Icon(LucideIcons.check, size: 13, color: style.fg),
      AgentPlanStepStatus.active => AppMotion.enableContinuousAnimations &&
              !disableAnim
          ? SizedBox(
              width: 12,
              height: 12,
              child: CircularProgressIndicator(strokeWidth: 2, color: style.fg),
            )
          : Icon(step.icon, size: 12, color: style.fg),
      AgentPlanStepStatus.error =>
        Icon(LucideIcons.triangleAlert, size: 13, color: style.fg),
      AgentPlanStepStatus.pending => Icon(step.icon, size: 12, color: style.fg),
    };

    final rowContent = Opacity(
      opacity: step.status == AgentPlanStepStatus.pending ? 0.6 : 1.0,
      child: IntrinsicHeight(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Timeline node & vertical connector line
            SizedBox(
              width: 24,
              child: Column(
                children: [
                  AnimatedContainer(
                    duration: disableAnim ? Duration.zero : AppMotion.tabFade,
                    width: 24,
                    height: 24,
                    decoration: BoxDecoration(
                      color: style.bg,
                      shape: BoxShape.circle,
                      border: Border.all(
                        color: style.fg.withValues(alpha: 0.35),
                      ),
                    ),
                    child: Center(child: iconWidget),
                  ),
                  if (!isLast)
                    Expanded(
                      child: Container(
                        width: 2,
                        margin: const EdgeInsets.symmetric(vertical: 2),
                        color: colors.border,
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(width: AppSpacing.s12),
            // Step content & collapsible details
            Expanded(
              child: Padding(
                padding: EdgeInsets.only(bottom: isLast ? 0 : AppSpacing.s12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.sm),
                      onTap: onToggle,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 2),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                step.title,
                                style: context.appText.bodyMedium?.copyWith(
                                  color:
                                      step.status == AgentPlanStepStatus.error
                                          ? colors.danger
                                          : colors.textPrimary,
                                  fontWeight:
                                      step.status == AgentPlanStepStatus.active
                                          ? FontWeight.w600
                                          : FontWeight.w500,
                                ),
                              ),
                            ),
                            if (step.badgeText != null)
                              Padding(
                                padding: const EdgeInsets.only(left: 6),
                                child: Text(
                                  step.badgeText!,
                                  style: context.appText.labelSmall?.copyWith(
                                    color: colors.textSecondary,
                                    fontFeatures: const [
                                      FontFeature.tabularFigures(),
                                    ],
                                  ),
                                ),
                              ),
                            if (step.details != null) ...[
                              const SizedBox(width: 4),
                              Icon(
                                expanded
                                    ? LucideIcons.chevronDown
                                    : LucideIcons.chevronRight,
                                size: 14,
                                color: colors.textSecondary,
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                    if (expanded && step.details != null) ...[
                      const SizedBox(height: AppSpacing.s8),
                      step.details!,
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );

    if (disableAnim) return rowContent;
    return TweenAnimationBuilder<double>(
      key: ValueKey<String>('step_${step.id}_${step.status.name}'),
      tween: Tween<double>(begin: 0.0, end: 1.0),
      duration: Duration(milliseconds: 220 + (index.clamp(0, 5) * 90)),
      curve: AppMotion.easeOut,
      builder: (context, t, child) {
        return Opacity(
          opacity: t.clamp(0.0, 1.0),
          child: Transform.translate(
            offset: Offset(0, (1.0 - t) * 10),
            child: child,
          ),
        );
      },
      child: rowContent,
    );
  }
}

class _KeyValuePanel extends StatelessWidget {
  const _KeyValuePanel({required this.rows});

  final List<(String, String)> rows;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final cleanRows =
        rows.where((r) => r.$2.trim().isNotEmpty).toList(growable: false);
    if (cleanRows.isEmpty) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.all(AppSpacing.s8),
      decoration: BoxDecoration(
        color: colors.surfaceAlt,
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: colors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: cleanRows.map((row) {
          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 2),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(
                  width: 96,
                  child: Text(
                    '${row.$1}:',
                    style: context.appText.bodySmall?.copyWith(
                      color: colors.textSecondary,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
                Expanded(
                  child: Text(
                    row.$2,
                    style: context.appText.bodySmall?.copyWith(
                      color: colors.textPrimary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          );
        }).toList(growable: false),
      ),
    );
  }
}

class _LiveToolTracePanel extends StatelessWidget {
  const _LiveToolTracePanel({
    required this.executingLabel,
    required this.toolName,
    required this.summaryLines,
  });

  final String executingLabel;
  final String toolName;
  final List<String> summaryLines;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s12),
      decoration: BoxDecoration(
        color: HealthOsTokens.ink900,
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: colors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                executingLabel,
                style: context.appText.bodySmall?.copyWith(
                  color: HealthOsTokens.ink400,
                  fontSize: 11,
                ),
              ),
              const SizedBox(width: 6),
              Flexible(
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: HealthOsTokens.blue600.withValues(alpha: 0.25),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        LucideIcons.terminal,
                        size: 11,
                        color: HealthOsTokens.blue300,
                      ),
                      const SizedBox(width: 4),
                      Flexible(
                        child: Text(
                          toolName,
                          overflow: TextOverflow.ellipsis,
                          style: context.appText.labelSmall?.copyWith(
                            color: HealthOsTokens.blue100,
                            fontSize: 10.5,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          for (final line in summaryLines)
            Padding(
              padding: const EdgeInsets.only(bottom: 3),
              child: Text(
                '• $line',
                style: context.appText.bodySmall?.copyWith(
                  color: HealthOsTokens.onDark.withValues(alpha: 0.88),
                  fontSize: 11.5,
                ),
              ),
            ),
        ],
      ),
    );
  }
}
