import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../i18n/app_strings.dart';
import '../i18n/locale_provider.dart';
import '../theme/app_tokens.dart';

enum HealthOsButtonTone { accent, dark }

/// HealthOS primary pill button (52px height, 999px radius, 0.98 press scale).
class PrimaryButton extends StatefulWidget {
  const PrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.isLoading = false,
    this.leadingIcon,
    this.trailingIcon,
    this.fullWidth = true,
    this.tone = HealthOsButtonTone.accent,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool isLoading;
  final IconData? leadingIcon;
  final IconData? trailingIcon;
  final bool fullWidth;
  final HealthOsButtonTone tone;

  @override
  State<PrimaryButton> createState() => _PrimaryButtonState();
}

class _PrimaryButtonState extends State<PrimaryButton> {
  bool _pressed = false;

  bool get _enabled => widget.onPressed != null && !widget.isLoading;

  void _setPressed(bool value) {
    if (!_enabled) return;
    if (_pressed != value) {
      setState(() => _pressed = value);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final baseBg = widget.tone == HealthOsButtonTone.dark
        ? colors.emphasis
        : colors.accent;
    final fg = widget.tone == HealthOsButtonTone.dark
        ? HealthOsTokens.onDark
        : colors.onPrimary;
    final bg = _pressed
        ? Color.lerp(baseBg, HealthOsTokens.ink900, 0.06)!
        : baseBg;

    final content = AnimatedScale(
      scale: _pressed ? 0.98 : 1.0,
      duration: AppMotion.press,
      curve: AppMotion.easeOut,
      child: Opacity(
        opacity: _enabled ? 1.0 : 0.4,
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: _enabled
                ? () {
                    HapticFeedback.lightImpact();
                    widget.onPressed?.call();
                  }
                : null,
            onTapDown: (_) => _setPressed(true),
            onTapUp: (_) => _setPressed(false),
            onTapCancel: () => _setPressed(false),
            borderRadius: BorderRadius.circular(AppRadius.full),
            child: AnimatedContainer(
              duration: AppMotion.fast,
              curve: AppMotion.ease,
              height: 52,
              padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s16),
              decoration: BoxDecoration(
                color: bg,
                borderRadius: BorderRadius.circular(AppRadius.full),
              ),
              child: Center(
                child: widget.isLoading
                    ? SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.2,
                          valueColor: AlwaysStoppedAnimation<Color>(fg),
                        ),
                      )
                    : Row(
                        mainAxisSize: MainAxisSize.min,
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          if (widget.leadingIcon != null) ...[
                            Icon(widget.leadingIcon, size: 17, color: fg),
                            const SizedBox(width: 6),
                          ],
                          Flexible(
                            child: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text(
                                widget.label,
                                maxLines: 1,
                                style: context.appText.labelLarge?.copyWith(
                                  color: fg,
                                  fontWeight: FontWeight.w500,
                                ),
                              ),
                            ),
                          ),
                          if (widget.trailingIcon != null) ...[
                            const SizedBox(width: 6),
                            Icon(widget.trailingIcon, size: 17, color: fg),
                          ],
                        ],
                      ),
              ),
            ),
          ),
        ),
      ),
    );

    if (widget.fullWidth) {
      return SizedBox(width: double.infinity, child: content);
    }
    return content;
  }
}

/// HealthOS secondary outline pill button (52px, #FFF, 1px #2A2A2E border).
class SecondaryButton extends StatefulWidget {
  const SecondaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.isLoading = false,
    this.leadingIcon,
    this.leadingWidget,
    this.fullWidth = true,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool isLoading;
  final IconData? leadingIcon;
  final Widget? leadingWidget;
  final bool fullWidth;

  @override
  State<SecondaryButton> createState() => _SecondaryButtonState();
}

class _SecondaryButtonState extends State<SecondaryButton> {
  bool _pressed = false;

  bool get _enabled => widget.onPressed != null && !widget.isLoading;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final bg = _pressed ? colors.surfaceAlt : colors.surface;

