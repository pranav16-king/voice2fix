import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../i18n/app_strings.dart';
import '../i18n/locale_provider.dart';
import '../theme/app_tokens.dart';

/// Brand primary CTA button (48px height, 14px radius, brand gradient).
class PrimaryButton extends StatefulWidget {
  const PrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.isLoading = false,
    this.leadingIcon,
    this.trailingIcon,
    this.fullWidth = true,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool isLoading;
  final IconData? leadingIcon;
  final IconData? trailingIcon;
  final bool fullWidth;

  @override
  State<PrimaryButton> createState() => _PrimaryButtonState();
}

class _PrimaryButtonState extends State<PrimaryButton> {
  bool _pressed = false;

  bool get _isEnabled => widget.onPressed != null && !widget.isLoading;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final textStyle = context.appText.labelLarge;

    final buttonContent = AnimatedScale(
      scale: _pressed && _isEnabled && !disableAnim ? 0.97 : 1.0,
      duration: AppMotion.press,
      curve: Curves.easeInOut,
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: _isEnabled ? colors.brandGradient : null,
          color: _isEnabled ? null : colors.surfaceAlt,
          borderRadius: BorderRadius.circular(AppRadius.button),
        ),
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: _isEnabled
                ? () {
                    HapticFeedback.lightImpact();
                    widget.onPressed?.call();
                  }
                : null,
            onHighlightChanged: (active) {
              if (_pressed != active) {
                setState(() => _pressed = active);
              }
            },
            borderRadius: BorderRadius.circular(AppRadius.button),
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: AppSpacing.s48),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s20,
                  vertical: AppSpacing.s12,
                ),
                child: Row(
                  mainAxisSize:
                      widget.fullWidth ? MainAxisSize.max : MainAxisSize.min,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    if (widget.isLoading)
                      SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.2,
                          valueColor: AlwaysStoppedAnimation<Color>(
                            colors.onPrimary,
                          ),
                        ),
                      )
                    else ...[
                      if (widget.leadingIcon != null) ...[
                        Icon(
                          widget.leadingIcon,
                          size: 18,
                          color: _isEnabled
                              ? colors.onPrimary
                              : colors.textDisabled,
                        ),
                        const SizedBox(width: AppSpacing.s8),
                      ],
                      Flexible(
                        child: Text(
                          widget.label,
                          overflow: TextOverflow.ellipsis,
                          maxLines: 1,
                          style: textStyle?.copyWith(
                            color: _isEnabled
                                ? colors.onPrimary
                                : colors.textDisabled,
                          ),
                        ),
                      ),
                      if (widget.trailingIcon != null) ...[
                        const SizedBox(width: AppSpacing.s8),
                        Icon(
                          widget.trailingIcon,
                          size: 18,
                          color: _isEnabled
                              ? colors.onPrimary
                              : colors.textDisabled,
                        ),
                      ],
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );

    return Semantics(
      button: true,
      enabled: _isEnabled,
      label: widget.label,
      child: widget.fullWidth
          ? SizedBox(width: double.infinity, child: buttonContent)
          : buttonContent,
    );
  }
}

/// Outlined secondary button (48px height, transparent fill, 1.5px primary border).
class SecondaryButton extends StatefulWidget {
  const SecondaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.isLoading = false,
    this.leadingIcon,
    this.fullWidth = true,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool isLoading;
  final IconData? leadingIcon;
  final bool fullWidth;

  @override
  State<SecondaryButton> createState() => _SecondaryButtonState();
}

class _SecondaryButtonState extends State<SecondaryButton> {
  bool _pressed = false;

  bool get _isEnabled => widget.onPressed != null && !widget.isLoading;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final fg = _isEnabled ? colors.primary : colors.textDisabled;

