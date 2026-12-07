import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';

import '../../core/i18n/app_strings.dart';
import '../../core/theme/app_tokens.dart';

/// Interactive Siri-style AI Voice Orb & real-time 32-bar audio visualizer
/// bound strictly to live [ChatNotifier] recording, STT/LLM processing,
/// and multilingual TTS playback states.
class AiSiriVoiceOrb extends StatefulWidget {
  const AiSiriVoiceOrb({
    super.key,
    required this.isListening,
    required this.isProcessing,
    required this.isSpeaking,
    required this.recordingSeconds,
    required this.waveformLevels,
    required this.strings,
    this.partialTranscript = '',
    this.compact = false,
    required this.onTapOrb,
    this.onStopAndSend,
    this.onCancelListening,
  });

  final bool isListening;
  final bool isProcessing;
  final bool isSpeaking;
  final int recordingSeconds;
  final List<double> waveformLevels;
  final AppStrings strings;
  final String partialTranscript;
  final bool compact;
  final VoidCallback onTapOrb;
  final VoidCallback? onStopAndSend;
  final VoidCallback? onCancelListening;

  @override
  State<AiSiriVoiceOrb> createState() => _AiSiriVoiceOrbState();
}

class _AiSiriVoiceOrbState extends State<AiSiriVoiceOrb>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  bool get _isActive =>
      widget.isListening || widget.isProcessing || widget.isSpeaking;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2200),
    );
    _syncAnimation();
  }

  @override
  void didUpdateWidget(covariant AiSiriVoiceOrb oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.isListening != widget.isListening ||
        oldWidget.isProcessing != widget.isProcessing ||
        oldWidget.isSpeaking != widget.isSpeaking) {
      _syncAnimation();
    }
  }

  void _syncAnimation() {
    // Only repeat continuously when actively listening, processing, or speaking
    // so idle frames rest crisply and save battery.
    if (_isActive) {
      if (!_controller.isAnimating) {
        _controller.repeat();
      }
    } else {
      if (_controller.isAnimating) {
        _controller.stop();
      }
      _controller.value = 0.0;
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  String _formatTime(int totalSeconds) {
    final mins = totalSeconds ~/ 60;
    final secs = totalSeconds % 60;
    return '${mins.toString().padLeft(2, '0')}:${secs.toString().padLeft(2, '0')}';
  }

  List<double> _expandedWaveformBars() {
    const targetCount = 32;
    if (widget.waveformLevels.isEmpty) {
      return List<double>.filled(targetCount, 0.08, growable: false);
    }
    final src = widget.waveformLevels;
    return List<double>.generate(targetCount, (i) {
      final raw = src[i % src.length].clamp(0.05, 1.0);
      // Center-weighted symmetry envelope similar to voice assistant waveforms
      final normDist = ((i - (targetCount - 1) / 2.0) / (targetCount / 2.0)).abs();
      final envelope = 1.0 - normDist * 0.42;
      return (raw * envelope).clamp(0.08, 1.0);
    }, growable: false);
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final isDark = colors.isDark;

    final Color accentColor;
    final Color secondaryGlowColor;
    final List<Color> coreGradient;
    final String statusText;
    final IconData orbIcon;

    if (widget.isProcessing) {
      accentColor = colors.warning;
      secondaryGlowColor = colors.secondary;
      coreGradient = isDark
          ? const [Color(0xFFFBBF24), Color(0xFFD97706), Color(0xFFB45309)]
          : const [Color(0xFFFCD34D), Color(0xFFF59E0B), Color(0xFFD97706)];
      statusText = widget.strings.processingStatusLabel;
      orbIcon = LucideIcons.loader;
    } else if (widget.isSpeaking) {
      accentColor = colors.success;
      secondaryGlowColor = const Color(0xFF0EA5E9);
      coreGradient = isDark
          ? const [Color(0xFF34D399), Color(0xFF10B981), Color(0xFF047857)]
          : const [Color(0xFF34D399), Color(0xFF16A34A), Color(0xFF15803D)];
      statusText = widget.strings.speakingStatusLabel;
      orbIcon = LucideIcons.volume2;
    } else if (widget.isListening) {
      accentColor = colors.primary;
      secondaryGlowColor = const Color(0xFF36D6FF);
      coreGradient = const [
        Color(0xFF36D6FF),
        Color(0xFF087BFF),
        Color(0xFF1769E8),
      ];
      statusText = widget.strings.listeningStatusLabel;
      orbIcon = LucideIcons.mic;
    } else {
      accentColor = colors.primary;
      secondaryGlowColor = const Color(0xFF36D6FF);
      coreGradient = isDark
          ? const [Color(0xFF5B8DF8), Color(0xFF3B6EF0), Color(0xFF1D4ED8)]
          : const [Color(0xFF38BDF8), Color(0xFF2166E8), Color(0xFF1755C8)];
      statusText = widget.strings.tapToSpeakLabel;
      orbIcon = LucideIcons.mic;
    }

    final orbDiameter = widget.compact ? 82.0 : 104.0;
    final containerHeight = widget.compact ? 124.0 : 148.0;
    final bars = _expandedWaveformBars();
    final hasTranscript =
        widget.isListening && widget.partialTranscript.trim().isNotEmpty;
    final hasActions = widget.isListening &&
        (widget.onCancelListening != null || widget.onStopAndSend != null);

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.xl),
        border: Border.all(
          color: _isActive
              ? accentColor.withValues(alpha: isDark ? 0.36 : 0.24)
              : colors.border,
          width: 1,
        ),
        boxShadow: AppShadows.card(colors),
      ),
      child: Stack(
        children: [
          // Subtle top atmospheric wash anchored strictly behind the orb region
          if (_isActive)
            Positioned.fill(
              child: IgnorePointer(
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(AppRadius.xl),
                    gradient: RadialGradient(
                      center: const Alignment(0, -0.62),
                      radius: 0.95,
                      colors: [
                        secondaryGlowColor.withValues(alpha: isDark ? 0.12 : 0.08),
                        Colors.transparent,
                      ],
                    ),
                  ),
                ),
              ),
            ),
          Padding(
            padding: EdgeInsets.symmetric(
              horizontal: AppSpacing.s16,
              vertical: widget.compact ? AppSpacing.s12 : AppSpacing.s16,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                // Sculptural Glass & Acoustic AI Voice Orb
                SizedBox(
                  height: containerHeight,
                  width: double.infinity,
                  child: AnimatedBuilder(
                    animation: _controller,
                    builder: (context, _) {
                      final t = disableAnim ? 0.0 : _controller.value;
                      final breathScale = (widget.isListening || widget.isSpeaking) &&
                              !disableAnim
                          ? 1.0 + 0.035 * math.sin(t * math.pi * 2)
                          : 1.0;

                      return Stack(
                        alignment: Alignment.center,
                        children: [
                          // Ethereal outer orbital sparks (outside orb radius only)
                          Positioned.fill(
                            child: IgnorePointer(
                              child: CustomPaint(
                                painter: _SiriAmbientParticlesPainter(
                                  progress: t,
                                  isActive: _isActive,
                                  accentColor: secondaryGlowColor,
                                  orbDiameter: orbDiameter,
                                  isDark: isDark,
                                ),
                              ),
                            ),
                          ),
                          // Smooth diffused radial aura behind the orb
                          Container(
                            width: orbDiameter * 1.48,
                            height: orbDiameter * 1.48,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              gradient: RadialGradient(
                                colors: [
                                  secondaryGlowColor.withValues(
                                    alpha: _isActive ? 0.28 : 0.16,
                                  ),
                                  accentColor.withValues(
                                    alpha: _isActive ? 0.12 : 0.05,
                                  ),
                                  Colors.transparent,
                                ],
                                stops: const [0.35, 0.68, 1.0],
                              ),
                            ),
                          ),
                          // Expanding concentric pulse rings only when actively listening/speaking
                          if (widget.isListening || widget.isSpeaking) ...[
                            _PulseRing(
                              progress: t,
                              baseSize: orbDiameter,
                              color: secondaryGlowColor,
                            ),
                            _PulseRing(
                              progress: (t + 0.5) % 1.0,
                              baseSize: orbDiameter,
                              color: accentColor,
                            ),
                          ],
                          // Double-bezel electric gradient orb CTA
                          Semantics(
                            button: true,
                            label: statusText,
                            child: Transform.scale(
                              scale: breathScale,
                              child: InkWell(
                                onTap: widget.onTapOrb,
                                customBorder: const CircleBorder(),
                                child: Container(
                                  width: orbDiameter,
                                  height: orbDiameter,
                                  padding: const EdgeInsets.all(5),
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    gradient: LinearGradient(
                                      begin: Alignment.topCenter,
                                      end: Alignment.bottomCenter,
                                      colors: isDark
                                          ? const [
                                              Color(0xFF23375C),
                                              Color(0xFF14213A),
                                            ]
                                          : const [
                                              Color(0xFFFFFFFF),
                                              Color(0xFFE7F0FF),
                                            ],
                                    ),
                                    border: Border.all(
                                      color: _isActive
                                          ? secondaryGlowColor.withValues(
                                              alpha: 0.72,
                                            )
                                          : (isDark
                                              ? accentColor.withValues(alpha: 0.35)
                                              : const Color(0xFFE4EEFF)),
                                      width: 1.5,
                                    ),
                                    boxShadow: [
                                      BoxShadow(
                                        color: accentColor.withValues(
                                          alpha: _isActive ? 0.24 : 0.14,
                                        ),
                                        blurRadius: _isActive ? 18 : 14,
                                        spreadRadius: -2,
                                        offset: const Offset(0, 4),
                                      ),
                                    ],
                                  ),
                                  child: DecoratedBox(
                                    decoration: BoxDecoration(
                                      shape: BoxShape.circle,
                                      gradient: LinearGradient(
                                        begin: Alignment.topLeft,
                                        end: Alignment.bottomRight,
                                        colors: coreGradient,
                                      ),
                                      border: Border.all(
                                        color: Colors.white.withValues(
                                          alpha: _isActive ? 0.55 : 0.38,
                                        ),
                                        width: 1.2,
                                      ),
                                    ),
                                    child: Stack(
                                      alignment: Alignment.center,
                                      children: [
                                        // Top specular glass highlight
                                        Positioned.fill(
                                          child: DecoratedBox(
                                            decoration: BoxDecoration(
                                              shape: BoxShape.circle,
                                              gradient: RadialGradient(
                                                center: const Alignment(
                                                  -0.35,
                                                  -0.45,
                                                ),
                                                radius: 0.85,
                                                colors: [
                                                  Colors.white.withValues(
                                                    alpha: 0.28,
                                                  ),
                                                  Colors.white.withValues(
                                                    alpha: 0.0,
                                                  ),
                                                ],
                                              ),
                                            ),
                                          ),
                                        ),
                                        if (widget.isProcessing)
                                          Transform.rotate(
                                            angle: t * math.pi * 2,
                                            child: Icon(
                                              orbIcon,
                                              size: widget.compact ? 30 : 38,
                                              color: colors.onPrimary,
                                            ),
                                          )
                                        else
                                          Icon(
                                            orbIcon,
                                            size: widget.compact ? 32 : 40,
                                            color: colors.onPrimary,
                                          ),
                                      ],
                                    ),
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ],
                      );
                    },
                  ),
                ),
                const SizedBox(height: AppSpacing.s12),

                // Symmetric Multi-Tone Acoustic Spectrum Visualizer
                SizedBox(
                  height: widget.compact ? 32 : 42,
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.center,
                    children: List<Widget>.generate(bars.length, (i) {
                      final ratio = bars[i];
                      final maxBarH = widget.compact ? 28.0 : 38.0;
                      final barH = (widget.isListening || widget.isSpeaking)
                          ? math.max(5.0, ratio * maxBarH)
                          : 5.0;
                      final centerProx = 1.0 -
                          ((i - (bars.length - 1) / 2.0) /
                                  (bars.length / 2.0))
                              .abs();
                      final barColor = _isActive
                          ? Color.lerp(
                              accentColor,
                              secondaryGlowColor,
                              centerProx * 0.72,
                            )!
                          : colors.textDisabled.withValues(alpha: 0.40);
                      return AnimatedContainer(
                        duration: const Duration(milliseconds: 90),
                        width: 3,
                        height: barH,
                        margin: const EdgeInsets.symmetric(horizontal: 1.5),
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          color: barColor,
                        ),
                      );
                    }),
                  ),
                ),
                const SizedBox(height: AppSpacing.s12),

                // Cohesive Status & Live Timer Pill
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.s12,
                    vertical: 6,
                  ),
                  decoration: BoxDecoration(
                    color: _isActive
                        ? accentColor.withValues(alpha: isDark ? 0.16 : 0.09)
                        : colors.surfaceAlt,
                    borderRadius: BorderRadius.circular(AppRadius.full),
                    border: Border.all(
                      color: _isActive
                          ? accentColor.withValues(alpha: 0.24)
                          : colors.border,
                    ),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        width: 8,
                        height: 8,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: _isActive ? accentColor : colors.textDisabled,
                        ),
                      ),
                      const SizedBox(width: AppSpacing.s8),
                      Text(
                        statusText,
                        style: context.appText.titleSmall?.copyWith(
                          color: _isActive ? accentColor : colors.textPrimary,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8),
                        child: Text(
                          '·',
                          style: context.appText.bodySmall?.copyWith(
                            color: colors.textSecondary,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      Text(
                        _formatTime(widget.recordingSeconds),
                        style: context.appText.bodySmall?.copyWith(
                          color: _isActive ? colors.textPrimary : colors.textSecondary,
                          fontWeight: FontWeight.w700,
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
                      ),
                    ],
                  ),
                ),

                // Live streaming speech transcript quote card
                if (hasTranscript) ...[
                  const SizedBox(height: AppSpacing.s12),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.s12,
                      vertical: 10,
                    ),
                    decoration: BoxDecoration(
                      color: colors.surfaceAlt.withValues(
                        alpha: isDark ? 0.85 : 0.72,
                      ),
                      borderRadius: BorderRadius.circular(AppRadius.lg),
                      border: Border.all(
                        color: accentColor.withValues(alpha: 0.22),
                      ),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        Container(
                          width: 3,
                          height: 22,
                          decoration: BoxDecoration(
                            color: accentColor,
                            borderRadius: BorderRadius.circular(AppRadius.full),
                          ),
                        ),
                        const SizedBox(width: AppSpacing.s12),
                        Expanded(
                          child: Text(
                            widget.partialTranscript,
                            maxLines: 3,
                            overflow: TextOverflow.ellipsis,
                            style: context.appText.bodyMedium?.copyWith(
                              color: colors.textPrimary,
                              fontWeight: FontWeight.w500,
                              height: 1.4,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],

                // Balanced Cancel & Send message CTA bar while listening
                if (hasActions) ...[
                  const SizedBox(height: AppSpacing.s16),
                  Row(
                    children: [
                      if (widget.onCancelListening != null)
                        Expanded(
                          flex: widget.onStopAndSend != null ? 4 : 1,
                          child: OutlinedButton.icon(
                            style: OutlinedButton.styleFrom(
                              minimumSize: const Size(0, 44),
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                                vertical: 10,
                              ),
                              backgroundColor: colors.surface,
                              foregroundColor: colors.textPrimary,
                              side: BorderSide(color: colors.border),
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(
                                  AppRadius.button,
                                ),
                              ),
                            ),
                            onPressed: widget.onCancelListening,
                            icon: const Icon(LucideIcons.x, size: 15),
                            label: Text(
                              widget.strings.cancelLabel,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ),
                      if (widget.onCancelListening != null &&
                          widget.onStopAndSend != null)
                        const SizedBox(width: AppSpacing.s12),
                      if (widget.onStopAndSend != null)
                        Expanded(
                          flex: widget.onCancelListening != null ? 6 : 1,
                          child: FilledButton.icon(
                            style: FilledButton.styleFrom(
                              minimumSize: const Size(0, 44),
                              padding: const EdgeInsets.symmetric(
                                horizontal: 14,
                                vertical: 10,
                              ),
                              backgroundColor: colors.primaryStrong,
                              foregroundColor: colors.onPrimary,
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(
                                  AppRadius.button,
                                ),
                              ),
                            ),
                            onPressed: widget.onStopAndSend,
                            icon: const Icon(LucideIcons.send, size: 15),
                            label: Text(
                              widget.strings.sendMessageTooltip,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ),
                    ],
                  ),
                ],

                const SizedBox(height: AppSpacing.s12),
                // Quiet AI Voice Assistant label footer
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      LucideIcons.sparkles,
                      size: 13,
                      color: _isActive ? accentColor : colors.primary,
                    ),
                    const SizedBox(width: 6),
                    Text(
                      widget.strings.aiVoiceAssistantLabel,
                      style: context.appText.bodySmall?.copyWith(
                        color: colors.textSecondary,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _PulseRing extends StatelessWidget {
  const _PulseRing({
    required this.progress,
    required this.baseSize,
    required this.color,
  });

  final double progress;
  final double baseSize;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final eased = Curves.easeOutCubic.transform(progress.clamp(0.0, 1.0));
    final scale = 1.0 + eased * 0.56;
    final opacity = (1.0 - eased) * 0.45;
    return IgnorePointer(
      child: Transform.scale(
        scale: scale,
        child: Container(
          width: baseSize,
          height: baseSize,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            border: Border.all(
              color: color.withValues(alpha: opacity),
              width: 1.8,
            ),
          ),
        ),
      ),
    );
  }
}

class _SiriAmbientParticlesPainter extends CustomPainter {
  const _SiriAmbientParticlesPainter({
    required this.progress,
    required this.isActive,
    required this.accentColor,
    required this.orbDiameter,
    required this.isDark,
  });

  final double progress;
  final bool isActive;
  final Color accentColor;
  final double orbDiameter;
  final bool isDark;

  @override
  void paint(Canvas canvas, Size size) {
    const count = 14;
    final minOrbit = orbDiameter * 0.62;
    final maxOrbit = math.min(size.width, size.height) * 0.48;
    final span = math.max(8.0, maxOrbit - minOrbit);

    for (var i = 0; i < count; i++) {
      // Strictly keep orbital sparkles outside the central voice orb
      final angle = i * 2.399963 + (isActive ? progress * math.pi * 2 : 0.0);
      final r = minOrbit + span * ((i % 4) / 3.0);
      final cx = size.width * 0.5 + math.cos(angle) * r;
      final cy = size.height * 0.5 + math.sin(angle) * r;
      final radius = 1.3 + (i % 3) * 0.6;
      final alpha = isActive
          ? (0.22 + 0.34 * (0.5 + 0.5 * math.sin(progress * math.pi * 2 + i)))
          : (isDark ? 0.24 : 0.18);

      canvas.drawCircle(
        Offset(cx, cy),
        radius,
        Paint()..color = accentColor.withValues(alpha: alpha),
      );
    }
  }

  @override
  bool shouldRepaint(covariant _SiriAmbientParticlesPainter oldDelegate) {
    return oldDelegate.progress != progress ||
        oldDelegate.isActive != isActive ||
        oldDelegate.accentColor != accentColor ||
        oldDelegate.orbDiameter != orbDiameter ||
        oldDelegate.isDark != isDark;
  }
}