    final content = AnimatedScale(
      scale: _pressed ? 0.98 : 1.0,
      duration: AppMotion.press,
      curve: AppMotion.easeOut,
      child: Opacity(
        opacity: _enabled ? 1.0 : 0.4,
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: _enabled
                ? () {
                    HapticFeedback.selectionClick();
                    widget.onPressed?.call();
                  }
                : null,
            onTapDown: (_) {
              if (_enabled) setState(() => _pressed = true);
            },
            onTapUp: (_) {
              if (_pressed) setState(() => _pressed = false);
            },
            onTapCancel: () {
              if (_pressed) setState(() => _pressed = false);
            },
            borderRadius: BorderRadius.circular(AppRadius.full),
            child: AnimatedContainer(
              duration: AppMotion.fast,
              height: 52,
              padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s16),
              decoration: BoxDecoration(
                color: bg,
                borderRadius: BorderRadius.circular(AppRadius.full),
                border: Border.all(
                  color: _enabled ? colors.emphasis : colors.border,
                  width: 1,
                ),
              ),
              child: Center(
                child: widget.isLoading
                    ? SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          valueColor: AlwaysStoppedAnimation<Color>(
                            colors.textPrimary,
                          ),
                        ),
                      )
                    : Row(
                        mainAxisSize: MainAxisSize.min,
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          if (widget.leadingWidget != null) ...[
                            widget.leadingWidget!,
                            const SizedBox(width: 6),
                          ] else if (widget.leadingIcon != null) ...[
                            Icon(
                              widget.leadingIcon,
                              size: 17,
                              color: colors.textPrimary,
                            ),
                            const SizedBox(width: 6),
                          ],
                          Flexible(
                            child: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text(
                                widget.label,
                                maxLines: 1,
                                style: context.appText.labelLarge?.copyWith(
                                  color: colors.textPrimary,
                                  fontWeight: FontWeight.w500,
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
      ),
    );

    if (widget.fullWidth) {
      return SizedBox(width: double.infinity, child: content);
    }
    return content;
  }
}

/// Borderless HealthOS white card (24px radius, 16x20 padding, shadow-1).
class HealthOsCard extends StatelessWidget {
  const HealthOsCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.symmetric(
      horizontal: AppSpacing.s20,
      vertical: AppSpacing.s16,
    ),
    this.radius = AppRadius.lg,
    this.color,
    this.onTap,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final double radius;
  final Color? color;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final box = Container(
      decoration: BoxDecoration(
        color: color ?? colors.surface,
        borderRadius: BorderRadius.circular(radius),
        boxShadow: AppShadows.shadow1,
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(radius),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(radius),
          child: Padding(padding: padding, child: child),
        ),
      ),
    );
    return box;
  }
}

enum HealthOsChipVariant {
  softAccent,
  dark,
  outline,
  statusLavender,
  neutral,
  quickReply,
}

/// HealthOS pill chip / badge (DESIGN.md Section 7.4).
class HealthOsChip extends StatelessWidget {
  const HealthOsChip({
    super.key,
    required this.label,
    this.variant = HealthOsChipVariant.neutral,
    this.leadingIcon,
    this.trailingIcon,
    this.onTap,
    this.customBg,
    this.customFg,
  });

  final String label;
  final HealthOsChipVariant variant;
  final IconData? leadingIcon;
  final IconData? trailingIcon;
  final VoidCallback? onTap;
  final Color? customBg;
  final Color? customFg;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final ({
      Color bg,
      Color fg,
      Color? border,
      double height,
      double hPad,
      double fontSize,
    }) spec = switch (variant) {
      HealthOsChipVariant.softAccent => (
          bg: colors.accentSoft,
          fg: colors.accentInk,
          border: null,
          height: 28,
          hPad: 12,
          fontSize: 12,
        ),
      HealthOsChipVariant.dark => (
          bg: colors.emphasis,
          fg: HealthOsTokens.onDark,
          border: null,
          height: 28,
          hPad: 12,
          fontSize: 12,
        ),
      HealthOsChipVariant.outline => (
          bg: Colors.transparent,
          fg: colors.emphasis,
          border: colors.border,
          height: 32,
          hPad: 14,
          fontSize: 12,
        ),
      HealthOsChipVariant.statusLavender => (
          bg: HealthOsTokens.lav100,
          fg: HealthOsTokens.lav700,
          border: null,
          height: 24,
          hPad: 10,
          fontSize: 12,
        ),
      HealthOsChipVariant.neutral => (
          bg: HealthOsTokens.chipNeutralBg,
          fg: colors.textSecondary,
          border: null,
          height: 24,
          hPad: 10,
          fontSize: 12,
        ),
      HealthOsChipVariant.quickReply => (
          bg: colors.surface,
          fg: colors.textPrimary,
          border: colors.border,
          height: 36,
          hPad: 14,
          fontSize: 14,
        ),
    };