    final content = AnimatedScale(
      scale: _pressed && _isEnabled && !disableAnim ? 0.97 : 1.0,
      duration: AppMotion.press,
      curve: Curves.easeInOut,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: Colors.transparent,
          borderRadius: BorderRadius.circular(AppRadius.button),
          border: Border.all(
            color: _isEnabled ? colors.primary : colors.border,
            width: 1.5,
          ),
        ),
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: _isEnabled ? widget.onPressed : null,
            onHighlightChanged: (active) {
              if (_pressed != active) {
                setState(() => _pressed = active);
              }
            },
            borderRadius: BorderRadius.circular(AppRadius.button),
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: AppSpacing.s48),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s20,
                  vertical: AppSpacing.s12,
                ),
                child: Row(
                  mainAxisSize:
                      widget.fullWidth ? MainAxisSize.max : MainAxisSize.min,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    if (widget.isLoading)
                      SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.2,
                          valueColor: AlwaysStoppedAnimation<Color>(fg),
                        ),
                      )
                    else ...[
                      if (widget.leadingIcon != null) ...[
                        Icon(widget.leadingIcon, size: 18, color: fg),
                        const SizedBox(width: AppSpacing.s8),
                      ],
                      Flexible(
                        child: Text(
                          widget.label,
                          overflow: TextOverflow.ellipsis,
                          maxLines: 1,
                          style: context.appText.labelLarge?.copyWith(color: fg),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );

    return Semantics(
      button: true,
      enabled: _isEnabled,
      label: widget.label,
      child: widget.fullWidth
          ? SizedBox(width: double.infinity, child: content)
          : content,
    );
  }
}

/// Standard 48px height, 12px radius input field with inline error & focus state.
class AppTextField extends StatefulWidget {
  const AppTextField({
    super.key,
    required this.controller,
    this.focusNode,
    this.label,
    this.hintText,
    this.helperText,
    this.errorText,
    this.prefixIcon,
    this.suffix,
    this.obscureText = false,
    this.keyboardType,
    this.textInputAction,
    this.autofillHints,
    this.inputFormatters,
    this.maxLines = 1,
    this.minLines,
    this.enabled = true,
    this.readOnly = false,
    this.onChanged,
    this.onSubmitted,
    this.textCapitalization = TextCapitalization.none,
  });

  final TextEditingController controller;
  final FocusNode? focusNode;
  final String? label;
  final String? hintText;
  final String? helperText;
  final String? errorText;
  final IconData? prefixIcon;
  final Widget? suffix;
  final bool obscureText;
  final TextInputType? keyboardType;
  final TextInputAction? textInputAction;
  final Iterable<String>? autofillHints;
  final List<TextInputFormatter>? inputFormatters;
  final int? maxLines;
  final int? minLines;
  final bool enabled;
  final bool readOnly;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final TextCapitalization textCapitalization;

  @override
  State<AppTextField> createState() => _AppTextFieldState();
}

class _AppTextFieldState extends State<AppTextField> {
  late FocusNode _focusNode;
  bool _ownsFocusNode = false;

  @override
  void initState() {
    super.initState();
    if (widget.focusNode != null) {
      _focusNode = widget.focusNode!;
    } else {
      _focusNode = FocusNode();
      _ownsFocusNode = true;
    }
    _focusNode.addListener(_onFocusChange);
  }

