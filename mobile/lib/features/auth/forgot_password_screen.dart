import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import 'auth_provider.dart';

enum _ResetStep { requestEmail, verifyAndReset, completed }

/// Two-step Email Password Reset screen:
/// 1. Request reset code via Brevo (`POST /api/auth/forgot-password`)
/// 2. Enter verification code + new password (`POST /api/auth/reset-password`)
class ForgotPasswordScreen extends ConsumerStatefulWidget {
  const ForgotPasswordScreen({
    super.key,
    this.initialEmail,
  });

  final String? initialEmail;

  @override
  ConsumerState<ForgotPasswordScreen> createState() =>
      _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends ConsumerState<ForgotPasswordScreen> {
  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _codeController = TextEditingController();
  final TextEditingController _newPasswordController = TextEditingController();
  final TextEditingController _confirmPasswordController =
      TextEditingController();

  final FocusNode _emailFocus = FocusNode();
  final FocusNode _codeFocus = FocusNode();
  final FocusNode _newPasswordFocus = FocusNode();
  final FocusNode _confirmFocus = FocusNode();

  _ResetStep _step = _ResetStep.requestEmail;
  bool _submittedStep1 = false;
  bool _submittedStep2 = false;
  bool _emailHadFocus = false;
  bool _codeHadFocus = false;
  bool _newPasswordHadFocus = false;
  bool _confirmHadFocus = false;
  bool _emailTouched = false;
  bool _codeTouched = false;
  bool _newPasswordTouched = false;
  bool _confirmTouched = false;
  bool _obscureCode = false;
  bool _obscureNew = true;
  bool _obscureConfirm = true;
  String? _infoBanner;
  int _cooldownSeconds = 0;
  Timer? _cooldownTimer;

  @override
  void initState() {
    super.initState();
    if (widget.initialEmail != null && widget.initialEmail!.isNotEmpty) {
      _emailController.text = widget.initialEmail!;
    }
    _emailFocus.addListener(_onEmailFocus);
    _codeFocus.addListener(_onCodeFocus);
    _newPasswordFocus.addListener(_onNewPasswordFocus);
    _confirmFocus.addListener(_onConfirmFocus);
  }

  void _onEmailFocus() {
    if (_emailFocus.hasFocus) {
      _emailHadFocus = true;
    } else if (_emailHadFocus && !_emailTouched) {
      setState(() => _emailTouched = true);
    }
  }

  void _onCodeFocus() {
    if (_codeFocus.hasFocus) {
      _codeHadFocus = true;
    } else if (_codeHadFocus && !_codeTouched) {
      setState(() => _codeTouched = true);
    }
  }

  void _onNewPasswordFocus() {
    if (_newPasswordFocus.hasFocus) {
      _newPasswordHadFocus = true;
    } else if (_newPasswordHadFocus && !_newPasswordTouched) {
      setState(() => _newPasswordTouched = true);
    }
  }

  void _onConfirmFocus() {
    if (_confirmFocus.hasFocus) {
      _confirmHadFocus = true;
    } else if (_confirmHadFocus && !_confirmTouched) {
      setState(() => _confirmTouched = true);
    }
  }

  @override
  void dispose() {
    _emailFocus.removeListener(_onEmailFocus);
    _codeFocus.removeListener(_onCodeFocus);
    _newPasswordFocus.removeListener(_onNewPasswordFocus);
    _confirmFocus.removeListener(_onConfirmFocus);
    _cooldownTimer?.cancel();
    _emailController.dispose();
    _codeController.dispose();
    _newPasswordController.dispose();
    _confirmPasswordController.dispose();
    _emailFocus.dispose();
    _codeFocus.dispose();
    _newPasswordFocus.dispose();
    _confirmFocus.dispose();
    super.dispose();
  }

  void _startCooldown() {
    _cooldownTimer?.cancel();
    setState(() => _cooldownSeconds = 30);
    _cooldownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      if (_cooldownSeconds <= 1) {
        timer.cancel();
        setState(() => _cooldownSeconds = 0);
      } else {
        setState(() => _cooldownSeconds -= 1);
      }
    });
  }

  String? _validateEmail(AppStrings strings) {
    final value = _emailController.text.trim();
    if (value.isEmpty) return strings.errEmailRequired;
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(value)) {
      return strings.errEmailInvalid;
    }
    return null;
  }

  String? _validateCode(AppStrings strings) {
    final value = _codeController.text.trim();
    if (value.isEmpty) return strings.errCodeRequired;
    if (value.length < 4) return strings.errCodeInvalid;
    return null;
  }

  String? _validateNewPassword(AppStrings strings) {
    final value = _newPasswordController.text;
    if (value.isEmpty) return strings.errPasswordRequired;
    if (value.length < 8) return strings.errPasswordMinLength;
    return null;
  }

  String? _validateConfirmPassword(AppStrings strings) {
    final value = _confirmPasswordController.text;
    if (value.isEmpty) return strings.errConfirmPasswordRequired;
    if (value != _newPasswordController.text) {
      return strings.errPasswordMismatch;
    }
    return null;
  }

  Future<void> _sendCode({bool isResend = false}) async {
    FocusScope.of(context).unfocus();
    setState(() => _submittedStep1 = true);

    final strings = ref.read(stringsProvider);
    if (_validateEmail(strings) != null) return;

    final email = _emailController.text.trim();
    final result = await ref
        .read(authProvider.notifier)
        .forgotPassword(email: email);

    if (!mounted || !result.success) return;

    _startCooldown();
    setState(() {
      _step = _ResetStep.verifyAndReset;
      _infoBanner =
          'If an account exists for $email, a verification code has been sent. Check your inbox or spam folder.';
      if (!isResend) {
        _submittedStep2 = false;
        _codeHadFocus = false;
        _newPasswordHadFocus = false;
        _confirmHadFocus = false;
        _codeTouched = false;
        _newPasswordTouched = false;
        _confirmTouched = false;
      }
    });
  }

  void _jumpToCodeEntry() {
    setState(() => _submittedStep1 = true);
    final strings = ref.read(stringsProvider);
    if (_validateEmail(strings) != null) return;
    ref.read(authProvider.notifier).clearError();
    setState(() {
      _step = _ResetStep.verifyAndReset;
      _infoBanner = null;
    });
  }

  Future<void> _submitReset() async {
    FocusScope.of(context).unfocus();
    setState(() => _submittedStep2 = true);

    final strings = ref.read(stringsProvider);
    final hasErrors = _validateCode(strings) != null ||
        _validateNewPassword(strings) != null ||
        _validateConfirmPassword(strings) != null;
    if (hasErrors) return;

    final ok = await ref.read(authProvider.notifier).resetPassword(
          email: _emailController.text.trim(),
          code: _codeController.text.trim(),
          newPassword: _newPasswordController.text,
        );

    if (!mounted || !ok) return;
    _cooldownTimer?.cancel();
    setState(() => _step = _ResetStep.completed);
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final language = ref.watch(localeProvider);
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    return HealthOsScreenBackground(
      accent: AppScreenAccent.blue,
      child: Scaffold(
        backgroundColor: Colors.transparent,
        body: SafeArea(
          child: LayoutBuilder(
            builder: (context, constraints) {
              return SingleChildScrollView(
                keyboardDismissBehavior:
                    ScrollViewKeyboardDismissBehavior.onDrag,
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.s24,
                  vertical: AppSpacing.s16,
                ),
                child: ConstrainedBox(
                  constraints: BoxConstraints(
                    minHeight: (constraints.maxHeight - AppSpacing.s32)
                        .clamp(0, double.infinity),
                  ),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(
                        maxWidth: AppSpacing.maxMobileWidth,
                      ),
                      child: Column(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Row(
                              children: [
                                IconButton(
                                  tooltip: strings.backLabel,
                                  constraints: const BoxConstraints(
                                    minWidth: AppSpacing.minTouchTarget,
                                    minHeight: AppSpacing.minTouchTarget,
                                  ),
                                  onPressed: authState.isLoading
                                      ? null
                                      : () {
                                          ref
                                              .read(authProvider.notifier)
                                              .clearError();
                                          if (_step ==
                                              _ResetStep.verifyAndReset) {
                                            setState(() {
                                              _step = _ResetStep.requestEmail;
                                            });
                                          } else if (context.canPop()) {
                                            context.pop();
                                          } else {
                                            context.go('/login');
                                          }
                                        },
                                  icon: Icon(
                                    LucideIcons.arrowLeft,
                                    size: 20,
                                    color: colors.textPrimary,
                                  ),
                                ),
                                const Spacer(),
                                if (_step != _ResetStep.completed)
                                  _StepProgressPills(
                                    currentStep:
                                        _step == _ResetStep.requestEmail ? 1 : 2,
                                  ),
                                const Spacer(),
                                const SizedBox(
                                  width: AppSpacing.minTouchTarget,
                                ),
                              ],
                            ),
                            const SizedBox(height: AppSpacing.s24),
                            if (_step == _ResetStep.requestEmail)
                              _buildStep1(context, colors, strings, authState)
                            else if (_step == _ResetStep.verifyAndReset)
                              _buildStep2(context, colors, strings, authState)
                            else
                              _buildCompleted(context, colors, strings),
                          ],
                        ),
                        Padding(
                          padding: const EdgeInsets.only(
                            top: AppSpacing.s24,
                            bottom: AppSpacing.s8,
                          ),
                          child: LanguageSegmentedSwitch(
                            selected: language,
                            onSelected: (lang) {
                              ref
                                  .read(localeProvider.notifier)
                                  .setLanguage(lang);
                            },
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            );
          },
        ),
      ),
    ),
  );
  }

  Widget _buildStep1(
    BuildContext context,
    AppColors colors,
    AppStrings strings,
    AuthState authState,
  ) {
    final emailErr = (_submittedStep1 || _emailTouched)
        ? _validateEmail(strings) ?? authState.fieldErrors['email']
        : authState.fieldErrors['email'];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Center(
          child: Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(
              color: colors.primaryLight,
              borderRadius: BorderRadius.circular(AppRadius.lg),
            ),
            child: Icon(
              LucideIcons.keyRound,
              size: 26,
              color: colors.primary,
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.s16),
        Text(
          strings.resetPasswordTitle,
          textAlign: TextAlign.center,
          style: context.appText.headlineSmall,
        ),
        const SizedBox(height: AppSpacing.s8),
        Text(
          strings.resetStep1Subtitle,
          textAlign: TextAlign.center,
          style: context.appText.bodyMedium,
        ),
        const SizedBox(height: AppSpacing.s24),
        if (authState.errorMessage != null) ...[
          FeedbackBanner(
            message: authState.errorMessage!,
            type: FeedbackBannerType.error,
          ),
          const SizedBox(height: AppSpacing.s16),
        ],
        AppTextField(
          controller: _emailController,
          focusNode: _emailFocus,
          label: strings.emailLabel,
          hintText: strings.emailHint,
          errorText: emailErr,
          prefixIcon: LucideIcons.mail,
          keyboardType: TextInputType.emailAddress,
          textInputAction: TextInputAction.done,
          autofillHints: const <String>[AutofillHints.email],
          enabled: !authState.isLoading,
          onChanged: (_) {
            ref.read(authProvider.notifier).clearError();
            if (_submittedStep1 || _emailTouched) setState(() {});
          },
          onSubmitted: (_) => _sendCode(),
        ),
        const SizedBox(height: AppSpacing.s20),
        PrimaryButton(
          label: strings.sendResetCodeButton,
          trailingIcon: LucideIcons.arrowRight,
          isLoading: authState.isLoading,
          onPressed: _sendCode,
        ),
        const SizedBox(height: AppSpacing.s12),
        Center(
          child: TextButton(
            style: TextButton.styleFrom(
              minimumSize: const Size(0, AppSpacing.minTouchTarget),
            ),
            onPressed: authState.isLoading ? null : _jumpToCodeEntry,
            child: Text(
              strings.alreadyHaveCodeAction,
              style: context.appText.bodyMedium?.copyWith(
                color: colors.primary,
                fontWeight: FontWeight.w600,
                fontSize: 13,
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildStep2(
    BuildContext context,
    AppColors colors,
    AppStrings strings,
    AuthState authState,
  ) {
    final codeErr = (_submittedStep2 || _codeTouched)
        ? _validateCode(strings) ?? authState.fieldErrors['code']
        : authState.fieldErrors['code'];
    final newPassErr = (_submittedStep2 || _newPasswordTouched)
        ? _validateNewPassword(strings) ??
            authState.fieldErrors['new_password']
        : authState.fieldErrors['new_password'];
    final confirmErr = (_submittedStep2 || _confirmTouched)
        ? _validateConfirmPassword(strings)
        : null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          strings.resetPasswordTitle,
          textAlign: TextAlign.center,
          style: context.appText.headlineSmall,
        ),
        const SizedBox(height: AppSpacing.s8),
        Text(
          strings.resetStep2Subtitle,
          textAlign: TextAlign.center,
          style: context.appText.bodyMedium,
        ),
        const SizedBox(height: AppSpacing.s16),
        if (_infoBanner != null) ...[
          FeedbackBanner(
            message: _infoBanner!,
            type: FeedbackBannerType.info,
          ),
          const SizedBox(height: AppSpacing.s12),
        ],
        Container(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.s16,
            vertical: AppSpacing.s12,
          ),
          decoration: BoxDecoration(
            color: colors.surface,
            borderRadius: BorderRadius.circular(AppRadius.md),
            boxShadow: AppShadows.shadow1,
          ),
          child: Row(
            children: [
              Icon(LucideIcons.mail, size: 16, color: colors.textSecondary),
              const SizedBox(width: AppSpacing.s8),
              Expanded(
                child: Text(
                  _emailController.text.trim(),
                  overflow: TextOverflow.ellipsis,
                  style: context.appText.bodyMedium?.copyWith(
                    color: colors.textPrimary,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
              TextButton(
                style: TextButton.styleFrom(
                  minimumSize: const Size(
                    AppSpacing.minTouchTarget,
                    AppSpacing.minTouchTarget,
                  ),
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.s8,
                  ),
                ),
                onPressed: authState.isLoading
                    ? null
                    : () {
                        ref.read(authProvider.notifier).clearError();
                        setState(() => _step = _ResetStep.requestEmail);
                      },
                child: Text(
                  strings.changeEmailAction,
                  style: context.appText.bodySmall?.copyWith(
                    color: colors.primary,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s16),
        if (authState.errorMessage != null) ...[
          FeedbackBanner(
            message: authState.errorMessage!,
            type: FeedbackBannerType.error,
          ),
          const SizedBox(height: AppSpacing.s16),
        ],
        AutofillGroup(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              AppTextField(
                controller: _codeController,
                focusNode: _codeFocus,
                label: strings.verificationCodeLabel,
                hintText: strings.verificationCodeHint,
                errorText: codeErr,
                prefixIcon: LucideIcons.shieldCheck,
                obscureText: _obscureCode,
                keyboardType: TextInputType.text,
                textInputAction: TextInputAction.next,
                autofillHints: const <String>[AutofillHints.oneTimeCode],
                inputFormatters: const <TextInputFormatter>[
                  _ResetCodeInputFormatter(),
                ],
                enabled: !authState.isLoading,
                onChanged: (_) {
                  ref.read(authProvider.notifier).clearError();
                  if (_submittedStep2 || _codeTouched) setState(() {});
                },
                onSubmitted: (_) => _newPasswordFocus.requestFocus(),
                suffix: IconButton(
                  tooltip: _obscureCode ? 'Show code' : 'Hide code',
                  constraints: const BoxConstraints(
                    minWidth: AppSpacing.minTouchTarget,
                    minHeight: AppSpacing.minTouchTarget,
                  ),
                  icon: Icon(
                    _obscureCode ? LucideIcons.eye : LucideIcons.eyeOff,
                    size: 18,
                    color: colors.textSecondary,
                  ),
                  onPressed: () =>
                      setState(() => _obscureCode = !_obscureCode),
                ),
              ),
              const SizedBox(height: AppSpacing.s16),
              AppTextField(
                controller: _newPasswordController,
                focusNode: _newPasswordFocus,
                label: strings.newPasswordLabel,
                hintText: strings.passwordHint,
                helperText: strings.passwordRuleHint,
                errorText: newPassErr,
                prefixIcon: LucideIcons.lock,
                obscureText: _obscureNew,
                textInputAction: TextInputAction.next,
                autofillHints: const <String>[AutofillHints.newPassword],
                enabled: !authState.isLoading,
                onChanged: (_) {
                  ref.read(authProvider.notifier).clearError();
                  if (_submittedStep2 ||
                      _newPasswordTouched ||
                      _confirmTouched) {
                    setState(() {});
                  }
                },
                onSubmitted: (_) => _confirmFocus.requestFocus(),
                suffix: IconButton(
                  tooltip: _obscureNew
                      ? strings.showPasswordLabel
                      : strings.hidePasswordLabel,
                  constraints: const BoxConstraints(
                    minWidth: AppSpacing.minTouchTarget,
                    minHeight: AppSpacing.minTouchTarget,
                  ),
                  icon: Icon(
                    _obscureNew ? LucideIcons.eye : LucideIcons.eyeOff,
                    size: 18,
                    color: colors.textSecondary,
                  ),
                  onPressed: () => setState(() => _obscureNew = !_obscureNew),
                ),
              ),
              const SizedBox(height: AppSpacing.s16),
              AppTextField(
                controller: _confirmPasswordController,
                focusNode: _confirmFocus,
                label: strings.confirmNewPasswordLabel,
                hintText: strings.confirmPasswordHint,
                errorText: confirmErr,
                prefixIcon: LucideIcons.lock,
                obscureText: _obscureConfirm,
                textInputAction: TextInputAction.done,
                autofillHints: const <String>[AutofillHints.newPassword],
                enabled: !authState.isLoading,
                onChanged: (_) {
                  ref.read(authProvider.notifier).clearError();
                  if (_submittedStep2 || _confirmTouched) setState(() {});
                },
                onSubmitted: (_) => _submitReset(),
                suffix: IconButton(
                  tooltip: _obscureConfirm
                      ? strings.showPasswordLabel
                      : strings.hidePasswordLabel,
                  constraints: const BoxConstraints(
                    minWidth: AppSpacing.minTouchTarget,
                    minHeight: AppSpacing.minTouchTarget,
                  ),
                  icon: Icon(
                    _obscureConfirm ? LucideIcons.eye : LucideIcons.eyeOff,
                    size: 18,
                    color: colors.textSecondary,
                  ),
                  onPressed: () =>
                      setState(() => _obscureConfirm = !_obscureConfirm),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.s20),
        PrimaryButton(
          label: strings.updatePasswordButton,
          leadingIcon: LucideIcons.check,
          isLoading: authState.isLoading,
          onPressed: _submitReset,
        ),
        const SizedBox(height: AppSpacing.s12),
        Center(
          child: TextButton.icon(
            style: TextButton.styleFrom(
              minimumSize: const Size(0, AppSpacing.minTouchTarget),
            ),
            onPressed: authState.isLoading || _cooldownSeconds > 0
                ? null
                : () => _sendCode(isResend: true),
            icon: Icon(
              LucideIcons.refreshCw,
              size: 16,
              color: _cooldownSeconds > 0
                  ? colors.textDisabled
                  : colors.primary,
            ),
            label: Text(
              _cooldownSeconds > 0
                  ? strings.resendCooldown(_cooldownSeconds)
                  : strings.resendCodeButton,
              style: context.appText.bodyMedium?.copyWith(
                color: _cooldownSeconds > 0
                    ? colors.textDisabled
                    : colors.primary,
                fontWeight: FontWeight.w600,
                fontSize: 13,
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildCompleted(
    BuildContext context,
    AppColors colors,
    AppStrings strings,
  ) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: AppSpacing.s24),
        Center(
          child: Container(
            width: 64,
            height: 64,
            decoration: BoxDecoration(
              color: colors.successBg,
              shape: BoxShape.circle,
            ),
            child: Icon(
              LucideIcons.circleCheck,
              size: 32,
              color: colors.success,
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.s20),
        Text(
          strings.passwordUpdatedTitle,
          textAlign: TextAlign.center,
          style: context.appText.headlineSmall,
        ),
        const SizedBox(height: AppSpacing.s8),
        Text(
          strings.passwordUpdatedBody,
          textAlign: TextAlign.center,
          style: context.appText.bodyMedium,
        ),
        const SizedBox(height: AppSpacing.s24),
        PrimaryButton(
          label: strings.backToSignIn,
          trailingIcon: LucideIcons.arrowRight,
          onPressed: () => context.go('/login'),
        ),
      ],
    );
  }
}

class _StepProgressPills extends StatelessWidget {
  const _StepProgressPills({required this.currentStep});

  final int currentStep;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        _pill(colors, active: currentStep >= 1),
        const SizedBox(width: AppSpacing.s8),
        _pill(colors, active: currentStep >= 2),
      ],
    );
  }

  Widget _pill(AppColors colors, {required bool active}) {
    return AnimatedContainer(
      duration: AppMotion.fast,
      width: active ? 28 : 16,
      height: 6,
      decoration: BoxDecoration(
        color: active ? colors.emphasis : colors.border,
        borderRadius: BorderRadius.circular(AppRadius.full),
      ),
    );
  }
}

/// Strips whitespace (and hyphens from pasted numeric OTPs) while preserving
/// valid alphanumeric reset tokens up to 64 characters.
class _ResetCodeInputFormatter extends TextInputFormatter {
  const _ResetCodeInputFormatter();

  @override
  TextEditingValue formatEditUpdate(
    TextEditingValue oldValue,
    TextEditingValue newValue,
  ) {
    var cleaned = newValue.text.replaceAll(RegExp(r'\s+'), '');
    final withoutHyphens = cleaned.replaceAll('-', '');
    if (RegExp(r'^[0-9]+$').hasMatch(withoutHyphens)) {
      cleaned = withoutHyphens;
    }
    if (cleaned.length > 64) {
      cleaned = cleaned.substring(0, 64);
    }
    return TextEditingValue(
      text: cleaned,
      selection: TextSelection.collapsed(offset: cleaned.length),
    );
  }
}
