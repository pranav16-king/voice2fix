import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';

/// Public WhatsApp grievance number, digits with country code:
/// `--dart-define=WHATSAPP_NUMBER=91XXXXXXXXXX`. Empty means not set up.
const String kWhatsAppNumber = String.fromEnvironment('WHATSAPP_NUMBER');

/// The one primary action of the citizen home screen.
class SpeakHero extends StatefulWidget {
  const SpeakHero({super.key, required this.strings, required this.onTap});

  final AppStrings strings;
  final VoidCallback onTap;

  @override
  State<SpeakHero> createState() => _SpeakHeroState();
}

class _SpeakHeroState extends State<SpeakHero>
    with SingleTickerProviderStateMixin {
  late final AnimationController _pulse = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1600),
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Two quiet pulses, not an endless loop: easier on the eyes and battery.
    // Skipped entirely when the phone asks for reduced motion.
    if (!MediaQuery.disableAnimationsOf(context) && !_pulse.isAnimating) {
      _pulse.repeat(count: 2);
    }
  }

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Semantics(
      button: true,
      label: widget.strings.speakYourIssue,
      child: HealthOsCard(
        onTap: widget.onTap,
        child: Column(
          children: [
            SizedBox(
              width: 116,
              height: 116,
              child: AnimatedBuilder(
                animation: _pulse,
                builder: (_, child) => Stack(
                  alignment: Alignment.center,
                  children: [
                    Container(
                      width: 92 + 24 * _pulse.value,
                      height: 92 + 24 * _pulse.value,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: colors.accent
                            .withValues(alpha: 0.18 * (1 - _pulse.value)),
                      ),
                    ),
                    child!,
                  ],
                ),
                child: Container(
                  width: 92,
                  height: 92,
                  decoration: BoxDecoration(
                    color: colors.accent,
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(
                    LucideIcons.mic,
                    size: 40,
                    color: HealthOsTokens.onDark,
                  ),
                ),
              ),
            ),
            const SizedBox(height: AppSpacing.s12),
            Text(
              widget.strings.speakYourIssue,
              textAlign: TextAlign.center,
              style: context.appText.headlineSmall,
            ),
            const SizedBox(height: AppSpacing.s4),
            Text(
              widget.strings.fileNewReportSubtitle,
              textAlign: TextAlign.center,
              style: context.appText.bodyMedium,
            ),
            const SizedBox(height: AppSpacing.s12),
            HealthOsChip(
              label: widget.strings.fileNewReportTitle,
              variant: HealthOsChipVariant.dark,
              trailingIcon: LucideIcons.arrowUpRight,
              onTap: widget.onTap,
            ),
          ],
        ),
      ),
    );
  }
}

/// Every way to send a grievance. A channel that cannot work says why when
/// tapped, so it never looks like a dead or pretend button.
class ChannelGrid extends StatelessWidget {
  const ChannelGrid({
    super.key,
    required this.strings,
    required this.onVoice,
    required this.onPhoto,
    required this.onText,
    this.whatsAppNumber = kWhatsAppNumber,
  });

  final AppStrings strings;
  final VoidCallback onVoice;
  final VoidCallback onPhoto;
  final VoidCallback onText;
  final String whatsAppNumber;

  Future<void> _explain(BuildContext context, String title, String reason) {
    return showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(title),
        content: Text(reason),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: Text(strings.closeLabel),
          ),
        ],
      ),
    );
  }

  Future<void> _openWhatsApp(BuildContext context) async {
    var opened = false;
    try {
      opened = await launchUrl(
        Uri.parse('https://wa.me/$whatsAppNumber'),
        mode: LaunchMode.externalApplication,
      );
    } on PlatformException {
      opened = false;
    }
    if (!opened && context.mounted) {
      await _explain(context, 'WhatsApp', strings.whatsAppOpenFailed);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hasWhatsApp = whatsAppNumber.isNotEmpty;
    final channels = <({
      IconData icon,
      String label,
      bool available,
      VoidCallback onTap,
    })>[
      (icon: LucideIcons.mic, label: strings.channelVoice, available: true, onTap: onVoice),
      (icon: LucideIcons.camera, label: strings.channelPhoto, available: true, onTap: onPhoto),
      (icon: LucideIcons.pencil, label: strings.channelText, available: true, onTap: onText),
      (
        icon: LucideIcons.messageCircleMore,
        label: 'WhatsApp',
        available: hasWhatsApp,
        onTap: hasWhatsApp
            ? () => _openWhatsApp(context)
            : () => _explain(context, 'WhatsApp', strings.whatsAppNotSetUp),
      ),
      (
        icon: LucideIcons.phone,
        label: strings.channelPhone,
        available: false,
        onTap: () => _explain(context, strings.channelPhone, strings.phoneUnavailable),
      ),
      (
        icon: LucideIcons.globe,
        label: strings.channelWebsite,
        available: false,
        onTap: () => _explain(context, strings.channelWebsite, strings.websiteUnavailable),
      ),
      (
        icon: LucideIcons.messageSquare,
        label: 'SMS',
        available: false,
        onTap: () => _explain(context, 'SMS', strings.smsUnavailable),
      ),
    ];

    final colors = context.appColors;
    return HealthOsCard(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final width = (constraints.maxWidth - 3 * AppSpacing.s8) / 4;
          return Wrap(
            spacing: AppSpacing.s8,
            runSpacing: AppSpacing.s12,
            children: [
              for (final channel in channels)
                SizedBox(
                  width: width,
                  child: Semantics(
                    button: true,
                    label: channel.available
                        ? channel.label
                        : '${channel.label}, ${strings.notAvailableLabel}',
                    excludeSemantics: true,
                    onTap: channel.onTap,
                    child: InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.sm),
                      onTap: channel.onTap,
                      child: Opacity(
                        opacity: channel.available ? 1 : 0.45,
                        child: Column(
                          children: [
                            Container(
                              width: 48,
                              height: 48,
                              decoration: BoxDecoration(
                                color: colors.surfaceAlt,
                                shape: BoxShape.circle,
                              ),
                              child: Icon(channel.icon,
                                  size: 20, color: colors.textPrimary),
                            ),
                            const SizedBox(height: AppSpacing.s4),
                            Text(
                              channel.label,
                              textAlign: TextAlign.center,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: context.appText.bodySmall,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}