  @override
  void didUpdateWidget(covariant AppTextField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.focusNode != widget.focusNode) {
      _focusNode.removeListener(_onFocusChange);
      if (_ownsFocusNode) {
        _focusNode.dispose();
      }
      if (widget.focusNode != null) {
        _focusNode = widget.focusNode!;
        _ownsFocusNode = false;
      } else {
        _focusNode = FocusNode();
        _ownsFocusNode = true;
      }
      _focusNode.addListener(_onFocusChange);
    }
  }

  void _onFocusChange() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    _focusNode.removeListener(_onFocusChange);
    if (_ownsFocusNode) {
      _focusNode.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final hasError = widget.errorText != null && widget.errorText!.isNotEmpty;
    final isFocused = _focusNode.hasFocus;

    final borderColor = hasError
        ? colors.danger
        : isFocused
            ? colors.primary
            : colors.border;
    final borderWidth = (hasError || isFocused) ? 2.0 : 1.0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (widget.label != null && widget.label!.isNotEmpty) ...[
          Text(
            widget.label!,
            style: context.appText.bodyMedium?.copyWith(
              color: colors.textPrimary,
              fontWeight: FontWeight.w600,
              fontSize: 13,
            ),
          ),
          const SizedBox(height: AppSpacing.s8),
        ],
        AnimatedContainer(
          duration: AppMotion.fast,
          curve: AppMotion.easeOut,
          constraints: const BoxConstraints(minHeight: AppSpacing.s48),
          decoration: BoxDecoration(
            color: widget.enabled ? colors.surface : colors.surfaceAlt,
            borderRadius: BorderRadius.circular(AppRadius.md),
            border: Border.all(
              color: borderColor,
              width: borderWidth,
            ),
          ),
          child: Row(
            crossAxisAlignment: (widget.maxLines ?? 1) > 1
                ? CrossAxisAlignment.start
                : CrossAxisAlignment.center,
            children: [
              if (widget.prefixIcon != null)
                Padding(
                  padding: EdgeInsets.only(
                    left: AppSpacing.s16,
                    right: AppSpacing.s12,
                    top: (widget.maxLines ?? 1) > 1 ? AppSpacing.s16 : 0,
                  ),
                  child: Icon(
                    widget.prefixIcon,
                    size: 18,
                    color: hasError
                        ? colors.danger
                        : isFocused
                            ? colors.primary
                            : colors.textSecondary,
                  ),
                )
              else
                const SizedBox(width: AppSpacing.s16),
              Expanded(
                child: TextField(
                  controller: widget.controller,
                  focusNode: _focusNode,
                  obscureText: widget.obscureText,
                  keyboardType: widget.keyboardType,
                  textInputAction: widget.textInputAction,
                  autofillHints: widget.autofillHints,
                  inputFormatters: widget.inputFormatters,
                  maxLines: widget.obscureText ? 1 : widget.maxLines,
                  minLines: widget.minLines,
                  enabled: widget.enabled,
                  readOnly: widget.readOnly,
                  textCapitalization: widget.textCapitalization,
                  onChanged: widget.onChanged,
                  onSubmitted: widget.onSubmitted,
                  style: context.appText.bodyLarge?.copyWith(
                    color: widget.enabled
                        ? colors.textPrimary
                        : colors.textDisabled,
                  ),
                  cursorColor: colors.primary,
                  decoration: InputDecoration(
                    hintText: widget.hintText,
                    hintStyle: context.appText.bodyLarge?.copyWith(
                      color: colors.textDisabled,
                    ),
                    border: InputBorder.none,
                    enabledBorder: InputBorder.none,
                    focusedBorder: InputBorder.none,
                    errorBorder: InputBorder.none,
                    focusedErrorBorder: InputBorder.none,
                    isDense: true,
                    contentPadding: EdgeInsets.only(
                      top: AppSpacing.s12,
                      bottom: AppSpacing.s12,
                      right: widget.suffix == null ? AppSpacing.s16 : 0,
                    ),
                  ),
                ),
              ),
              if (widget.suffix != null) widget.suffix!,
            ],
          ),
        ),
        if (hasError) ...[
          const SizedBox(height: AppSpacing.s4),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Icon(
                  LucideIcons.circleAlert,
                  size: 14,
                  color: colors.danger,
                ),
              ),
              const SizedBox(width: AppSpacing.s4),
              Expanded(
                child: Text(
                  widget.errorText!,
                  style: context.appText.bodySmall?.copyWith(
                    color: colors.danger,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ],
          ),
        ] else if (widget.helperText != null &&
            widget.helperText!.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.s4),
          Text(
            widget.helperText!,
            style: context.appText.bodySmall?.copyWith(
              color: colors.textSecondary,
            ),
          ),
        ],
      ],
    );
  }
}

enum StatusChipVariant {
  pending,
  assigned,
  inProgress,
  resolved,
  severe,
  neutral,
}

/// Accessible status chip pairing semantic colour + icon + text label.
class StatusChip extends StatelessWidget {
  const StatusChip({
    super.key,
    required this.label,
    required this.variant,
    this.icon,
  });

  final String label;
  final StatusChipVariant variant;
  final IconData? icon;