    final bg = customBg ?? spec.bg;
    final fg = customFg ?? spec.fg;

    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.full),
        child: Container(
          height: spec.height,
          padding: EdgeInsets.symmetric(horizontal: spec.hPad),
          decoration: BoxDecoration(
            color: bg,
            borderRadius: BorderRadius.circular(AppRadius.full),
            border: spec.border != null
                ? Border.all(color: spec.border!, width: 1)
                : null,
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (leadingIcon != null) ...[
                Icon(leadingIcon, size: 14, color: fg),
                const SizedBox(width: 6),
              ],
              Flexible(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.labelMedium?.copyWith(
                    fontSize: spec.fontSize,
                    fontWeight: FontWeight.w500,
                    color: fg,
                  ),
                ),
              ),
              if (trailingIcon != null) ...[
                const SizedBox(width: 6),
                Icon(trailingIcon, size: 14, color: fg),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// 36px / 44px muted circular icon button (DESIGN.md Section 7.7 & 7.8).
class HealthOsCircleIconButton extends StatelessWidget {
  const HealthOsCircleIconButton({
    super.key,
    required this.icon,
    required this.onPressed,
    this.tooltip,
    this.size = 36,
    this.iconSize = 18,
    this.backgroundColor,
    this.iconColor,
  });

  final IconData icon;
  final VoidCallback? onPressed;
  final String? tooltip;
  final double size;
  final double iconSize;
  final Color? backgroundColor;
  final Color? iconColor;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final button = Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onPressed,
        borderRadius: BorderRadius.circular(AppRadius.full),
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            color: backgroundColor ?? colors.surfaceAlt,
            shape: BoxShape.circle,
          ),
          child: Icon(
            icon,
            size: iconSize,
            color: iconColor ?? colors.emphasis,
          ),
        ),
      ),
    );
    if (tooltip != null && tooltip!.isNotEmpty) {
      return Tooltip(message: tooltip!, child: button);
    }
    return button;
  }
}

