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
  });

  final bool isGenerating;
  final String speechLangCode;
  final AppStrings strings;
  final LiveVoiceAnalysis? analysis;
  final GrievanceDraft? draft;
  final String? errorMessage;
  final bool? initiallyExpanded;

  @override
  State<AiAgentPlanningCard> createState() => _AiAgentPlanningCardState();
}

class _AiAgentPlanningCardState extends State<AiAgentPlanningCard> {
  late bool _isMainExpanded;
  final Map<String, bool> _expandedSteps = <String, bool>{
    'intake': false,
    'policy': false,
    'vector': false,
    'synth': true,
  };

  @override
  void initState() {
    super.initState();
    _isMainExpanded =
        widget.initiallyExpanded ?? (widget.isGenerating || widget.errorMessage != null);
  }

  @override
  void didUpdateWidget(covariant AiAgentPlanningCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!oldWidget.isGenerating && widget.isGenerating) {
      _isMainExpanded = true;
      _expandedSteps['synth'] = true;
    } else if (oldWidget.errorMessage == null && widget.errorMessage != null) {
      _isMainExpanded = true;
    }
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
    final hasError = widget.errorMessage != null && widget.errorMessage!.trim().isNotEmpty;
    final hasDraftOrAnalysis = widget.draft != null || widget.analysis != null;

    final steps = _buildSteps(colors, strings, hasError, hasDraftOrAnalysis);

    final Widget headerIcon;
    if (widget.isGenerating) {
      headerIcon = SizedBox(
        width: 16,
        height: 16,
        child: CircularProgressIndicator(
          strokeWidth: 2,
          color: colors.primary,
        ),
      );
    } else if (hasError) {
      headerIcon = Icon(
        LucideIcons.triangleAlert,
        size: 17,
        color: colors.danger,
      );
    } else if (hasDraftOrAnalysis) {
      headerIcon = Icon(
        LucideIcons.check,
        size: 17,
        color: colors.success,
      );
    } else {
      headerIcon = Icon(
        LucideIcons.brainCircuit,
        size: 17,
        color: colors.textSecondary,
      );
    }