  factory StatusChip.fromStatus(
    String rawStatus,
    AppStrings strings, {
    Key? key,
  }) {
    final normalized = rawStatus.trim().toLowerCase();
    switch (normalized) {
      case 'closed':
      case 'closed_auto':
        return StatusChip(
          key: key,
          label: strings.statusClosed,
          variant: StatusChipVariant.resolved,
        );
      case 'resolved':
      case 'resolution_proposed':
      case 'resolved_pending_citizen':
        return StatusChip(
          key: key,
          label: strings.statusResolved,
          variant: StatusChipVariant.resolved,
        );
      case 'in_progress':
      case 'in progress':
        return StatusChip(
          key: key,
          label: strings.statusInProgress,
          variant: StatusChipVariant.inProgress,
        );
      case 'assigned':
      case 'with_officer':
      case 'in_review':
      case 'human_review':
      case 'human_review_restricted':
        return StatusChip(
          key: key,
          label: strings.statusAssigned,
          variant: StatusChipVariant.assigned,
        );
      case 'reopened':
      case 'reopened_disputed':
        return StatusChip(
          key: key,
          label: strings.statusReopened,
          variant: StatusChipVariant.severe,
        );
      case 'received':
        return StatusChip(
          key: key,
          label: strings.statusReceived,
          variant: StatusChipVariant.pending,
        );
      case 'severe':
      case 'high':
      case 'critical':
      case 'rejected':
        return StatusChip(
          key: key,
          label: strings.statusSevere,
          variant: StatusChipVariant.severe,
        );
      default:
        return StatusChip(
          key: key,
          label: strings.statusPending,
          variant: StatusChipVariant.pending,
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

    final ({Color fg, Color bg, IconData icon}) spec = switch (variant) {
      StatusChipVariant.pending => (
          fg: colors.warning,
          bg: colors.warningBg,
          icon: icon ?? LucideIcons.clock,
        ),
      StatusChipVariant.assigned => (
          fg: colors.info,
          bg: colors.infoBg,
          icon: icon ?? LucideIcons.user,
        ),
      StatusChipVariant.inProgress => (
          fg: colors.primary,
          bg: colors.primaryLight,
          icon: icon ?? LucideIcons.refreshCw,
        ),
      StatusChipVariant.resolved => (
          fg: colors.success,
          bg: colors.successBg,
          icon: icon ?? LucideIcons.circleCheck,
        ),
      StatusChipVariant.severe => (
          fg: colors.danger,
          bg: colors.dangerBg,
          icon: icon ?? LucideIcons.triangleAlert,
        ),
      StatusChipVariant.neutral => (
          fg: colors.textSecondary,
          bg: colors.surfaceAlt,
          icon: icon ?? LucideIcons.info,
        ),
    };

    return Semantics(
      label: label,
      child: Container(
        constraints: const BoxConstraints(minHeight: 26),
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.s8,
          vertical: AppSpacing.s4,
        ),
        decoration: BoxDecoration(
          color: spec.bg,
          borderRadius: BorderRadius.circular(AppRadius.full),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(spec.icon, size: 14, color: spec.fg),
            const SizedBox(width: AppSpacing.s4),
            Text(
              label,
              style: context.appText.labelSmall?.copyWith(
                color: spec.fg,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Skeleton loading placeholder with subtle 1.2s shimmer sweep (respects Reduce Motion).
class SkeletonShimmerBox extends StatefulWidget {
  const SkeletonShimmerBox({
    super.key,
    this.width,
    this.height = 16,
    this.borderRadius = AppRadius.sm,
  });

  final double? width;
  final double height;
  final double borderRadius;

  @override
  State<SkeletonShimmerBox> createState() => _SkeletonShimmerBoxState();
}

class _SkeletonShimmerBoxState extends State<SkeletonShimmerBox>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: AppMotion.shimmer,
    )..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final baseColor = colors.surfaceAlt;
    final highlightColor = colors.isDark
        ? colors.border.withValues(alpha: 0.7)
        : colors.surface.withValues(alpha: 0.9);

    if (disableAnim) {
      return Container(
        width: widget.width,
        height: widget.height,
        decoration: BoxDecoration(
          color: baseColor,
          borderRadius: BorderRadius.circular(widget.borderRadius),
        ),
      );
    }

    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final t = _controller.value;
        return Container(
          width: widget.width,
          height: widget.height,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(widget.borderRadius),
            gradient: LinearGradient(
              begin: Alignment(-1.5 + t * 3.0, 0),
              end: Alignment(-0.5 + t * 3.0, 0),
              colors: [baseColor, highlightColor, baseColor],
            ),
          ),
        );
      },
    );
  }
}

/// Clean framed logo mark rendering `assets/images/logo.png` without decorative glow.
class Voice2FixLogoMark extends StatelessWidget {
  const Voice2FixLogoMark({
    super.key,
    this.size = 64,
    this.radius = AppRadius.lg,
  });

  final double size;
  final double radius;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      width: size,
      height: size,
      padding: EdgeInsets.all(size * 0.1),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: colors.border),
        boxShadow: AppShadows.card(colors),
      ),
      child: Image.asset(
        'assets/images/logo.png',
        fit: BoxFit.contain,
        semanticLabel: 'Voice2Fix',
      ),
    );
  }
}

/// Crisp brand wordmark ("Voice" + highlighted "2" + "Fix") without gradient text.
class Voice2FixWordmark extends StatelessWidget {
  const Voice2FixWordmark({
    super.key,
    this.fontSize = 26,
  });

