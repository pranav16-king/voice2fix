import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/storage/session_storage.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import 'auth_provider.dart';

/// Citizen sign-in screen inspired by voice2fix-mobile-reference.jpg
/// without emoji slop, using Lucide icons and instant trilingual switching.
class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final FocusNode _emailFocus = FocusNode();
  final FocusNode _passwordFocus = FocusNode();

  bool _obscurePassword = true;
  bool _rememberMe = true;
  bool _submittedOnce = false;

  @override
  void initState() {
    super.initState();
    unawaited(_loadRememberedLogin());
  }

  Future<void> _loadRememberedLogin() async {
    final remembered =
        await ref.read(sessionStorageProvider).readRememberedLogin();
    if (!mounted) return;
    setState(() {
      _rememberMe = remembered.rememberMe;
      if (_emailController.text.isEmpty &&
          remembered.email != null &&
          remembered.email!.isNotEmpty) {
        _emailController.text = remembered.email!;
      }
    });
  }

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    _emailFocus.dispose();
    _passwordFocus.dispose();
    super.dispose();
  }

  String? _validateEmail(AppStrings strings) {
    final value = _emailController.text.trim();
    if (value.isEmpty) return strings.errEmailRequired;
    final regex = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');
    if (!regex.hasMatch(value)) return strings.errEmailInvalid;
    return null;
  }

  String? _validatePassword(AppStrings strings) {
    if (_passwordController.text.isEmpty) return strings.errPasswordRequired;
    return null;
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    setState(() => _submittedOnce = true);

    final strings = ref.read(stringsProvider);
    final emailErr = _validateEmail(strings);
    final passwordErr = _validatePassword(strings);
    if (emailErr != null || passwordErr != null) {
      return;
    }

    final ok = await ref.read(authProvider.notifier).login(
          email: _emailController.text.trim(),
          password: _passwordController.text,
          rememberMe: _rememberMe,
        );

    if (!mounted || !ok) return;
    context.go('/app');
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final language = ref.watch(localeProvider);
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    final emailError = _submittedOnce
        ? _validateEmail(strings) ?? authState.fieldErrors['email']
        : authState.fieldErrors['email'];
    final passwordError = _submittedOnce
        ? _validatePassword(strings) ?? authState.fieldErrors['password']
        : authState.fieldErrors['password'];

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
                      constraints:
                          const BoxConstraints(maxWidth: AppSpacing.maxMobileWidth),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              const SizedBox(height: AppSpacing.s16),
                              const Center(
                                child: Voice2FixLogoMark(
                                  size: 64,
                                  radius: 32,
                                ),
                              ),
                              const SizedBox(height: AppSpacing.s12),
                            const Voice2FixWordmark(fontSize: 24),
                            const SizedBox(height: AppSpacing.s4),
                            Text(
                              strings.tagline,
                              textAlign: TextAlign.center,
                              style: context.appText.bodySmall?.copyWith(
                                color: colors.textSecondary,
                                fontSize: 13,
                                fontWeight: FontWeight.w500,
                              ),
                            ),
                            const SizedBox(height: AppSpacing.s24),
                            Text(
                              strings.signInHeader,
                              textAlign: TextAlign.center,
                              style: context.appText.headlineSmall,
                            ),
                            const SizedBox(height: AppSpacing.s4),
                            Text(
                              strings.signInSubtitle,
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
                            AutofillGroup(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  AppTextField(
                                    controller: _emailController,
                                    focusNode: _emailFocus,
                                    label: strings.emailLabel,
                                    hintText: strings.emailHint,
                                    errorText: emailError,
                                    prefixIcon: LucideIcons.mail,
                                    keyboardType: TextInputType.emailAddress,
                                    textInputAction: TextInputAction.next,
                                    autofillHints: const <String>[
                                      AutofillHints.email,
                                    ],
                                    enabled: !authState.isLoading,
                                    onChanged: (_) {
                                      ref
                                          .read(authProvider.notifier)
                                          .clearError();
                                      if (_submittedOnce) setState(() {});
                                    },
                                    onSubmitted: (_) =>
                                        _passwordFocus.requestFocus(),
                                  ),
                                  const SizedBox(height: AppSpacing.s16),
                                  AppTextField(
                                    controller: _passwordController,
                                    focusNode: _passwordFocus,
                                    label: strings.passwordLabel,
                                    hintText: strings.passwordHint,
                                    errorText: passwordError,
                                    prefixIcon: LucideIcons.lock,
                                    obscureText: _obscurePassword,
                                    textInputAction: TextInputAction.done,
                                    autofillHints: const <String>[
                                      AutofillHints.password,
                                    ],
                                    enabled: !authState.isLoading,
                                    onChanged: (_) {
                                      ref
                                          .read(authProvider.notifier)
                                          .clearError();
                                      if (_submittedOnce) setState(() {});
                                    },
                                    onSubmitted: (_) => _submit(),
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
                                ],
                              ),
                            ),
                            const SizedBox(height: AppSpacing.s8),
                            Wrap(
                              alignment: WrapAlignment.spaceBetween,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              spacing: AppSpacing.s8,
                              runSpacing: AppSpacing.s4,
                              children: [
                                InkWell(
                                  borderRadius:
                                      BorderRadius.circular(AppRadius.sm),
                                  onTap: authState.isLoading
                                      ? null
                                      : () {
                                          setState(() {
                                            _rememberMe = !_rememberMe;
                                          });
                                        },
                                  child: ConstrainedBox(
                                    constraints: const BoxConstraints(
                                      minHeight: AppSpacing.minTouchTarget,
                                    ),
                                    child: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        SizedBox(
                                          width: 20,
                                          height: 20,
                                          child: Checkbox(
                                            value: _rememberMe,
                                            onChanged: authState.isLoading
                                                ? null
                                                : (v) {
                                                    setState(() {
                                                      _rememberMe = v ?? true;
                                                    });
                                                  },
                                          ),
                                        ),
                                        const SizedBox(width: AppSpacing.s8),
                                        Flexible(
                                          child: Text(
                                            strings.rememberMe,
                                            style: context.appText.bodyMedium
                                                ?.copyWith(
                                              color: colors.textPrimary,
                                              fontSize: 13,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                                TextButton(
                                  style: TextButton.styleFrom(
                                    minimumSize: const Size(
                                      0,
                                      AppSpacing.minTouchTarget,
                                    ),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: AppSpacing.s8,
                                    ),
                                  ),
                                  onPressed: authState.isLoading
                                      ? null
                                      : () {
                                          ref
                                              .read(authProvider.notifier)
                                              .clearError();
                                          context.push(
                                            '/forgot-password',
                                            extra: _emailController.text.trim(),
                                          );
                                        },
                                  child: Text(
                                    strings.forgotPasswordLink,
                                    style: context.appText.bodyMedium?.copyWith(
                                      color: colors.primary,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: AppSpacing.s16),
                            PrimaryButton(
                              label: strings.loginButton,
                              trailingIcon: LucideIcons.arrowRight,
                              isLoading: authState.isLoading,
                              onPressed: _submit,
                            ),
                            const SizedBox(height: AppSpacing.s16),
                            Wrap(
                              alignment: WrapAlignment.center,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              spacing: AppSpacing.s4,
                              children: [
                                Text(
                                  strings.noAccountPrompt,
                                  style: context.appText.bodyMedium?.copyWith(
                                    fontSize: 14,
                                  ),
                                ),
                                TextButton(
                                  style: TextButton.styleFrom(
                                    minimumSize: const Size(
                                      0,
                                      AppSpacing.minTouchTarget,
                                    ),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: AppSpacing.s8,
                                    ),
                                  ),
                                  onPressed: authState.isLoading
                                      ? null
                                      : () {
                                          ref
                                              .read(authProvider.notifier)
                                              .clearError();
                                          context.push('/register');
                                        },
                                  child: Text(
                                    strings.createAccountLink,
                                    style: context.appText.bodyMedium?.copyWith(
                                      color: colors.primary,
                                      fontWeight: FontWeight.w600,
                                      fontSize: 14,
                                    ),
                                  ),
                                ),
                              ],
                            ),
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
}
