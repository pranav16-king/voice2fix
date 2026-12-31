import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../i18n/app_strings.dart';
import '../theme/app_tokens.dart';

/// Public number of the Voice2Fix WhatsApp agent (the Green API instance).
/// Override with `--dart-define=WHATSAPP_NUMBER=...`.
const String kWhatsAppNumber =
    String.fromEnvironment('WHATSAPP_NUMBER', defaultValue: '919623604404');

/// The agent treats only a bare greeting word as "hello"; a longer sentence
/// could be filed as the complaint itself.
String whatsAppGreeting(AppLanguage language) => switch (language) {
      AppLanguage.mr => 'नमस्कार',
      AppLanguage.hi => 'नमस्ते',
      AppLanguage.en => 'Hello',
    };

Uri whatsAppUri(String number, AppLanguage language) {
  final digits = number.replaceAll(RegExp(r'\D'), '');
  return Uri.https('wa.me', '/$digits', {'text': whatsAppGreeting(language)});
}

/// Opens the agent chat in WhatsApp. False when nothing could open the link.
Future<bool> openWhatsApp(String number, AppLanguage language) async {
  final digits = number.replaceAll(RegExp(r'\D'), '');
  if (digits.isEmpty) return false;
  try {
    return await launchUrl(
      whatsAppUri(digits, language),
      mode: LaunchMode.externalApplication,
    );
  } catch (_) {
    return false;
  }
}

/// Floats a WhatsApp button over the bottom-right of [child], [bottom] above
/// the safe area. Hidden while the keyboard is open so it never covers typing.
class WhatsAppOverlay extends StatelessWidget {
  const WhatsAppOverlay({
    super.key,
    required this.language,
    required this.child,
    this.bottom = 16,
    this.number = kWhatsAppNumber,
  });

  final AppLanguage language;
  final Widget child;
  final double bottom;
  final String number;

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    return Stack(
      children: [
        Positioned.fill(child: child),
        if (number.replaceAll(RegExp(r'\D'), '').isNotEmpty &&
            media.viewInsets.bottom == 0)
          Positioned(
            right: 16,
            bottom: bottom + media.padding.bottom,
            child: _WhatsAppButton(number: number, language: language),
          ),
      ],
    );
  }
}

class _WhatsAppButton extends StatelessWidget {
  const _WhatsAppButton({required this.number, required this.language});

  final String number;
  final AppLanguage language;

  @override
  Widget build(BuildContext context) {
    final still = MediaQuery.disableAnimationsOf(context);
    return Semantics(
      button: true,
      label: 'WhatsApp',
      // A single gentle pop-in: it draws the eye once and then stays still.
      child: TweenAnimationBuilder<double>(
        tween: Tween<double>(begin: still ? 1 : 0.6, end: 1),
        duration: const Duration(milliseconds: 450),
        curve: Curves.easeOutBack,
        builder: (_, scale, button) =>
            Transform.scale(scale: scale, child: button),
        child: Material(
          color: const Color(0xFF1F8F5F),
          shape: const CircleBorder(),
          elevation: 4,
          child: InkWell(
            key: const ValueKey('whatsapp_fab'),
            customBorder: const CircleBorder(),
            onTap: () async {
              final messenger = ScaffoldMessenger.maybeOf(context);
              if (!await openWhatsApp(number, language) && context.mounted) {
                messenger?.showSnackBar(
                  SnackBar(content: Text('WhatsApp: +${number.replaceAll(RegExp(r'\D'), '')}')),
                );
              }
            },
            child: const SizedBox(
              width: 52,
              height: 52,
              child: Stack(
                alignment: Alignment.center,
                children: [
                  Icon(Icons.chat_bubble_outline,
                      size: 28, color: HealthOsTokens.onDark),
                  Positioned(
                    top: 18,
                    child: Icon(Icons.call,
                        size: 13, color: HealthOsTokens.onDark),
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