/// Standard modal bottom sheet wrapper: 32px top radius, #F7F5EF, 36x4 handle.
class HealthOsBottomSheetFrame extends StatelessWidget {
  const HealthOsBottomSheetFrame({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.fromLTRB(
      AppSpacing.s20,
      AppSpacing.s8,
      AppSpacing.s20,
      AppSpacing.s24,
    ),
    this.accent = AppScreenAccent.lavender,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final AppScreenAccent accent;

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.forAccent(accent);
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;
    final safeBottom = MediaQuery.of(context).padding.bottom;

    return Theme(
      data: Theme.of(context).copyWith(
        extensions: <ThemeExtension<dynamic>>[colors],
      ),
      child: Container(
        decoration: BoxDecoration(
          color: colors.background,
          borderRadius: const BorderRadius.vertical(
            top: Radius.circular(AppRadius.xl),
          ),
          boxShadow: AppShadows.sheetTop,
        ),
        child: Padding(
          padding: EdgeInsets.only(bottom: bottomInset + safeBottom),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const SizedBox(height: AppSpacing.s8),
              Center(
                child: Container(
                  width: 36,
                  height: 4,
                  decoration: BoxDecoration(
                    color: HealthOsTokens.sheetHandle,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                  ),
                ),
              ),
              Flexible(
                child: Padding(
                  padding: padding,
                  child: child,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Hero metric glow orb (DESIGN.md Section 2.5 & 7.2): 240px radial glow orb
/// with optional gentle 6s breathing scale animation (disabled when motion is off).
class HealthOsGlowOrb extends StatefulWidget {
  const HealthOsGlowOrb({
    super.key,
    required this.value,
    required this.overline,
    required this.caption,
    this.size = 228,
    this.onTap,
  });

  final String value;
  final String overline;
  final String caption;
  final double size;
  final VoidCallback? onTap;

  @override
  State<HealthOsGlowOrb> createState() => _HealthOsGlowOrbState();
}

class _HealthOsGlowOrbState extends State<HealthOsGlowOrb>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: AppMotion.glowBreathing,
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final disableMotion = MediaQuery.of(context).disableAnimations ||
        !AppMotion.enableContinuousAnimations;
    if (disableMotion) {
      _controller.stop();
      _controller.value = 0;
    } else if (!_controller.isAnimating) {
      _controller.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

    return GestureDetector(
      onTap: widget.onTap,
      behavior: HitTestBehavior.opaque,
      child: AnimatedBuilder(
        animation: _controller,
        builder: (context, child) {
          final scale = 1.0 + (_controller.value * 0.04);
          return Transform.scale(scale: scale, child: child);
        },
        child: SizedBox(
          width: widget.size,
          height: widget.size,
          child: Stack(
            alignment: Alignment.center,
            children: [
              // Outer soft glow halo
              Container(
                width: widget.size,
                height: widget.size,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [
                      colors.glow.withValues(alpha: 0.92),
                      colors.glowOuter.withValues(alpha: 0.72),
                      colors.glowOuter.withValues(alpha: 0.24),
                      colors.glowOuter.withValues(alpha: 0.0),
                    ],
                    stops: const [0.0, 0.36, 0.66, 1.0],
                  ),
                  boxShadow: [
                    BoxShadow(
                      color: colors.glow.withValues(alpha: 0.32),
                      blurRadius: 48,
                      spreadRadius: 4,
                    ),
                  ],
                ),
              ),
              // Subtle translucent center disc for crisp display numeral contrast
              Container(
                width: widget.size * 0.64,
                height: widget.size * 0.64,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [
                      HealthOsTokens.bgSurface.withValues(alpha: 0.68),
                      colors.accentSoft.withValues(alpha: 0.25),
                      colors.glow.withValues(alpha: 0.0),
                    ],
                    stops: const [0.0, 0.72, 1.0],
                  ),
                ),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: AppSpacing.s16),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      widget.overline,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.labelMedium?.copyWith(
                        color: colors.textSecondary,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      widget.value,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.displayLarge?.copyWith(
                        color: colors.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      widget.caption.toUpperCase(),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.appText.labelSmall?.copyWith(
                        color: colors.textSecondary,
                        letterSpacing: 0.96,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Hairline text input styled per HealthOS Section 7.6 & 4.4.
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
    _ownsFocusNode = widget.focusNode == null;
    _focusNode = widget.focusNode ?? FocusNode();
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
      _ownsFocusNode = widget.focusNode == null;
      _focusNode = widget.focusNode ?? FocusNode();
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
            ? colors.accent
            : colors.border;
    final borderWidth = (hasError || isFocused) ? 1.5 : 1.0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (widget.label != null && widget.label!.isNotEmpty) ...[
          Text(
            widget.label!,
            style: context.appText.titleSmall?.copyWith(
              color: colors.textPrimary,
              fontWeight: FontWeight.w500,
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
            borderRadius: BorderRadius.circular(AppRadius.sm),
            border: Border.all(color: borderColor, width: borderWidth),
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
                            ? colors.accent
                            : colors.textMuted,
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
                  cursorColor: colors.accent,
                  decoration: InputDecoration(
                    filled: false,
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

/// Calm HealthOS status chip (borderless soft tinted pill, radius 999).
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
        return StatusChip(
          key: key,
          label: strings.statusAssigned,
          variant: StatusChipVariant.assigned,
        );
      case 'in_review':
      case 'human_review':
      case 'human_review_restricted':
        return StatusChip(
          key: key,
          label: strings.statusPending,
          variant: StatusChipVariant.pending,
        );
      case 'reopened':
      case 'reopened_disputed':
        return StatusChip(
          key: key,
          label: strings.statusReopened,
          variant: StatusChipVariant.pending,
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
    final ({Color bg, Color fg, IconData fallbackIcon}) style = switch (variant) {
      StatusChipVariant.pending => (
          bg: const Color(0xFFFEF3C7),
          fg: const Color(0xFF92400E),
          fallbackIcon: LucideIcons.clock3,
        ),
      StatusChipVariant.assigned => (
          bg: HealthOsTokens.lav100,
          fg: HealthOsTokens.lav700,
          fallbackIcon: LucideIcons.userCheck,
        ),
      StatusChipVariant.inProgress => (
          bg: HealthOsTokens.blue100,
          fg: HealthOsTokens.blue800,
          fallbackIcon: LucideIcons.loader,
        ),
      StatusChipVariant.resolved => (
          bg: HealthOsTokens.green100,
          fg: HealthOsTokens.green700,
          fallbackIcon: LucideIcons.circleCheck,
        ),
      StatusChipVariant.severe => (
          bg: HealthOsTokens.dangerBg,
          fg: HealthOsTokens.danger,
          fallbackIcon: LucideIcons.triangleAlert,
        ),
      StatusChipVariant.neutral => (
          bg: HealthOsTokens.chipNeutralBg,
          fg: HealthOsTokens.ink600,
          fallbackIcon: LucideIcons.circleDot,
        ),
    };

    return Semantics(
      label: label,
      child: Container(
        height: 24,
        padding: const EdgeInsets.symmetric(horizontal: 10),
        decoration: BoxDecoration(
          color: style.bg,
          borderRadius: BorderRadius.circular(AppRadius.full),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon ?? style.fallbackIcon, size: 12, color: style.fg),
            const SizedBox(width: 5),
            Flexible(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: context.appText.labelMedium?.copyWith(
                  color: style.fg,
                  fontWeight: FontWeight.w500,
                  fontSize: 12,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Shimmer placeholder block for skeleton loading states.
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
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: AppMotion.shimmer,
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final disableMotion = MediaQuery.of(context).disableAnimations ||
        !AppMotion.enableContinuousAnimations;
    if (disableMotion) {
      _controller.stop();
    } else if (!_controller.isAnimating) {
      _controller.repeat();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableMotion = MediaQuery.of(context).disableAnimations ||
        !AppMotion.enableContinuousAnimations;
    if (disableMotion) {
      return Container(
        width: widget.width,
        height: widget.height,
        decoration: BoxDecoration(
          color: colors.surfaceAlt,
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
              begin: Alignment(-1.5 + (t * 3.0), 0),
              end: Alignment(-0.5 + (t * 3.0), 0),
              colors: [
                colors.surfaceAlt,
                colors.surface,
                colors.surfaceAlt,
              ],
            ),
          ),
        );
      },
    );
  }
}

/// HealthOS-inspired circular voice/agent emblem (32px default dark circle or
/// white action-orb variant with ink + orange acoustic arc per Section 6.3 & 7.11).
class Voice2FixLogoMark extends StatelessWidget {
  const Voice2FixLogoMark({
    super.key,
    this.size = 32,
    this.radius = AppRadius.full,
    this.inverted = false,
  });

  final double size;
  final double radius;

  /// False = dark `#2A2A2E` circle with white glyph + orange dot (headers/avatar).
  /// True = white `#FFFFFF` circle / transparent mark with `#1B1A1F` + `#F28A2E` strokes (dock State A).
  final bool inverted;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(radius),
      child: Container(
        width: size,
        height: size,
        color: HealthOsTokens.bgSurface,
        padding: EdgeInsets.all(size * 0.08),
        child: Image.asset(
          'assets/images/logo.png',
          fit: BoxFit.contain,
          errorBuilder: (_, __, ___) => const CustomPaint(
            painter: _VoiceMarkPainter(
              strokeColor: HealthOsTokens.ink900,
              accentColor: HealthOsTokens.orange500,
            ),
          ),
        ),
      ),
    );
  }
}

class _VoiceMarkPainter extends CustomPainter {
  const _VoiceMarkPainter({
    required this.strokeColor,
    required this.accentColor,
  });

  final Color strokeColor;
  final Color accentColor;

  @override
  void paint(Canvas canvas, Size size) {
    final s = size.shortestSide;
    final center = Offset(size.width / 2, size.height / 2);

    final strokePaint = Paint()
      ..color = strokeColor
      ..strokeWidth = math.max(1.8, s * 0.085)
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;

    // Minimalist HealthOS-inspired dual glyph + orange voice dot
    canvas.drawArc(
      Rect.fromCircle(center: center.translate(-s * 0.06, 0), radius: s * 0.22),
      -math.pi * 0.35,
      math.pi * 0.95,
      false,
      strokePaint,
    );
    canvas.drawLine(
      center.translate(-s * 0.16, -s * 0.10),
      center.translate(-s * 0.16, s * 0.10),
      strokePaint,
    );

    final accentPaint = Paint()
      ..color = accentColor
      ..style = PaintingStyle.fill;
    canvas.drawCircle(
      center.translate(s * 0.18, -s * 0.12),
      math.max(2.2, s * 0.095),
      accentPaint,
    );
  }

  @override
  bool shouldRepaint(covariant _VoiceMarkPainter oldDelegate) {
    return oldDelegate.strokeColor != strokeColor ||
        oldDelegate.accentColor != accentColor;
  }
}

/// HealthOS typography wordmark: clean DM Sans light + medium weight in `--ink-900`.
class Voice2FixWordmark extends StatelessWidget {
  const Voice2FixWordmark({super.key, this.fontSize = 28});

  final double fontSize;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final base = context.appText.displayMedium ?? const TextStyle();
    return RichText(
      maxLines: 1,
      overflow: TextOverflow.ellipsis,
      text: TextSpan(
        style: base.copyWith(
          fontSize: fontSize,
          height: 1.12,
          letterSpacing: -0.01 * fontSize,
          color: colors.textPrimary,
        ),
        children: const [
          TextSpan(
            text: 'Voice',
            style: TextStyle(fontWeight: FontWeight.w300),
          ),
          TextSpan(
            text: '2Fix',
            style: TextStyle(fontWeight: FontWeight.w500),
          ),
        ],
      ),
    );
  }
}

/// Calm pill language switch (`मराठी | English | हिंदी`).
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
    final items = <AppLanguage>[
      AppLanguage.mr,
      AppLanguage.en,
      AppLanguage.hi,
    ];

    return Semantics(
      container: true,
      label: AppStrings.of(selected).languageLabel,
      child: Container(
        padding: const EdgeInsets.all(AppSpacing.s4),
        decoration: BoxDecoration(
          color: colors.surfaceAlt,
          borderRadius: BorderRadius.circular(AppRadius.full),
        ),
        child: Row(
          children: items.map((lang) {
            final isSelected = lang == selected;
            return Expanded(
              child: InkWell(
                borderRadius: BorderRadius.circular(AppRadius.full),
                onTap: () {
                  HapticFeedback.selectionClick();
                  onSelected(lang);
                },
                child: AnimatedContainer(
                  duration: AppMotion.fast,
                  curve: AppMotion.easeOut,
                  constraints: const BoxConstraints(minHeight: 44),
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: isSelected ? colors.surface : Colors.transparent,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                    boxShadow: isSelected ? AppShadows.shadow1 : null,
                  ),
                  child: Text(
                    lang.nativeName,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.appText.bodyMedium?.copyWith(
                      fontWeight:
                          isSelected ? FontWeight.w600 : FontWeight.w400,
                      color: isSelected
                          ? colors.textPrimary
                          : colors.textSecondary,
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

/// Soft inline status/feedback banner (warm hairline, zero harsh fills).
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
    final ({Color bg, Color fg, IconData icon}) palette = switch (type) {
      FeedbackBannerType.error => (
          bg: colors.dangerBg,
          fg: colors.danger,
          icon: LucideIcons.circleAlert,
        ),
      FeedbackBannerType.info => (
          bg: colors.infoBg,
          fg: colors.info,
          icon: LucideIcons.info,
        ),
      FeedbackBannerType.success => (
          bg: colors.successBg,
          fg: colors.success,
          icon: LucideIcons.circleCheck,
        ),
    };

    return Semantics(
      liveRegion: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.s16,
          vertical: AppSpacing.s12,
        ),
        decoration: BoxDecoration(
          color: palette.bg,
          borderRadius: BorderRadius.circular(AppRadius.md),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(palette.icon, size: 18, color: palette.fg),
            const SizedBox(width: AppSpacing.s8),
            Expanded(
              child: Text(
                message,
                style: context.appText.bodyMedium?.copyWith(
                  color: palette.fg,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Dynamic text widget wired to `localeProvider` + `TranslationService`.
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

/// Selector chip styled per DESIGN.md Section 7.1 & 7.4: white pill 32px,
/// 1px hairline border, miniature logo mark + active language + chevronDown.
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
      label: strings.languageLabel,
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          borderRadius: BorderRadius.circular(AppRadius.full),
          onTap: () => _openLanguageSheet(context, ref),
          child: Container(
            height: 36,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: BorderRadius.circular(AppRadius.full),
              border: Border.all(color: colors.border),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Voice2FixLogoMark(size: 18, radius: 9),
                const SizedBox(width: 6),
                Text(
                  active.nativeName,
                  style: context.appText.labelMedium?.copyWith(
                    fontWeight: FontWeight.w500,
                    color: colors.textPrimary,
                  ),
                ),
                const SizedBox(width: 4),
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

  Future<void> _openLanguageSheet(BuildContext context, WidgetRef ref) async {
    final current = ref.read(localeProvider);
    final strings = AppStrings.of(current);

    final picked = await showModalBottomSheet<AppLanguage>(
      context: context,
      backgroundColor: Colors.transparent,
      barrierColor: HealthOsTokens.mauve500.withValues(alpha: 0.45),
      builder: (sheetCtx) {
        return HealthOsBottomSheetFrame(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                strings.languageLabel,
                style: sheetCtx.appText.titleLarge,
              ),
              const SizedBox(height: AppSpacing.s16),
              for (final lang in AppLanguage.values) ...[
                HealthOsCard(
                  radius: AppRadius.md,
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.s16,
                    vertical: AppSpacing.s12,
                  ),
                  color: lang == current
                      ? HealthOsTokens.lav100
                      : HealthOsTokens.bgSurface,
                  onTap: () => Navigator.of(sheetCtx).pop(lang),
                  child: Row(
                    children: [
                      Container(
                        width: 34,
                        height: 34,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: lang == current
                              ? HealthOsTokens.lav400
                              : HealthOsTokens.bgSurfaceMuted,
                          shape: BoxShape.circle,
                        ),
                        child: Text(
                          lang.shortChip,
                          style: sheetCtx.appText.labelMedium?.copyWith(
                            fontWeight: FontWeight.w600,
                            color: HealthOsTokens.ink900,
                          ),
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s12),
                      Expanded(
                        child: Text(
                          lang.nativeName,
                          style: sheetCtx.appText.titleMedium,
                        ),
                      ),
                      if (lang == current)
                        const Icon(
                          LucideIcons.check,
                          size: 18,
                          color: HealthOsTokens.lav700,
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.s8),
              ],
            ],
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

/// Lavender/warm hairline AI draft disclaimer badge + confidence readout.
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
    final pct = confidence != null
        ? (confidence! <= 1.0 ? confidence! * 100 : confidence!).round()
        : null;

    return Wrap(
      spacing: AppSpacing.s8,
      runSpacing: AppSpacing.s4,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        HealthOsChip(
          label: label,
          variant: HealthOsChipVariant.statusLavender,
          leadingIcon: LucideIcons.sparkles,
        ),
        if (pct != null && confidenceLabel != null)
          HealthOsChip(
            label: '$confidenceLabel $pct%',
            variant: HealthOsChipVariant.neutral,
          ),
      ],
    );
  }
}

/// Compact pill identifying timeline event actor (Citizen, Officer, AI System).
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
    final normalized = actor.trim().toUpperCase();
    final ({String label, Color bg, Color fg, IconData icon}) badge =
        switch (normalized) {
      'AI_SYSTEM' => (
          label: strings.actorAiLabel,
          bg: HealthOsTokens.lav100,
          fg: HealthOsTokens.lav700,
          icon: LucideIcons.bot,
        ),
      'HUMAN' || 'OFFICER' => (
          label: strings.actorHumanLabel,
          bg: HealthOsTokens.blue100,
          fg: HealthOsTokens.blue800,
          icon: LucideIcons.shieldCheck,
        ),
      'CITIZEN' => (
          label: strings.actorCitizenLabel,
          bg: HealthOsTokens.green100,
          fg: HealthOsTokens.green700,
          icon: LucideIcons.user,
        ),
      _ => (
          label: strings.actorDepartmentLabel,
          bg: HealthOsTokens.chipNeutralBg,
          fg: HealthOsTokens.ink600,
          icon: LucideIcons.cpu,
        ),
    };

    return Container(
      height: 24,
      padding: const EdgeInsets.symmetric(horizontal: 10),
      decoration: BoxDecoration(
        color: badge.bg,
        borderRadius: BorderRadius.circular(AppRadius.full),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(badge.icon, size: 12, color: badge.fg),
          const SizedBox(width: 5),
          Text(
            badge.label,
            style: context.appText.labelMedium?.copyWith(
              color: badge.fg,
              fontWeight: FontWeight.w500,
              fontSize: 12,
            ),
          ),
        ],
      ),
    );
  }
}

/// Circular 36px notification button with `#F2762E` unread indicator dot.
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
    return Tooltip(
      message: tooltip,
      child: Semantics(
        button: true,
        label: tooltip,
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: onPressed,
            borderRadius: BorderRadius.circular(AppRadius.full),
            child: Stack(
              clipBehavior: Clip.none,
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: colors.surfaceAlt,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(
                    LucideIcons.bell,
                    size: 18,
                    color: colors.emphasis,
                  ),
                ),
                if (unreadCount > 0)
                  Positioned(
                    right: 2,
                    top: 2,
                    child: Container(
                      width: 10,
                      height: 10,
                      decoration: BoxDecoration(
                        color: colors.orangeNotify,
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: colors.background,
                          width: 2,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Calm HealthOS empty-state card (borderless shadow-1 white card).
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
    return HealthOsCard(
      padding: const EdgeInsets.all(AppSpacing.s24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(
              color: colors.accentSoft,
              shape: BoxShape.circle,
            ),
            child: Icon(icon, size: 26, color: colors.accentInk),
          ),
          const SizedBox(height: AppSpacing.s16),
          Text(
            title,
            textAlign: TextAlign.center,
            style: context.appText.titleMedium,
          ),
          if (subtitle != null && subtitle!.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s8),
            Text(
              subtitle!,
              textAlign: TextAlign.center,
              style: context.appText.bodyMedium,
            ),
          ],
          if (actionLabel != null && onAction != null) ...[
            const SizedBox(height: AppSpacing.s20),
            SecondaryButton(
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

/// Calm inline error recovery card.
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
    return HealthOsCard(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(LucideIcons.wifiOff, size: 32, color: colors.danger),
          const SizedBox(height: AppSpacing.s12),
          Text(
            message,
            textAlign: TextAlign.center,
            style: context.appText.bodyMedium,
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

/// Skeleton loading placeholder matching the HealthOS Score Dashboard.
class DashboardSkeleton extends StatelessWidget {
  const DashboardSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.s20,
        AppSpacing.s16,
        AppSpacing.s20,
        AppSpacing.dockClearance,
      ),
      children: const [
        Center(
          child: SkeletonShimmerBox(
            width: 220,
            height: 220,
            borderRadius: 110,
          ),
        ),
        SizedBox(height: AppSpacing.s20),
        SkeletonShimmerBox(height: 28, borderRadius: 14),
        SizedBox(height: AppSpacing.s16),
        SkeletonShimmerBox(height: 112, borderRadius: AppRadius.lg),
        SizedBox(height: AppSpacing.s12),
        SkeletonShimmerBox(height: 92, borderRadius: AppRadius.lg),
        SizedBox(height: AppSpacing.s12),
        SkeletonShimmerBox(height: 92, borderRadius: AppRadius.lg),
      ],
    );
  }
}

/// Generic list skeleton used while lists load.
class ListSkeleton extends StatelessWidget {
  const ListSkeleton({super.key, this.count = 4});

  final int count;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: List.generate(count, (i) {
        return const Padding(
          padding: EdgeInsets.only(bottom: AppSpacing.s12),
          child: SkeletonShimmerBox(height: 88, borderRadius: AppRadius.lg),
        );
      }),
    );
  }
}