  final double fontSize;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final baseStyle = context.appText.displaySmall?.copyWith(
          fontSize: fontSize,
          height: 1.15,
          fontWeight: FontWeight.w700,
          letterSpacing: -0.4,
          color: colors.textPrimary,
        ) ??
        TextStyle(
          fontSize: fontSize,
          fontWeight: FontWeight.w700,
          color: colors.textPrimary,
        );

    return Text.rich(
      TextSpan(
        style: baseStyle,
        children: [
          const TextSpan(text: 'Voice'),
          TextSpan(
            text: '2',
            style: TextStyle(color: colors.primary),
          ),
          const TextSpan(text: 'Fix'),
        ],
      ),
      textAlign: TextAlign.center,
    );
  }
}

/// Bottom language segmented switch (मराठी | English | हिंदी).
class LanguageSegmentedSwitch extends StatelessWidget {
  const LanguageSegmentedSwitch({
    super.key,
    required this.selected,
    required this.onSelected,
  });

  final AppLanguage selected;
  final ValueChanged<AppLanguage> onSelected;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Semantics(
      container: true,
      label: AppStrings.of(selected).languageLabel,
      child: Container(
        padding: const EdgeInsets.all(AppSpacing.s4),
        decoration: BoxDecoration(
          color: colors.surfaceAlt,
          borderRadius: BorderRadius.circular(AppRadius.md),
          border: Border.all(color: colors.border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.max,
          children: AppLanguage.values.map((lang) {
            final isActive = lang == selected;
            return Expanded(
              child: Semantics(
                button: true,
                selected: isActive,
                label: lang.nativeName,
                child: InkWell(
                  borderRadius: BorderRadius.circular(AppRadius.sm),
                  onTap: () {
                    HapticFeedback.selectionClick();
                    onSelected(lang);
                  },
                  child: AnimatedContainer(
                    duration: AppMotion.fast,
                    curve: AppMotion.easeOut,
                    constraints: const BoxConstraints(minHeight: 40),
                    alignment: Alignment.center,
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.s8,
                      vertical: AppSpacing.s8,
                    ),
                    decoration: BoxDecoration(
                      color: isActive ? colors.primaryStrong : Colors.transparent,
                      borderRadius: BorderRadius.circular(AppRadius.sm),
                    ),
                    child: Text(
                      lang.nativeName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.bodyMedium?.copyWith(
                        fontSize: 13,
                        fontWeight: isActive ? FontWeight.w600 : FontWeight.w500,
                        color: isActive ? colors.onPrimary : colors.textSecondary,
                      ),
                    ),
                  ),
                ),
              ),
            );
          }).toList(growable: false),
        ),
      ),
    );
  }
}

enum FeedbackBannerType { error, info, success }

/// Inline contextual alert banner with semantic colour + icon.
class FeedbackBanner extends StatelessWidget {
  const FeedbackBanner({
    super.key,
    required this.message,
    this.type = FeedbackBannerType.error,
  });

