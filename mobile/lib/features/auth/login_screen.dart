import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/storage/session_storage.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';
import 'auth_provider.dart';

/// Premium, minimal Voice2Fix Citizen Sign-In screen:
/// - Warm off-white background (#F7F5EF) and royal-blue (#2563EB) accents
/// - Centered 72x72 logo container, centered 28sp bold wordmark & 13sp tagline
/// - Left-aligned 26sp semibold "Welcome back" & subtitle after 24dp gap
/// - Inter typography, 14dp / 54-56dp inputs, 16dp / 54dp royal-blue Sign In button
/// - Errors deferred until user interaction or submit (zero red borders on load)
class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  static const Color _royalBlue = Color(0xFF2563EB);
  static const Color _royalBluePressed = Color(0xFF1D4ED8);
  static const Color _royalBlueSoft = Color(0xFFEEF2FD);

  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final FocusNode _emailFocus = FocusNode();
  final FocusNode _passwordFocus = FocusNode();

  bool _obscurePassword = true;
  bool _rememberMe = true;
  bool _submittedOnce = false;
  bool _emailHadFocus = false;
  bool _passwordHadFocus = false;
  bool _emailInteracted = false;
  bool _passwordInteracted = false;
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
    } else if (_emailHadFocus && !_emailInteracted) {
      setState(() => _emailInteracted = true);
    } else if (mounted) {
      setState(() {});
    }
  }

  void _handlePasswordFocusChange() {
    if (_passwordFocus.hasFocus) {
      _passwordHadFocus = true;
    } else if (_passwordHadFocus && !_passwordInteracted) {
      setState(() => _passwordInteracted = true);
    } else if (mounted) {
      setState(() {});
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

  TextStyle _typeStyle(
    AppLanguage lang, {
    required double fontSize,
    FontWeight fontWeight = FontWeight.w400,
    Color color = HealthOsTokens.ink900,
    double? height,
    double? letterSpacing,
  }) {
    final base = TextStyle(
      fontSize: fontSize,
      fontWeight: fontWeight,
      color: color,
      height: height,
      letterSpacing: letterSpacing,
      fontFamilyFallback: const ['Inter', 'Noto Sans Devanagari', 'sans-serif'],
    );
    return lang == AppLanguage.en
        ? GoogleFonts.inter(textStyle: base)
        : GoogleFonts.notoSansDevanagari(textStyle: base);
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
    setState(() {
      _submittedOnce = true;
      _emailInteracted = true;
      _passwordInteracted = true;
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

    final emailError = (_submittedOnce || _emailInteracted)
        ? (_validateEmail(strings) ?? authState.fieldErrors['email'])
        : authState.fieldErrors['email'];
    final passwordError = (_submittedOnce || _passwordInteracted)
        ? (_validatePassword(strings) ?? authState.fieldErrors['password'])
        : authState.fieldErrors['password'];

    return Scaffold(
      backgroundColor: HealthOsTokens.bgScreen,
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            return SingleChildScrollView(
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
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
                            // 2. Brand section: 72x72 white rounded logo box, centered 28sp bold Voice2Fix, 13sp muted tagline
                            Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Container(
                                  width: 72,
                                  height: 72,
                                  padding: const EdgeInsets.all(10),
                                  decoration: BoxDecoration(
                                    color: HealthOsTokens.bgSurface,
                                    borderRadius: BorderRadius.circular(20),
                                    border: Border.all(
                                      color: HealthOsTokens.borderHairline,
                                    ),
                                    boxShadow: AppShadows.shadow1,
                                  ),
                                  child: const Center(
                                    child: Voice2FixLogoMark(
                                      size: 48,
                                      radius: 24,
                                    ),
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.s12),
                                Text(
                                  'Voice2Fix',
                                  textAlign: TextAlign.center,
                                  style: _typeStyle(
                                    language,
                                    fontSize: 28,
                                    fontWeight: FontWeight.w700,
                                    color: HealthOsTokens.ink900,
                                    letterSpacing: -0.4,
                                    height: 1.15,
                                  ),
                                ),
                                const SizedBox(height: AppSpacing.s4),
                                Text(
                                  strings.tagline,
                                  textAlign: TextAlign.center,
                                  style: _typeStyle(
                                    language,
                                    fontSize: 13,
                                    fontWeight: FontWeight.w400,
                                    color: HealthOsTokens.ink500,
                                    height: 1.35,
                                  ),
                                ),
                              ],
                            ),

                            // 3. Welcome section (clear 24dp gap, left-aligned 26sp semibold + subtitle)
                            const SizedBox(height: AppSpacing.s24),
                            Text(
                              strings.signInHeader,
                              textAlign: TextAlign.start,
                              style: _typeStyle(
                                language,
                                fontSize: 26,
                                fontWeight: FontWeight.w600,
                                color: HealthOsTokens.ink900,
                                letterSpacing: -0.26,
                                height: 1.24,
                              ),
                            ),
                            const SizedBox(height: AppSpacing.s4),
                            Text(
                              strings.signInSubtitle,
                              textAlign: TextAlign.start,
                              style: _typeStyle(
                                language,
                                fontSize: 14,
                                fontWeight: FontWeight.w400,
                                color: HealthOsTokens.ink600,
                                height: 1.45,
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

                            // 4. Authentication form (white fill, 14dp radius, 54-56dp height)
                            AutofillGroup(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  _LoginInputField(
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
                                    language: language,
                                    typeStyle: _typeStyle,
                                    onChanged: (_) {
                                      ref
                                          .read(authProvider.notifier)
                                          .clearError();
                                      if (!_emailInteracted) {
                                        setState(() => _emailInteracted = true);
                                      } else {
                                        setState(() {});
                                      }
                                    },
                                    onSubmitted: (_) =>
                                        _passwordFocus.requestFocus(),
                                  ),
                                  const SizedBox(height: AppSpacing.s16),
                                  _LoginInputField(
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
                                    language: language,
                                    typeStyle: _typeStyle,
                                    onChanged: (_) {
                                      ref
                                          .read(authProvider.notifier)
                                          .clearError();
                                      if (!_passwordInteracted) {
                                        setState(
                                          () => _passwordInteracted = true,
                                        );
                                      } else {
                                        setState(() {});
                                      }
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
                                        color: HealthOsTokens.ink500,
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

                            // 5. Account options row (Remember me left, Forgot password? right)
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              crossAxisAlignment: CrossAxisAlignment.center,
                              children: [
                                Flexible(
                                  child: InkWell(
                                    borderRadius:
                                        BorderRadius.circular(AppRadius.xs),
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
                                      child: Padding(
                                        padding: const EdgeInsets.only(right: 8),
                                        child: Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            SizedBox(
                                              width: 20,
                                              height: 20,
                                              child: Checkbox(
                                                value: _rememberMe,
                                                activeColor: _royalBlue,
                                                checkColor: Colors.white,
                                                side: const BorderSide(
                                                  color: HealthOsTokens.ink400,
                                                  width: 1.5,
                                                ),
                                                shape: RoundedRectangleBorder(
                                                  borderRadius:
                                                      BorderRadius.circular(5),
                                                ),
                                                materialTapTargetSize:
                                                    MaterialTapTargetSize
                                                        .shrinkWrap,
                                                onChanged: authState.isLoading
                                                    ? null
                                                    : (v) {
                                                        setState(() {
                                                          _rememberMe =
                                                              v ?? true;
                                                        });
                                                      },
                                              ),
                                            ),
                                            const SizedBox(width: AppSpacing.s8),
                                            Flexible(
                                              child: Text(
                                                strings.rememberMe,
                                                maxLines: 1,
                                                overflow: TextOverflow.ellipsis,
                                                style: _typeStyle(
                                                  language,
                                                  fontSize: 13,
                                                  fontWeight: FontWeight.w500,
                                                  color: HealthOsTokens.ink900,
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
                                      44,
                                      AppSpacing.minTouchTarget,
                                    ),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: AppSpacing.s8,
                                    ),
                                    foregroundColor: _royalBlue,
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
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: _typeStyle(
                                      language,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                      color: _royalBlue,
                                    ),
                                  ),
                                ),
                              ],
                            ),

                            const SizedBox(height: AppSpacing.s16),

                            // 6. Primary Sign-In Button (full-width, 54dp height, royal-blue, 16dp radius)
                            SizedBox(
                              width: double.infinity,
                              height: 54,
                              child: Material(
                                color: Colors.transparent,
                                child: InkWell(
                                  borderRadius: BorderRadius.circular(16),
                                  onTap: authState.isLoading
                                      ? null
                                      : () {
                                          HapticFeedback.lightImpact();
                                          _submit();
                                        },
                                  onTapDown: (_) {
                                    if (!authState.isLoading) {
                                      setState(() => _signInPressed = true);
                                    }
                                  },
                                  onTapUp: (_) {
                                    if (_signInPressed) {
                                      setState(() => _signInPressed = false);
                                    }
                                  },
                                  onTapCancel: () {
                                    if (_signInPressed) {
                                      setState(() => _signInPressed = false);
                                    }
                                  },
                                  child: Opacity(
                                    opacity: authState.isLoading ? 0.72 : 1.0,
                                    child: AnimatedContainer(
                                      duration: AppMotion.fast,
                                      curve: AppMotion.easeOut,
                                      height: 54,
                                      decoration: BoxDecoration(
                                        color: _signInPressed
                                            ? _royalBluePressed
                                            : _royalBlue,
                                        borderRadius: BorderRadius.circular(16),
                                      ),
                                      child: Center(
                                        child: authState.isLoading
                                            ? const SizedBox(
                                                width: 20,
                                                height: 20,
                                                child:
                                                    CircularProgressIndicator(
                                                  strokeWidth: 2.2,
                                                  valueColor:
                                                      AlwaysStoppedAnimation<
                                                          Color>(Colors.white),
                                                ),
                                              )
                                            : Row(
                                                mainAxisSize: MainAxisSize.min,
                                                mainAxisAlignment:
                                                    MainAxisAlignment.center,
                                                children: [
                                                  Text(
                                                    strings.loginButton,
                                                    style: _typeStyle(
                                                      language,
                                                      fontSize: 16,
                                                      fontWeight:
                                                          FontWeight.w600,
                                                      color: Colors.white,
                                                    ),
                                                  ),
                                                  const SizedBox(
                                                    width: AppSpacing.s8,
                                                  ),
                                                  const Icon(
                                                    LucideIcons.arrowRight,
                                                    size: 18,
                                                    color: Colors.white,
                                                  ),
                                                ],
                                              ),
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                            ),

                            // 7. Registration section (20-24dp gap, centered prompt + semibold Create account)
                            const SizedBox(height: AppSpacing.s24),
                            Wrap(
                              alignment: WrapAlignment.center,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              spacing: AppSpacing.s4,
                              children: [
                                Text(
                                  strings.noAccountPrompt,
                                  style: _typeStyle(
                                    language,
                                    fontSize: 14,
                                    fontWeight: FontWeight.w400,
                                    color: HealthOsTokens.ink600,
                                  ),
                                ),
                                TextButton(
                                  style: TextButton.styleFrom(
                                    minimumSize: const Size(
                                      44,
                                      AppSpacing.minTouchTarget,
                                    ),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: AppSpacing.s8,
                                    ),
                                    foregroundColor: _royalBlue,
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
                                    style: _typeStyle(
                                      language,
                                      fontSize: 14,
                                      fontWeight: FontWeight.w600,
                                      color: _royalBlue,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),

                        // 8. Compact 3-option segmented language selector near bottom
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
                            activeTint: _royalBlueSoft,
                            activeBorder: _royalBlue.withValues(alpha: 0.25),
                            activeTextColor: HealthOsTokens.ink900,
                            typeStyle: _typeStyle,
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
  }
}

class _LoginInputField extends StatelessWidget {
  const _LoginInputField({
    required this.controller,
    required this.focusNode,
    required this.label,
    required this.hintText,
    required this.prefixIcon,
    required this.language,
    required this.typeStyle,
    this.errorText,
    this.obscureText = false,
    this.keyboardType,
    this.textInputAction,
    this.autofillHints,
    this.enabled = true,
    this.onChanged,
    this.onSubmitted,
    this.suffix,
  });

  final TextEditingController controller;
  final FocusNode focusNode;
  final String label;
  final String hintText;
  final IconData prefixIcon;
  final AppLanguage language;
  final TextStyle Function(
    AppLanguage lang, {
    required double fontSize,
    FontWeight fontWeight,
    Color color,
    double? height,
    double? letterSpacing,
  }) typeStyle;
  final String? errorText;
  final bool obscureText;
  final TextInputType? keyboardType;
  final TextInputAction? textInputAction;
  final Iterable<String>? autofillHints;
  final bool enabled;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final Widget? suffix;

  @override
  Widget build(BuildContext context) {
    final hasError = errorText != null && errorText!.isNotEmpty;
    final isFocused = focusNode.hasFocus;

    final borderColor = hasError
        ? HealthOsTokens.danger
        : isFocused
            ? const Color(0xFF2563EB)
            : HealthOsTokens.borderHairline;
    final borderWidth = (hasError || isFocused) ? 1.5 : 1.0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          label,
          style: typeStyle(
            language,
            fontSize: 13.5,
            fontWeight: FontWeight.w500,
            color: HealthOsTokens.ink900,
          ),
        ),
        const SizedBox(height: AppSpacing.s8),
        AnimatedContainer(
          duration: AppMotion.fast,
          curve: AppMotion.easeOut,
          constraints: const BoxConstraints(minHeight: 54),
          decoration: BoxDecoration(
            color: enabled
                ? HealthOsTokens.bgSurface
                : HealthOsTokens.bgSurfaceMuted,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: borderColor, width: borderWidth),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Padding(
                padding: const EdgeInsets.only(left: 16, right: 12),
                child: Icon(
                  prefixIcon,
                  size: 18,
                  color: hasError
                      ? HealthOsTokens.danger
                      : isFocused
                          ? const Color(0xFF2563EB)
                          : HealthOsTokens.ink500,
                ),
              ),
              Expanded(
                child: TextField(
                  controller: controller,
                  focusNode: focusNode,
                  obscureText: obscureText,
                  keyboardType: keyboardType,
                  textInputAction: textInputAction,
                  autofillHints: autofillHints,
                  maxLines: 1,
                  enabled: enabled,
                  onChanged: onChanged,
                  onSubmitted: onSubmitted,
                  cursorColor: const Color(0xFF2563EB),
                  style: typeStyle(
                    language,
                    fontSize: 15,
                    fontWeight: FontWeight.w400,
                    color: enabled
                        ? HealthOsTokens.ink900
                        : HealthOsTokens.ink400,
                    height: 1.35,
                  ),
                  decoration: InputDecoration(
                    filled: false,
                    hintText: hintText,
                    hintStyle: typeStyle(
                      language,
                      fontSize: 15,
                      fontWeight: FontWeight.w400,
                      color: HealthOsTokens.ink400,
                    ),
                    border: InputBorder.none,
                    enabledBorder: InputBorder.none,
                    focusedBorder: InputBorder.none,
                    errorBorder: InputBorder.none,
                    focusedErrorBorder: InputBorder.none,
                    isDense: true,
                    contentPadding: EdgeInsets.only(
                      top: 15,
                      bottom: 15,
                      right: suffix == null ? 16 : 0,
                    ),
                  ),
                ),
              ),
              if (suffix != null) suffix!,
            ],
          ),
        ),
        if (hasError) ...[
          const SizedBox(height: 6),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Padding(
                padding: EdgeInsets.only(top: 1),
                child: Icon(
                  LucideIcons.circleAlert,
                  size: 14,
                  color: HealthOsTokens.danger,
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  errorText!,
                  style: typeStyle(
                    language,
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                    color: HealthOsTokens.danger,
                  ),
                ),
              ),
            ],
          ),
        ],
      ],
    );
  }
}

class _CompactLanguageSelector extends StatelessWidget {
  const _CompactLanguageSelector({
    required this.selected,
    required this.onSelected,
    required this.activeTint,
    required this.activeBorder,
    required this.activeTextColor,
    required this.typeStyle,
  });

  final AppLanguage selected;
  final ValueChanged<AppLanguage> onSelected;
  final Color activeTint;
  final Color activeBorder;
  final Color activeTextColor;
  final TextStyle Function(
    AppLanguage lang, {
    required double fontSize,
    FontWeight fontWeight,
    Color color,
    double? height,
    double? letterSpacing,
  }) typeStyle;

  @override
  Widget build(BuildContext context) {
    const items = <AppLanguage>[
      AppLanguage.mr,
      AppLanguage.en,
      AppLanguage.hi,
    ];

    return Semantics(
      container: true,
      label: AppStrings.of(selected).languageLabel,
      child: Container(
        padding: const EdgeInsets.all(4),
        decoration: BoxDecoration(
          color: HealthOsTokens.bgSurfaceMuted,
          borderRadius: BorderRadius.circular(AppRadius.full),
          border: Border.all(color: HealthOsTokens.borderHairline),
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
                  constraints: const BoxConstraints(minHeight: 38),
                  alignment: Alignment.center,
                  padding: const EdgeInsets.symmetric(horizontal: 6),
                  decoration: BoxDecoration(
                    color: isSelected
                        ? HealthOsTokens.bgSurface
                        : Colors.transparent,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                    border: isSelected ? Border.all(color: activeBorder) : null,
                  ),
                  child: Text(
                    lang.nativeName,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: typeStyle(
                      lang,
                      fontSize: 13.5,
                      fontWeight: isSelected ? FontWeight.w600 : FontWeight.w400,
                      color: isSelected
                          ? activeTextColor
                          : HealthOsTokens.ink600,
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