    final titleText = widget.isGenerating
        ? strings.agentPlanningRunningTitle
        : strings.agentPlanningDoneTitle;

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(
          color: widget.isGenerating
              ? colors.primary.withValues(alpha: 0.45)
              : hasError
                  ? colors.danger.withValues(alpha: 0.45)
                  : colors.border,
        ),
        boxShadow: AppShadows.card(colors),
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
                horizontal: AppSpacing.s16,
                vertical: AppSpacing.s12,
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
                  SizedBox(width: 20, height: 20, child: Center(child: headerIcon)),
                  const SizedBox(width: AppSpacing.s12),
                  Expanded(
                    child: Text(
                      titleText,
                      style: context.appText.titleMedium?.copyWith(
                        fontSize: 14.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  if (widget.analysis != null && widget.analysis!.confidence > 0)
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

    final detectedLangCode = analysis?.detectedLanguage.isNotEmpty == true
        ? analysis!.detectedLanguage
        : (draft?.language.isNotEmpty == true ? draft!.language : widget.speechLangCode);
    final langName = strings.languageDisplayName(detectedLangCode);

    final AgentPlanStepStatus intakeStatus;
    final AgentPlanStepStatus policyStatus;
    final AgentPlanStepStatus vectorStatus;
    final AgentPlanStepStatus synthStatus;

    if (hasError) {
      intakeStatus = AgentPlanStepStatus.success;
      policyStatus = AgentPlanStepStatus.error;
      vectorStatus = AgentPlanStepStatus.pending;
      synthStatus = AgentPlanStepStatus.pending;
    } else if (widget.isGenerating) {
      intakeStatus = AgentPlanStepStatus.success;
      policyStatus = AgentPlanStepStatus.success;
      vectorStatus = AgentPlanStepStatus.active;
      synthStatus = AgentPlanStepStatus.active;
    } else if (hasResult) {
      intakeStatus = AgentPlanStepStatus.success;
      policyStatus = AgentPlanStepStatus.success;
      vectorStatus = AgentPlanStepStatus.success;
      synthStatus = AgentPlanStepStatus.success;
    } else {
      intakeStatus = AgentPlanStepStatus.pending;
      policyStatus = AgentPlanStepStatus.pending;
      vectorStatus = AgentPlanStepStatus.pending;
      synthStatus = AgentPlanStepStatus.pending;
    }

    return <_PlanStepData>[
      _PlanStepData(
        id: 'intake',
        title: strings.agentStepIntakeTitle,
        status: intakeStatus,
        icon: LucideIcons.search,
        badgeText: langName,
        details: _KeyValuePanel(
          rows: <(String, String)>[
            (strings.detectedLanguageLabel, langName),
            if (analysis != null && analysis.sttProvider.isNotEmpty)
              ('Pipeline', analysis.sttProvider),
            if (analysis != null && analysis.model.isNotEmpty)
              ('Model', analysis.model),
          ],
        ),
      ),
      _PlanStepData(
        id: 'policy',
        title: strings.agentStepPolicyTitle,
        status: policyStatus,
        icon: LucideIcons.shieldCheck,
        details: hasError
            ? Container(
                padding: const EdgeInsets.all(AppSpacing.s8),
                decoration: BoxDecoration(
                  color: colors.dangerBg,
                  borderRadius: BorderRadius.circular(AppRadius.sm),
                  border: Border.all(
                    color: colors.danger.withValues(alpha: 0.35),
                  ),
                ),
                child: Text(
                  widget.errorMessage!,
                  style: context.appText.bodySmall?.copyWith(
                    color: colors.danger,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              )
            : null,
      ),
      _PlanStepData(
        id: 'vector',
        title: strings.agentStepVectorTitle,
        status: vectorStatus,
        icon: LucideIcons.fileText,
        toolBadge: 'vector_search',
        details: (draft != null || (analysis != null && analysis.department.isNotEmpty))
            ? _KeyValuePanel(
                rows: <(String, String)>[
                  if (draft != null && draft.categoryDisplay.isNotEmpty)
                    (strings.categoryField, draft.categoryDisplay)
                  else if (analysis != null && analysis.category.isNotEmpty)
                    (strings.categoryField, analysis.category),
                  if (analysis != null && analysis.department.isNotEmpty)
                    (strings.departmentLabel, analysis.department),
                ],
              )
            : null,
      ),
      _PlanStepData(
        id: 'synth',
        title: strings.agentStepSynthTitle,
        status: synthStatus,
        icon: LucideIcons.brainCircuit,
        badgeText: draft != null ? '${draft.draftId} · v${draft.version}' : null,
        details: widget.isGenerating
            ? _ActiveSynthesisPreview(
                strings: strings,
                langName: langName,
              )
            : (draft != null
                ? _KeyValuePanel(
                    rows: <(String, String)>[
                      (
                        strings.locationField,
                        draft.location.isEmpty ? '—' : draft.location,
                      ),
                      (strings.urgencyField, draft.urgency.apiValue),
                      if (draft.missingDetails.isNotEmpty)
                        (
                          strings.missingDetailsField,
                          draft.missingDetails
                              .map(strings.missingDetailLabel)
                              .join(', '),
                        ),
                    ],
                  )
                : null),
      ),
    ];
  }
}

class _PlanStepData {
  const _PlanStepData({
    required this.id,
    required this.title,
    required this.status,
    required this.icon,
    this.badgeText,
    this.toolBadge,
    this.details,
  });

  final String id;
  final String title;
  final AgentPlanStepStatus status;
  final IconData icon;
  final String? badgeText;
  final String? toolBadge;
  final Widget? details;
}

class _TimelineStepTile extends StatelessWidget {
  const _TimelineStepTile({
    required this.step,
    required this.isLast,
    required this.expanded,
    this.onToggle,
  });

  final _PlanStepData step;
  final bool isLast;
  final bool expanded;
  final VoidCallback? onToggle;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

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
      AgentPlanStepStatus.success => Icon(LucideIcons.check, size: 13, color: style.fg),
      AgentPlanStepStatus.active => SizedBox(
          width: 12,
          height: 12,
          child: CircularProgressIndicator(strokeWidth: 2, color: style.fg),
        ),
      AgentPlanStepStatus.error =>
        Icon(LucideIcons.triangleAlert, size: 13, color: style.fg),
      AgentPlanStepStatus.pending => Icon(step.icon, size: 12, color: style.fg),
    };

    return Opacity(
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
                  Container(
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
                                  color: step.status == AgentPlanStepStatus.error
                                      ? colors.danger
                                      : colors.textPrimary,
                                  fontWeight: step.status == AgentPlanStepStatus.active
                                      ? FontWeight.w600
                                      : FontWeight.w500,
                                ),
                              ),
                            ),
                            if (step.toolBadge != null)
                              Container(
                                margin: const EdgeInsets.only(left: 6),
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                  vertical: 2,
                                ),
                                decoration: BoxDecoration(
                                  color: colors.primaryLight,
                                  borderRadius: BorderRadius.circular(4),
                                ),
                                child: Text(
                                  step.toolBadge!,
                                  style: context.appText.labelSmall?.copyWith(
                                    color: colors.primaryStrong,
                                    fontSize: 10,
                                  ),
                                ),
                              )
                            else if (step.badgeText != null)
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

class _ActiveSynthesisPreview extends StatelessWidget {
  const _ActiveSynthesisPreview({
    required this.strings,
    required this.langName,
  });

  final AppStrings strings;
  final String langName;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.s12),
      decoration: BoxDecoration(
        color: colors.isDark ? const Color(0xFF090D16) : const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: colors.primary.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(LucideIcons.terminal, size: 13, color: colors.primary),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  '${strings.analyzingSpeechLabel} ($langName)',
                  style: context.appText.bodySmall?.copyWith(
                    color: const Color(0xFF93C5FD),
                    fontWeight: FontWeight.w600,
                    fontSize: 11,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              const Icon(
                LucideIcons.chevronRight,
                size: 13,
                color: Color(0xFF60A5FA),
              ),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  'Intake · Policy · RAG · Duplicate · SLA',
                  style: context.appText.bodySmall?.copyWith(
                    color: const Color(0xFFCBD5E1),
                    fontSize: 11,
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