  final String message;
  final FeedbackBannerType type;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final ({Color fg, Color bg, IconData icon}) style = switch (type) {
      FeedbackBannerType.error => (
          fg: colors.danger,
          bg: colors.dangerBg,
          icon: LucideIcons.circleAlert,
        ),
      FeedbackBannerType.info => (
          fg: colors.info,
          bg: colors.infoBg,
          icon: LucideIcons.info,
        ),
      FeedbackBannerType.success => (
          fg: colors.success,
          bg: colors.successBg,
          icon: LucideIcons.circleCheck,
        ),
    };

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s12),
      decoration: BoxDecoration(
        color: style.bg,
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: style.fg.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Icon(style.icon, size: 18, color: style.fg),
          ),
          const SizedBox(width: AppSpacing.s12),
          Expanded(
            child: Text(
              message,
              style: context.appText.bodyMedium?.copyWith(
                color: style.fg,
                fontSize: 13,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Dynamic text widget wired to `localeProvider` + `TranslationService`
/// (`POST /api/translate`). Renders [text] immediately and updates seamlessly
/// when translation finishes; falls back silently when offline.
class TranslatedText extends ConsumerWidget {
  const TranslatedText(
    this.text, {
    super.key,
    this.sourceLang,
    this.style,
    this.maxLines,
    this.overflow,
    this.textAlign,
  });

  final String text;
  final String? sourceLang;
  final TextStyle? style;
  final int? maxLines;
  final TextOverflow? overflow;
  final TextAlign? textAlign;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final activeLang = ref.watch(localeProvider);
    final trimmed = text.trim();
    if (trimmed.isEmpty ||
        (sourceLang != null && sourceLang!.toLowerCase() == activeLang.code)) {
      return Text(
        text,
        style: style,
        maxLines: maxLines,
        overflow: overflow,
        textAlign: textAlign,
      );
    }

    final asyncTranslation = ref.watch(
      translatedTextProvider((text: trimmed, targetLang: activeLang.code)),
    );
    final display = asyncTranslation.maybeWhen(
      data: (value) => value.trim().isNotEmpty ? value : text,
      orElse: () => text,
    );

    return Text(
      display,
      style: style,
      maxLines: maxLines,
      overflow: overflow,
      textAlign: textAlign,
    );
  }
}

/// Compact `मर / EN / हिं` header language pill with a modal picker sheet.
class HeaderLanguagePill extends ConsumerWidget {
  const HeaderLanguagePill({
    super.key,
    this.onLanguageChanged,
  });

  final ValueChanged<AppLanguage>? onLanguageChanged;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final colors = context.appColors;
    final active = ref.watch(localeProvider);
    final strings = ref.watch(stringsProvider);

    return Semantics(
      button: true,
      label: '${strings.languageLabel}: ${active.nativeName}',
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.full),
        onTap: () => _showLanguageSheet(context, ref),
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            minHeight: 40,
            minWidth: AppSpacing.minTouchTarget,
          ),
          child: Container(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.s12,
              vertical: AppSpacing.s8,
            ),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.full),
              border: Border.all(color: colors.border),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  active.shortChip,
                  style: context.appText.labelSmall?.copyWith(
                    color: colors.primary,
                    fontWeight: FontWeight.w700,
                    fontSize: 12,
                  ),
                ),
                const SizedBox(width: AppSpacing.s4),
                Icon(
                  LucideIcons.chevronDown,
                  size: 14,
                  color: colors.textSecondary,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showLanguageSheet(BuildContext context, WidgetRef ref) async {
    final colors = context.appColors;
    final current = ref.read(localeProvider);
    final strings = AppStrings.of(current);

    final picked = await showModalBottomSheet<AppLanguage>(
      context: context,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) {
        final sheetColors = ctx.appColors;
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.s20,
              AppSpacing.s12,
              AppSpacing.s20,
              AppSpacing.s24,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Center(
                  child: Container(
                    width: 36,
                    height: 4,
                    decoration: BoxDecoration(
                      color: sheetColors.border,
                      borderRadius: BorderRadius.circular(AppRadius.full),
                    ),
                  ),
                ),
                const SizedBox(height: AppSpacing.s16),
                Text(
                  strings.languageLabel,
                  style: ctx.appText.titleLarge,
                ),
                const SizedBox(height: AppSpacing.s12),
                ...AppLanguage.values.map((lang) {
                  final selected = lang == current;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: AppSpacing.s8),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.md),
                      onTap: () => Navigator.of(ctx).pop(lang),
                      child: Container(
                        constraints: const BoxConstraints(
                          minHeight: AppSpacing.minTouchTarget,
                        ),
                        padding: const EdgeInsets.symmetric(
                          horizontal: AppSpacing.s16,
                          vertical: AppSpacing.s12,
                        ),
                        decoration: BoxDecoration(
                          color: selected
                              ? sheetColors.primaryLight
                              : sheetColors.surfaceAlt,
                          borderRadius: BorderRadius.circular(AppRadius.md),
                          border: Border.all(
                            color: selected
                                ? sheetColors.primary
                                : sheetColors.border,
                          ),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                '${lang.nativeName} (${lang.englishName})',
                                style: ctx.appText.bodyLarge?.copyWith(
                                  fontWeight: selected
                                      ? FontWeight.w600
                                      : FontWeight.w400,
                                  color: selected
                                      ? sheetColors.primary
                                      : sheetColors.textPrimary,
                                ),
                              ),
                            ),
                            if (selected)
                              Icon(
                                LucideIcons.check,
                                size: 18,
                                color: sheetColors.primary,
                              ),
                          ],
                        ),
                      ),
                    ),
                  );
                }),
              ],
            ),
          ),
        );
      },
    );

    if (picked != null && picked != current) {
      await ref.read(localeProvider.notifier).setLanguage(picked);
      onLanguageChanged?.call(picked);
    }
  }
}

