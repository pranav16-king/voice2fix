import 'package:flutter/gestures.dart';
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

/// Citizen registration screen enforcing all 4 mandatory fields:
/// `full_name`, `email`, `mobile_number` (10-15 digits), `password` (>= 8 chars),
/// confirm password match, and Terms & Privacy acceptance.
class RegisterScreen extends ConsumerStatefulWidget {
  const RegisterScreen({super.key});

  @override
  ConsumerState<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends ConsumerState<RegisterScreen> {
  final TextEditingController _fullNameController = TextEditingController();
  final TextEditingController _mobileController = TextEditingController();
  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final TextEditingController _confirmController = TextEditingController();

  final FocusNode _fullNameFocus = FocusNode();
  final FocusNode _mobileFocus = FocusNode();
  final FocusNode _emailFocus = FocusNode();
  final FocusNode _passwordFocus = FocusNode();
  final FocusNode _confirmFocus = FocusNode();

  bool _obscurePassword = true;
  bool _obscureConfirm = true;
  bool _termsAccepted = false;
  bool _submittedOnce = false;

  bool _fullNameHadFocus = false;
  bool _mobileHadFocus = false;
  bool _emailHadFocus = false;
  bool _passwordHadFocus = false;
  bool _confirmHadFocus = false;

  bool _fullNameTouched = false;
  bool _mobileTouched = false;
  bool _emailTouched = false;
  bool _passwordTouched = false;
  bool _confirmTouched = false;

  late final TapGestureRecognizer _termsTapRecognizer;
  late final TapGestureRecognizer _privacyTapRecognizer;

  @override
  void initState() {
    super.initState();
    _termsTapRecognizer = TapGestureRecognizer()..onTap = _showTermsSheet;
    _privacyTapRecognizer = TapGestureRecognizer()..onTap = _showTermsSheet;
    _fullNameFocus.addListener(_onFullNameFocus);
    _mobileFocus.addListener(_onMobileFocus);
    _emailFocus.addListener(_onEmailFocus);
    _passwordFocus.addListener(_onPasswordFocus);
    _confirmFocus.addListener(_onConfirmFocus);
  }

  void _onFullNameFocus() {
    if (_fullNameFocus.hasFocus) {
      _fullNameHadFocus = true;
    } else if (_fullNameHadFocus && !_fullNameTouched) {
      setState(() => _fullNameTouched = true);
    }
  }

  void _onMobileFocus() {
    if (_mobileFocus.hasFocus) {
      _mobileHadFocus = true;
    } else if (_mobileHadFocus && !_mobileTouched) {
      setState(() => _mobileTouched = true);
    }
  }

  void _onEmailFocus() {
    if (_emailFocus.hasFocus) {
      _emailHadFocus = true;
    } else if (_emailHadFocus && !_emailTouched) {
      setState(() => _emailTouched = true);
    }
  }

  void _onPasswordFocus() {
    if (_passwordFocus.hasFocus) {
      _passwordHadFocus = true;
    } else if (_passwordHadFocus && !_passwordTouched) {
      setState(() => _passwordTouched = true);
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
    _fullNameFocus.removeListener(_onFullNameFocus);
    _mobileFocus.removeListener(_onMobileFocus);
    _emailFocus.removeListener(_onEmailFocus);
    _passwordFocus.removeListener(_onPasswordFocus);
    _confirmFocus.removeListener(_onConfirmFocus);
    _termsTapRecognizer.dispose();
    _privacyTapRecognizer.dispose();
    _fullNameController.dispose();
    _mobileController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _confirmController.dispose();
    _fullNameFocus.dispose();
    _mobileFocus.dispose();
    _emailFocus.dispose();
    _passwordFocus.dispose();
    _confirmFocus.dispose();
    super.dispose();
  }

  String? _validateFullName(AppStrings strings) {
    final value = _fullNameController.text.trim();
    if (value.isEmpty) return strings.errFullNameRequired;
    if (value.length < 2) return strings.errFullNameTooShort;
    return null;
  }

  String? _validateMobile(AppStrings strings) {
    final raw = _mobileController.text.trim();
    if (raw.isEmpty) return strings.errMobileRequired;
    final stripped = raw.replaceAll(RegExp(r'[\s\-()]'), '');
    final digitsOnly = stripped.startsWith('+') ? stripped.substring(1) : stripped;
    if (!RegExp(r'^[0-9]{10,15}$').hasMatch(digitsOnly)) {
      return strings.errMobileInvalid;
    }
    return null;
  }

  String? _validateEmail(AppStrings strings) {
    final value = _emailController.text.trim();
    if (value.isEmpty) return strings.errEmailRequired;
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(value)) {
      return strings.errEmailInvalid;
    }
    return null;
  }

  String? _validatePassword(AppStrings strings) {
    final value = _passwordController.text;
    if (value.isEmpty) return strings.errPasswordRequired;
    if (value.length < 8) return strings.errPasswordMinLength;
    return null;
  }

  String? _validateConfirmPassword(AppStrings strings) {
    final value = _confirmController.text;
    if (value.isEmpty) return strings.errConfirmPasswordRequired;
    if (value != _passwordController.text) return strings.errPasswordMismatch;
    return null;
  }

  String? _validateTerms(AppStrings strings) {
    if (!_termsAccepted) return strings.errTermsRequired;
    return null;
  }

  void _showTermsSheet() {
    final colors = context.appColors;
    final strings = ref.read(stringsProvider);
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) {
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.s24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Center(
                  child: Container(
                    width: 36,
                    height: 4,
                    decoration: BoxDecoration(
                      color: colors.border,
                      borderRadius: BorderRadius.circular(AppRadius.full),
                    ),
                  ),
                ),
                const SizedBox(height: AppSpacing.s16),
                Text(
                  '${strings.termsLink} & ${strings.privacyLink}',
                  style: context.appText.titleLarge,
                ),
                const SizedBox(height: AppSpacing.s12),
                Text(
                  strings.termsSheetBody,
                  style: context.appText.bodyLarge?.copyWith(
                    color: colors.textSecondary,
                  ),
                ),
                const SizedBox(height: AppSpacing.s24),
                PrimaryButton(
                  label: strings.closeLabel,
                  onPressed: () => Navigator.of(ctx).pop(),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    setState(() => _submittedOnce = true);

    final strings = ref.read(stringsProvider);
    final errors = <String?>[
      _validateFullName(strings),
      _validateMobile(strings),
      _validateEmail(strings),
      _validatePassword(strings),
      _validateConfirmPassword(strings),
      _validateTerms(strings),
    ];

    if (errors.any((e) => e != null)) {
      return;
    }

    final ok = await ref.read(authProvider.notifier).register(
          fullName: _fullNameController.text.trim(),
          email: _emailController.text.trim(),
          mobileNumber: _mobileController.text.trim(),
          password: _passwordController.text,
          preferredLanguage: ref.read(localeProvider).code,
        );

    if (!mounted || !ok) return;
    context.go('/app');
  }

  void _onFieldChanged({bool touched = false}) {
    ref.read(authProvider.notifier).clearError();
    if (_submittedOnce || touched) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final language = ref.watch(localeProvider);
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    final fullNameErr = (_submittedOnce || _fullNameTouched)
        ? _validateFullName(strings) ?? authState.fieldErrors['full_name']
        : authState.fieldErrors['full_name'];
    final mobileErr = (_submittedOnce || _mobileTouched)
        ? _validateMobile(strings) ?? authState.fieldErrors['mobile_number']
        : authState.fieldErrors['mobile_number'];
    final emailErr = (_submittedOnce || _emailTouched)
        ? _validateEmail(strings) ?? authState.fieldErrors['email']
        : authState.fieldErrors['email'];
    final passwordErr = (_submittedOnce || _passwordTouched)
        ? _validatePassword(strings) ?? authState.fieldErrors['password']
        : authState.fieldErrors['password'];
    final confirmErr = (_submittedOnce || _confirmTouched)
        ? _validateConfirmPassword(strings)
        : null;
    final termsErr = _submittedOnce ? _validateTerms(strings) : null;

    return HealthOsScreenBackground(
      accent: AppScreenAccent.blue,
      child: Scaffold(
        backgroundColor: Colors.transparent,
        body: SafeArea(
          child: SingleChildScrollView(
            keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.s24,
              vertical: AppSpacing.s16,
            ),
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(
                  maxWidth: AppSpacing.maxMobileWidth,
                ),
                child: Column(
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
                                ref.read(authProvider.notifier).clearError();
                                if (context.canPop()) {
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
                      const Voice2FixLogoMark(size: 52, radius: AppRadius.md),
                      const Spacer(),
                      const SizedBox(width: AppSpacing.minTouchTarget),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.s12),
                  const Voice2FixWordmark(fontSize: 22),
                  const SizedBox(height: AppSpacing.s16),
                  Text(
                    strings.createAccountTitle,
                    textAlign: TextAlign.center,
                    style: context.appText.headlineSmall,
                  ),
                  const SizedBox(height: AppSpacing.s4),
                  Text(
                    strings.createAccountSubtitle,
                    textAlign: TextAlign.center,
                    style: context.appText.bodyMedium,
                  ),
                  const SizedBox(height: AppSpacing.s20),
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
                          controller: _fullNameController,
                          focusNode: _fullNameFocus,
                          label: strings.fullNameLabel,
                          hintText: strings.fullNameHint,
                          errorText: fullNameErr,
                          prefixIcon: LucideIcons.user,
                          keyboardType: TextInputType.name,
                          textCapitalization: TextCapitalization.words,
                          textInputAction: TextInputAction.next,
                          autofillHints: const <String>[AutofillHints.name],
                          enabled: !authState.isLoading,
                          onChanged: (_) =>
                              _onFieldChanged(touched: _fullNameTouched),
                          onSubmitted: (_) => _mobileFocus.requestFocus(),
                        ),
                        const SizedBox(height: AppSpacing.s16),
                        AppTextField(
                          controller: _mobileController,
                          focusNode: _mobileFocus,
                          label: strings.mobileLabel,
                          hintText: strings.mobileHint,
                          errorText: mobileErr,
                          prefixIcon: LucideIcons.phone,
                          keyboardType: TextInputType.phone,
                          textInputAction: TextInputAction.next,
                          autofillHints: const <String>[
                            AutofillHints.telephoneNumber,
                          ],
                          inputFormatters: <TextInputFormatter>[
                            FilteringTextInputFormatter.allow(
                              RegExp(r'[0-9+\s\-()]'),
                            ),
                            LengthLimitingTextInputFormatter(20),
                          ],
                          enabled: !authState.isLoading,
                          onChanged: (_) =>
                              _onFieldChanged(touched: _mobileTouched),
                          onSubmitted: (_) => _emailFocus.requestFocus(),
                        ),
                        const SizedBox(height: AppSpacing.s16),
                        AppTextField(
                          controller: _emailController,
                          focusNode: _emailFocus,
                          label: strings.emailLabel,
                          hintText: strings.emailHint,
                          errorText: emailErr,
                          prefixIcon: LucideIcons.mail,
                          keyboardType: TextInputType.emailAddress,
                          textInputAction: TextInputAction.next,
                          autofillHints: const <String>[AutofillHints.email],
                          enabled: !authState.isLoading,
                          onChanged: (_) =>
                              _onFieldChanged(touched: _emailTouched),
                          onSubmitted: (_) => _passwordFocus.requestFocus(),
                        ),
                        const SizedBox(height: AppSpacing.s16),
                        AppTextField(
                          controller: _passwordController,
                          focusNode: _passwordFocus,
                          label: strings.passwordLabel,
                          hintText: strings.passwordHint,
                          helperText: strings.passwordRuleHint,
                          errorText: passwordErr,
                          prefixIcon: LucideIcons.lock,
                          obscureText: _obscurePassword,
                          textInputAction: TextInputAction.next,
                          autofillHints: const <String>[
                            AutofillHints.newPassword,
                          ],
                          enabled: !authState.isLoading,
                          onChanged: (_) => _onFieldChanged(
                            touched: _passwordTouched || _confirmTouched,
                          ),
                          onSubmitted: (_) => _confirmFocus.requestFocus(),
                          suffix: IconButton(
                            tooltip: _obscurePassword
                                ? strings.showPasswordLabel
                                : strings.hidePasswordLabel,
                            constraints: const BoxConstraints(
                              minWidth: AppSpacing.minTouchTarget,
                              minHeight: AppSpacing.minTouchTarget,
                            ),
                            icon: Icon(
                              _obscurePassword
                                  ? LucideIcons.eye
                                  : LucideIcons.eyeOff,
                              size: 18,
                              color: colors.textSecondary,
                            ),
                            onPressed: () {
                              setState(() {
                                _obscurePassword = !_obscurePassword;
                              });
                            },
                          ),
                        ),
                        const SizedBox(height: AppSpacing.s16),
                        AppTextField(
                          controller: _confirmController,
                          focusNode: _confirmFocus,
                          label: strings.confirmPasswordLabel,
                          hintText: strings.confirmPasswordHint,
                          errorText: confirmErr,
                          prefixIcon: LucideIcons.lock,
                          obscureText: _obscureConfirm,
                          textInputAction: TextInputAction.done,
                          autofillHints: const <String>[
                            AutofillHints.newPassword,
                          ],
                          enabled: !authState.isLoading,
                          onChanged: (_) =>
                              _onFieldChanged(touched: _confirmTouched),
                          onSubmitted: (_) => _submit(),
                          suffix: IconButton(
                            tooltip: _obscureConfirm
                                ? strings.showPasswordLabel
                                : strings.hidePasswordLabel,
                            constraints: const BoxConstraints(
                              minWidth: AppSpacing.minTouchTarget,
                              minHeight: AppSpacing.minTouchTarget,
                            ),
                            icon: Icon(
                              _obscureConfirm
                                  ? LucideIcons.eye
                                  : LucideIcons.eyeOff,
                              size: 18,
                              color: colors.textSecondary,
                            ),
                            onPressed: () {
                              setState(() {
                                _obscureConfirm = !_obscureConfirm;
                              });
                            },
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.s12),
                  InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.sm),
                    onTap: authState.isLoading
                        ? null
                        : () {
                            setState(() {
                              _termsAccepted = !_termsAccepted;
                            });
                          },
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(
                        minHeight: AppSpacing.minTouchTarget,
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: AppSpacing.s4,
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.center,
                          children: [
                            SizedBox(
                              width: 20,
                              height: 20,
                              child: Checkbox(
                                value: _termsAccepted,
                                onChanged: authState.isLoading
                                    ? null
                                    : (v) {
                                        setState(() {
                                          _termsAccepted = v ?? false;
                                        });
                                      },
                              ),
                            ),
                            const SizedBox(width: AppSpacing.s12),
                            Expanded(
                              child: Text.rich(
                                TextSpan(
                                  style: context.appText.bodyMedium?.copyWith(
                                    color: colors.textPrimary,
                                    fontSize: 13,
                                  ),
                                  children: [
                                    TextSpan(text: strings.termsPrefix),
                                    TextSpan(
                                      text: strings.termsLink,
                                      recognizer: _termsTapRecognizer,
                                      style: TextStyle(
                                        color: colors.primary,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                    TextSpan(text: strings.termsAnd),
                                    TextSpan(
                                      text: strings.privacyLink,
                                      recognizer: _privacyTapRecognizer,
                                      style: TextStyle(
                                        color: colors.primary,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  if (termsErr != null) ...[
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
                            termsErr,
                            style: context.appText.bodySmall?.copyWith(
                              color: colors.danger,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                  const SizedBox(height: AppSpacing.s20),
                  PrimaryButton(
                    label: strings.createAccountButton,
                    trailingIcon: LucideIcons.arrowRight,
                    isLoading: authState.isLoading,
                    onPressed: _submit,
                  ),
                  const SizedBox(height: AppSpacing.s12),
                  Wrap(
                    alignment: WrapAlignment.center,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: AppSpacing.s4,
                    children: [
                      Text(
                        strings.alreadyHaveAccount,
                        style: context.appText.bodyMedium?.copyWith(
                          fontSize: 14,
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
                                context.go('/login');
                              },
                        child: Text(
                          strings.signInLink,
                          style: context.appText.bodyMedium?.copyWith(
                            color: colors.primary,
                            fontWeight: FontWeight.w600,
                            fontSize: 14,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.s16),
                  LanguageSegmentedSwitch(
                    selected: language,
                    onSelected: (lang) {
                      ref.read(localeProvider.notifier).setLanguage(lang);
                    },
                  ),
                  const SizedBox(height: AppSpacing.s8),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
  }
}
