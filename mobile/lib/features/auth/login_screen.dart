import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/storage/session_storage.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import 'auth_provider.dart';

/// Minimal Voice2Fix Citizen Sign-In screen using the unified HealthOS blue
/// design tokens (`AppColors.blue`, `HealthOsScreenBackground`, `AppTheme`,
/// `AppTextField`) with inline blur validation and remembered-session support.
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
  bool _emailHadFocus = false;
  bool _passwordHadFocus = false;
  bool _emailTouched = false;
  bool _passwordTouched = false;
  bool _signInPressed = false;

  @override
  void initState() {
    super.initState();
    _emailFocus.addListener(_handleEmailFocusChange);
    _passwordFocus.addListener(_handlePasswordFocusChange);
    unawaited(_loadRememberedLogin());
  }

  void _handleEmailFocusChange() {
    if (_emailFocus.hasFocus) {
      _emailHadFocus = true;
    } else if (_emailHadFocus && !_emailTouched) {
      setState(() => _emailTouched = true);
    }
  }

  void _handlePasswordFocusChange() {
    if (_passwordFocus.hasFocus) {
      _passwordHadFocus = true;
    } else if (_passwordHadFocus && !_passwordTouched) {
      setState(() => _passwordTouched = true);
    }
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
    _emailFocus.removeListener(_handleEmailFocusChange);
    _passwordFocus.removeListener(_handlePasswordFocusChange);
    _emailController.dispose();
    _passwordController.dispose();
    _emailFocus.dispose();
    _passwordFocus.dispose();
    super.dispose();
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
    if (_passwordController.text.isEmpty) return strings.errPasswordRequired;
    return null;
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    setState(() {
      _submittedOnce = true;
      _emailTouched = true;
      _passwordTouched = true;
    });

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
    final language = ref.watch(localeProvider);
    final strings = ref.watch(stringsProvider);
    final authState = ref.watch(authProvider);

    final emailError = (_submittedOnce || _emailTouched)
        ? (_validateEmail(strings) ?? authState.fieldErrors['email'])
        : authState.fieldErrors['email'];
    final passwordError = (_submittedOnce || _passwordTouched)
        ? (_validatePassword(strings) ?? authState.fieldErrors['password'])
        : authState.fieldErrors['password'];

    return HealthOsScreenBackground(
      accent: AppScreenAccent.blue,
      child: Builder(
        builder: (context) {
          final colors = context.appColors;
          final textTheme = context.appText;

          return Scaffold(
            backgroundColor: Colors.transparent,
            body: SafeArea(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  return SingleChildScrollView(
                    keyboardDismissBehavior:
                        ScrollViewKeyboardDismissBehavior.onDrag,
                    padding: const EdgeInsets.fromLTRB(
                      AppSpacing.s24,
                      AppSpacing.s16,
                      AppSpacing.s24,
                      AppSpacing.s16,
                    ),
                    child: ConstrainedBox(
                      constraints: BoxConstraints(
                        minHeight: (constraints.maxHeight - AppSpacing.s32)
                            .clamp(0.0, double.infinity),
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
                                  // Centered 72x72 logo container, title & tagline
                                  Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Container(
                                        width: 72,
                                        height: 72,
                                        padding: const EdgeInsets.all(10),
                                        decoration: BoxDecoration(
                                          color: colors.surface,
                                          borderRadius: BorderRadius.circular(
                                            AppRadius.lg - 4,
                                          ),
                                          border: Border.all(
                                            color: colors.border,
                                          ),
                                          boxShadow: AppShadows.shadow1,
                                        ),
                                        child: const Center(
                                          child: Voice2FixLogoMark(
                                            size: 48,
                                            radius: AppRadius.lg,
                                          ),
                                        ),
                                      ),
                                      const SizedBox(height: AppSpacing.s12),
                                      Text(
                                        strings.appName,
                                        textAlign: TextAlign.center,
                                        style:
                                            textTheme.headlineLarge?.copyWith(
                                          fontWeight: FontWeight.w700,
                                          color: colors.textPrimary,
                                          letterSpacing: -0.4,
                                        ),
                                      ),
                                      const SizedBox(height: AppSpacing.s4),
                                      Text(
                                        strings.tagline,
                                        textAlign: TextAlign.center,
                                        style: textTheme.bodySmall?.copyWith(
                                          fontSize: 13,
                                          color: colors.textMuted,
                                        ),
                                      ),
                                    ],
                                  ),

                                  // Left-aligned Welcome back & subtitle
                                  const SizedBox(height: AppSpacing.s24),
                                  Text(
                                    strings.signInHeader,
                                    textAlign: TextAlign.start,
                                    style: textTheme.headlineMedium?.copyWith(
                                      fontSize: 26,
                                      fontWeight: FontWeight.w600,
                                      color: colors.textPrimary,
                                    ),
                                  ),
                                  const SizedBox(height: AppSpacing.s4),
                                  Text(
                                    strings.signInSubtitle,
                                    textAlign: TextAlign.start,
                                    style: textTheme.bodyMedium?.copyWith(
                                      color: colors.textSecondary,
                                    ),
                                  ),

                                  const SizedBox(height: AppSpacing.s24),

                                  if (authState.errorMessage != null) ...[
                                    FeedbackBanner(
                                      message: authState.errorMessage!,
                                      type: FeedbackBannerType.error,
                                    ),
                                    const SizedBox(height: AppSpacing.s16),
                                  ],

                                  // Form fields with blur-deferred validation
                                  AutofillGroup(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.stretch,
                                      children: [
                                        AppTextField(
                                          controller: _emailController,
                                          focusNode: _emailFocus,
                                          label: strings.emailLabel,
                                          hintText: strings.emailHint,
                                          errorText: emailError,
                                          prefixIcon: LucideIcons.mail,
                                          keyboardType:
                                              TextInputType.emailAddress,
                                          textInputAction: TextInputAction.next,
                                          autofillHints: const <String>[
                                            AutofillHints.email,
                                          ],
                                          enabled: !authState.isLoading,
                                          onChanged: (_) {
                                            ref
                                                .read(authProvider.notifier)
                                                .clearError();
                                            if (_emailTouched ||
                                                _submittedOnce) {
                                              setState(() {});
                                            }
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
                                            if (_passwordTouched ||
                                                _submittedOnce) {
                                              setState(() {});
                                            }
                                          },
                                          onSubmitted: (_) => _submit(),
                                          suffix: IconButton(
                                            tooltip: _obscurePassword
                                                ? strings.showPasswordLabel
                                                : strings.hidePasswordLabel,
                                            constraints: const BoxConstraints(
                                              minWidth:
                                                  AppSpacing.minTouchTarget,
                                              minHeight:
                                                  AppSpacing.minTouchTarget,
                                            ),
                                            icon: Icon(
                                              _obscurePassword
                                                  ? LucideIcons.eye
                                                  : LucideIcons.eyeOff,
                                              size: 18,
                                              color: colors.textMuted,
                                            ),
                                            onPressed: () {
                                              setState(() {
                                                _obscurePassword =
                                                    !_obscurePassword;
                                              });
                                            },
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),

                                  const SizedBox(height: AppSpacing.s8),

                                  // Remember me & Forgot password row
                                  Row(
                                    mainAxisAlignment:
                                        MainAxisAlignment.spaceBetween,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.center,
                                    children: [
                                      Flexible(
                                        child: InkWell(
                                          borderRadius: BorderRadius.circular(
                                            AppRadius.xs,
                                          ),
                                          onTap: authState.isLoading
                                              ? null
                                              : () {
                                                  setState(() {
                                                    _rememberMe = !_rememberMe;
                                                  });
                                                },
                                          child: ConstrainedBox(
                                            constraints: const BoxConstraints(
                                              minHeight:
                                                  AppSpacing.minTouchTarget,
                                            ),
                                            child: Padding(
                                              padding: const EdgeInsets.only(
                                                right: AppSpacing.s8,
                                              ),
                                              child: Row(
                                                mainAxisSize: MainAxisSize.min,
                                                children: [
                                                  SizedBox(
                                                    width: 20,
                                                    height: 20,
                                                    child: Checkbox(
                                                      value: _rememberMe,
                                                      activeColor:
                                                          colors.primary,
                                                      checkColor:
                                                          colors.onPrimary,
                                                      side: BorderSide(
                                                        color:
                                                            colors.textDisabled,
                                                        width: 1.5,
                                                      ),
                                                      shape:
                                                          RoundedRectangleBorder(
                                                        borderRadius:
                                                            BorderRadius
                                                                .circular(5),
                                                      ),
                                                      materialTapTargetSize:
                                                          MaterialTapTargetSize
                                                              .shrinkWrap,
                                                      onChanged: authState
                                                              .isLoading
                                                          ? null
                                                          : (v) {
                                                              setState(() {
                                                                _rememberMe =
                                                                    v ?? true;
                                                              });
                                                            },
                                                    ),
                                                  ),
                                                  const SizedBox(
                                                    width: AppSpacing.s8,
                                                  ),
                                                  Flexible(
                                                    child: Text(
                                                      strings.rememberMe,
                                                      maxLines: 1,
                                                      overflow:
                                                          TextOverflow.ellipsis,
                                                      style: textTheme
                                                          .bodyMedium
                                                          ?.copyWith(
                                                        fontSize: 13,
                                                        fontWeight:
                                                            FontWeight.w500,
                                                        color:
                                                            colors.textPrimary,
                                                      ),
                                                    ),
                                                  ),
                                                ],
                                              ),
                                            ),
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
                                          foregroundColor: colors.primary,
                                        ),
                                        onPressed: authState.isLoading
                                            ? null
                                            : () {
                                                ref
                                                    .read(authProvider.notifier)
                                                    .clearError();
                                                context.push(
                                                  '/forgot-password',
                                                  extra: _emailController.text
                                                      .trim(),
                                                );
                                              },
                                        child: Text(
                                          strings.forgotPasswordLink,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: textTheme.bodyMedium?.copyWith(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w600,
                                            color: colors.primary,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),

                                  const SizedBox(height: AppSpacing.s16),

                                  // Full-width 54dp royal-blue Sign in button (stable height across states)
                                  SizedBox(
                                    width: double.infinity,
                                    height: 54,
                                    child: Material(
                                      color: Colors.transparent,
                                      child: InkWell(
                                        borderRadius: BorderRadius.circular(
                                          AppRadius.md,
                                        ),
                                        onTap: authState.isLoading
                                            ? null
                                            : () {
                                                HapticFeedback.lightImpact();
                                                _submit();
                                              },
                                        onTapDown: (_) {
                                          if (!authState.isLoading) {
                                            setState(
                                              () => _signInPressed = true,
                                            );
                                          }
                                        },
                                        onTapUp: (_) {
                                          if (_signInPressed) {
                                            setState(
                                              () => _signInPressed = false,
                                            );
                                          }
                                        },
                                        onTapCancel: () {
                                          if (_signInPressed) {
                                            setState(
                                              () => _signInPressed = false,
                                            );
                                          }
                                        },
                                        child: Opacity(
                                          opacity:
                                              authState.isLoading ? 0.72 : 1.0,
                                          child: AnimatedContainer(
                                            duration: AppMotion.fast,
                                            curve: AppMotion.easeOut,
                                            height: 54,
                                            decoration: BoxDecoration(
                                              color: _signInPressed
                                                  ? colors.primaryDark
                                                  : colors.primary,
                                              borderRadius:
                                                  BorderRadius.circular(
                                                AppRadius.md,
                                              ),
                                            ),
                                            child: Center(
                                              child: authState.isLoading
                                                  ? SizedBox(
                                                      width: 20,
                                                      height: 20,
                                                      child:
                                                          CircularProgressIndicator(
                                                        strokeWidth: 2.2,
                                                        valueColor:
                                                            AlwaysStoppedAnimation<
                                                                Color>(
                                                          colors.onPrimary,
                                                        ),
                                                      ),
                                                    )
                                                  : Row(
                                                      mainAxisSize:
                                                          MainAxisSize.min,
                                                      mainAxisAlignment:
                                                          MainAxisAlignment
                                                              .center,
                                                      children: [
                                                        Flexible(
                                                          child: Text(
                                                            strings.loginButton,
                                                            maxLines: 1,
                                                            overflow:
                                                                TextOverflow
                                                                    .ellipsis,
                                                            style: textTheme
                                                                .labelLarge
                                                                ?.copyWith(
                                                              fontWeight:
                                                                  FontWeight
                                                                      .w600,
                                                              color: colors
                                                                  .onPrimary,
                                                            ),
                                                          ),
                                                        ),
                                                        const SizedBox(
                                                          width: AppSpacing.s8,
                                                        ),
                                                        Icon(
                                                          LucideIcons
                                                              .arrowRight,
                                                          size: 18,
                                                          color:
                                                              colors.onPrimary,
                                                        ),
                                                      ],
                                                    ),
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                  ),

                                  // Create account link
                                  const SizedBox(height: AppSpacing.s24),
                                  Wrap(
                                    alignment: WrapAlignment.center,
                                    crossAxisAlignment:
                                        WrapCrossAlignment.center,
                                    spacing: AppSpacing.s4,
                                    children: [
                                      Text(
                                        strings.noAccountPrompt,
                                        style: textTheme.bodyMedium?.copyWith(
                                          color: colors.textSecondary,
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
                                          foregroundColor: colors.primary,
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
                                          style: textTheme.bodyMedium?.copyWith(
                                            fontWeight: FontWeight.w600,
                                            color: colors.primary,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ],
                              ),

                              // Compact 3-language selector respecting safe area & narrow widths
                              Padding(
                                padding: const EdgeInsets.only(
                                  top: AppSpacing.s20,
                                  bottom: AppSpacing.s4,
                                ),
                                child: _CompactLanguageSelector(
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
          );
        },
      ),
    );
  }
}

class _CompactLanguageSelector extends StatelessWidget {
  const _CompactLanguageSelector({
    required this.selected,
    required this.onSelected,
  });

  final AppLanguage selected;
  final ValueChanged<AppLanguage> onSelected;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final textTheme = context.appText;
    const items = <AppLanguage>[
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
          border: Border.all(color: colors.border),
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
                  constraints: const BoxConstraints(
                    minHeight: AppSpacing.minTouchTarget - 4,
                  ),
                  alignment: Alignment.center,
                  padding: const EdgeInsets.symmetric(horizontal: 6),
                  decoration: BoxDecoration(
                    color: isSelected ? colors.surface : Colors.transparent,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                    border: isSelected
                        ? Border.all(
                            color: colors.primary.withValues(alpha: 0.28),
                          )
                        : null,
                  ),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      lang.nativeName,
                      maxLines: 1,
                      style: textTheme.bodyMedium?.copyWith(
                        fontSize: 13.5,
                        fontWeight:
                            isSelected ? FontWeight.w600 : FontWeight.w400,
                        color: isSelected
                            ? colors.textPrimary
                            : colors.textSecondary,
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