/// Subtle AI disclaimer & confidence pill (Responsible AI Rule 04: unverified).
class AiDraftDisclaimerPill extends StatelessWidget {
  const AiDraftDisclaimerPill({
    super.key,
    required this.label,
    this.confidence,
    this.confidenceLabel,
  });

  final String label;
  final double? confidence;
  final String? confidenceLabel;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final confText = confidence != null
        ? ' · ${confidenceLabel ?? 'AI confidence'}: ${confidence!.toStringAsFixed(2)}'
        : '';

    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.s12,
        vertical: AppSpacing.s8,
      ),
      decoration: BoxDecoration(
        color: colors.primaryLight,
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: colors.primary.withValues(alpha: 0.2)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Icon(LucideIcons.bot, size: 16, color: colors.primary),
          const SizedBox(width: AppSpacing.s8),
          Expanded(
            child: Text(
              '$label$confText',
              style: context.appText.bodySmall?.copyWith(
                color: colors.isDark ? colors.textPrimary : colors.primaryDark,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Clear audit actor pill distinguishing `AI_SYSTEM` vs `HUMAN` / `DEPARTMENT` / `CITIZEN`.
class ActorBadge extends StatelessWidget {
  const ActorBadge({
    super.key,
    required this.actor,
    required this.strings,
  });

  final String actor;
  final AppStrings strings;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final normalized = actor.trim().toUpperCase();

    final ({String label, Color fg, Color bg, IconData icon}) spec =
        switch (normalized) {
      'AI_SYSTEM' => (
          label: strings.actorAiLabel,
          fg: colors.isDark ? colors.primary : colors.primaryDark,
          bg: colors.primaryLight,
          icon: LucideIcons.bot,
        ),
      'DEPARTMENT' => (
          label: strings.actorDepartmentLabel,
          fg: colors.success,
          bg: colors.successBg,
          icon: LucideIcons.shieldCheck,
        ),
      'HUMAN' || 'OFFICER' => (
          label: strings.actorHumanLabel,
          fg: colors.info,
          bg: colors.infoBg,
          icon: LucideIcons.userCheck,
        ),
      'CITIZEN' => (
          label: strings.actorCitizenLabel,
          fg: colors.textSecondary,
          bg: colors.surfaceAlt,
          icon: LucideIcons.user,
        ),
      _ => (
          label: normalized.isEmpty ? 'SYSTEM' : normalized,
          fg: colors.textSecondary,
          bg: colors.surfaceAlt,
          icon: LucideIcons.info,
        ),
    };

    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.s8,
        vertical: AppSpacing.s4,
      ),
      decoration: BoxDecoration(
        color: spec.bg,
        borderRadius: BorderRadius.circular(AppRadius.full),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(spec.icon, size: 13, color: spec.fg),
          const SizedBox(width: AppSpacing.s4),
          Text(
            spec.label,
            style: context.appText.labelSmall?.copyWith(
              color: spec.fg,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

/// Notification bell icon button in a 40px circular surface container with optional unread dot.
class NotificationBellButton extends StatelessWidget {
  const NotificationBellButton({
    super.key,
    required this.unreadCount,
    required this.tooltip,
    required this.onPressed,
  });

  final int unreadCount;
  final String tooltip;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Semantics(
      button: true,
      label: tooltip,
      child: Tooltip(
        message: tooltip,
        child: InkWell(
          onTap: onPressed,
          borderRadius: BorderRadius.circular(AppRadius.full),
          child: Container(
            width: AppSpacing.minTouchTarget,
            height: AppSpacing.minTouchTarget,
            alignment: Alignment.center,
            child: Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: colors.surface,
                shape: BoxShape.circle,
                border: Border.all(color: colors.border),
                boxShadow: AppShadows.card(colors),
              ),
              alignment: Alignment.center,
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  Icon(LucideIcons.bell, size: 20, color: colors.textPrimary),
                  if (unreadCount > 0)
                    Positioned(
                      top: -5,
                      right: -6,
                      child: Container(
                        constraints: const BoxConstraints(
                          minWidth: 16,
                          minHeight: 16,
                        ),
                        padding: const EdgeInsets.symmetric(horizontal: 4),
                        decoration: BoxDecoration(
                          color: colors.danger,
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          border: Border.all(color: colors.surface, width: 1.4),
                        ),
                        alignment: Alignment.center,
                        child: Text(
                          unreadCount > 9 ? '9+' : '$unreadCount',
                          style: TextStyle(
                            color: colors.onPrimary,
                            fontSize: 9,
                            fontWeight: FontWeight.w700,
                            height: 1.1,
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Reusable empty state card without decorative slop.
class EmptyStateCard extends StatelessWidget {
  const EmptyStateCard({
    super.key,
    required this.icon,
    required this.title,
    this.subtitle,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final String title;
  final String? subtitle;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s24),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: colors.border),
        boxShadow: AppShadows.card(colors),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 52,
            height: 52,
            decoration: BoxDecoration(
              color: colors.surfaceAlt,
              shape: BoxShape.circle,
            ),
            child: Icon(icon, size: 24, color: colors.textSecondary),
          ),
          const SizedBox(height: AppSpacing.s12),
          Text(
            title,
            textAlign: TextAlign.center,
            style: context.appText.titleMedium,
          ),
          if (subtitle != null && subtitle!.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s4),
            Text(
              subtitle!,
              textAlign: TextAlign.center,
              style: context.appText.bodyMedium,
            ),
          ],
          if (actionLabel != null && onAction != null) ...[
            const SizedBox(height: AppSpacing.s16),
            PrimaryButton(
              label: actionLabel!,
              onPressed: onAction,
              fullWidth: false,
            ),
          ],
        ],
      ),
    );
  }
}

/// Reusable error card with explicit retry button for offline / backend failures.
class ErrorRetryCard extends StatelessWidget {
  const ErrorRetryCard({
    super.key,
    required this.message,
    required this.retryLabel,
    required this.onRetry,
  });

  final String message;
  final String retryLabel;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.s20),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: colors.danger.withValues(alpha: 0.35)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(LucideIcons.circleAlert, size: 28, color: colors.danger),
          const SizedBox(height: AppSpacing.s12),
          Text(
            message,
            textAlign: TextAlign.center,
            style: context.appText.bodyMedium?.copyWith(
              color: colors.textPrimary,
            ),
          ),
          const SizedBox(height: AppSpacing.s16),
          SecondaryButton(
            label: retryLabel,
            leadingIcon: LucideIcons.refreshCw,
            onPressed: onRetry,
            fullWidth: false,
          ),
        ],
      ),
    );
  }
}

/// Dashboard skeleton placeholder rendered <= 100ms before API resolves.
class DashboardSkeleton extends StatelessWidget {
  const DashboardSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return const Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SkeletonShimmerBox(height: 68, borderRadius: AppRadius.lg),
        SizedBox(height: AppSpacing.s12),
        Row(
          children: [
            Expanded(
              child: SkeletonShimmerBox(height: 84, borderRadius: AppRadius.lg),
            ),
            SizedBox(width: AppSpacing.s12),
            Expanded(
              child: SkeletonShimmerBox(height: 84, borderRadius: AppRadius.lg),
            ),
            SizedBox(width: AppSpacing.s12),
            Expanded(
              child: SkeletonShimmerBox(height: 84, borderRadius: AppRadius.lg),
            ),
          ],
        ),
        SizedBox(height: AppSpacing.s12),
        SkeletonShimmerBox(height: 74, borderRadius: AppRadius.lg),
        SizedBox(height: AppSpacing.s12),
        SkeletonShimmerBox(height: 74, borderRadius: AppRadius.lg),
        SizedBox(height: AppSpacing.s16),
        Row(
          children: [
            Expanded(
              child: SkeletonShimmerBox(height: 92, borderRadius: AppRadius.lg),
            ),
            SizedBox(width: AppSpacing.s8),
            Expanded(
              child: SkeletonShimmerBox(height: 92, borderRadius: AppRadius.lg),
            ),
            SizedBox(width: AppSpacing.s8),
            Expanded(
              child: SkeletonShimmerBox(height: 92, borderRadius: AppRadius.lg),
            ),
          ],
        ),
        SizedBox(height: AppSpacing.s16),
        ListSkeleton(count: 2),
      ],
    );
  }
}

/// Compact vertical list skeleton for complaints, timeline, and notifications.
class ListSkeleton extends StatelessWidget {
  const ListSkeleton({super.key, this.count = 4});

  final int count;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: List<Widget>.generate(count, (i) {
        return Padding(
          padding: EdgeInsets.only(
            bottom: i == count - 1 ? 0 : AppSpacing.s12,
          ),
          child: const SkeletonShimmerBox(
            height: 76,
            borderRadius: AppRadius.lg,
          ),
        );
      }),
    );
  }
}
