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

  double _currentVolumeRatio() {
    if (!widget.isListening || widget.waveformLevels.isEmpty) return 0.0;
    var sum = 0.0;
    for (final level in widget.waveformLevels) {
      sum += level.clamp(0.0, 1.0);
    }
    return (sum / widget.waveformLevels.length).clamp(0.0, 1.0);
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disableAnim = MediaQuery.disableAnimationsOf(context);
    final isDark = colors.isDark;

    final Color accentColor;
    final String statusText;
    final IconData orbIcon;

    if (widget.isProcessing) {
      accentColor = colors.warning;
      statusText = widget.strings.processingStatusLabel;
      orbIcon = LucideIcons.loader;
    } else if (widget.isSpeaking) {
      accentColor = colors.success;
      statusText = widget.strings.speakingStatusLabel;
      orbIcon = LucideIcons.volume2;
    } else if (widget.isListening) {
      accentColor = colors.primary;
      statusText = widget.strings.listeningStatusLabel;
      orbIcon = LucideIcons.mic;
    } else {
      accentColor = colors.primary;
      statusText = widget.strings.tapToSpeakLabel;
      orbIcon = LucideIcons.mic;
    }

    final orbDiameter = widget.compact ? 84.0 : 112.0;
    final containerHeight = widget.compact ? 132.0 : 156.0;
    final bars = _expandedWaveformBars();
    final volumeRatio = _currentVolumeRatio();

    return Container(
      width: double.infinity,
      padding: EdgeInsets.symmetric(
        horizontal: AppSpacing.s16,
        vertical: widget.compact ? AppSpacing.s12 : AppSpacing.s16,
      ),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.xl),
        border: Border.all(
          color: _isActive
              ? accentColor.withValues(alpha: 0.45)
              : colors.border,
          width: _isActive ? 1.5 : 1,
        ),
        boxShadow: AppShadows.card(colors),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Orb & Ambient Particles + Dual Pulse Rings
          SizedBox(
            height: containerHeight,
            width: double.infinity,
            child: AnimatedBuilder(
              animation: _controller,
              builder: (context, _) {
                final t = disableAnim ? 0.0 : _controller.value;
                return Stack(
                  alignment: Alignment.center,
                  children: [
                    Positioned.fill(
                      child: IgnorePointer(
                        child: CustomPaint(
                          painter: _SiriAmbientParticlesPainter(
                            progress: t,
                            isActive: _isActive,
                            accentColor: accentColor,
                            isDark: isDark,
                          ),
                        ),
                      ),
                    ),
                    // Soft tri-tone glow halo behind the orb
                    Container(
                      width: orbDiameter * (1.42 + (widget.isListening ? math.sin(t * math.pi * 2) * 0.08 : 0.0)),
                      height: orbDiameter * (1.42 + (widget.isListening ? math.sin(t * math.pi * 2) * 0.08 : 0.0)),
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        gradient: RadialGradient(
                          colors: [
                            accentColor.withValues(alpha: _isActive ? 0.28 : 0.14),
                            colors.secondary.withValues(alpha: _isActive ? 0.10 : 0.04),
                            Colors.transparent,
                          ],
                        ),
                      ),
                    ),
                    // Expanding concentric radar pulse rings while actively listening/speaking
                    if (widget.isListening || widget.isSpeaking) ...[
                      _PulseRing(
                        progress: t,
                        baseSize: orbDiameter,
                        color: accentColor,
                      ),
                      _PulseRing(
                        progress: (t + 0.5) % 1.0,
                        baseSize: orbDiameter,
                        color: accentColor,
                      ),
                    ],
                    // Main Interactive Voice Orb Button
                    Semantics(
                      button: true,
                      label: statusText,
                      child: InkWell(
                        onTap: widget.onTapOrb,
                        customBorder: const CircleBorder(),
                        child: AnimatedContainer(
                          duration: AppMotion.fast,
                          width: orbDiameter,
                          height: orbDiameter,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            gradient: LinearGradient(
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                              colors: [
                                accentColor.withValues(
                                  alpha: _isActive ? 0.24 : 0.14,
                                ),
                                accentColor.withValues(
                                  alpha: _isActive ? 0.10 : 0.05,
                                ),
                              ],
                            ),
                            border: Border.all(
                              color: _isActive
                                  ? accentColor
                                  : colors.primary.withValues(alpha: 0.35),
                              width: 2.2,
                            ),
                            boxShadow: [
                              BoxShadow(
                                color: accentColor.withValues(
                                  alpha: _isActive ? 0.30 : 0.14,
                                ),
                                blurRadius: _isActive ? 24 : 16,
                                spreadRadius: _isActive ? 2 : 0,
                              ),
                            ],
                          ),
                          child: Center(
                            child: widget.isProcessing
                                ? Transform.rotate(
                                    angle: t * math.pi * 2,
                                    child: Icon(
                                      orbIcon,
                                      size: widget.compact ? 32 : 42,
                                      color: accentColor,
                                    ),
                                  )
                                : Icon(
                                    orbIcon,
                                    size: widget.compact ? 34 : 44,
                                    color: _isActive
                                        ? accentColor
                                        : colors.primaryStrong,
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

          // 32-Bar Audio Waveform Visualizer
          SizedBox(
            height: widget.compact ? 32 : 44,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.center,
              children: bars.map((ratio) {
                final maxBarH = widget.compact ? 28.0 : 40.0;
                final barH = (widget.isListening || widget.isSpeaking)
                    ? math.max(5.0, ratio * maxBarH)
                    : 5.0;
                return AnimatedContainer(
                  duration: const Duration(milliseconds: 90),
                  width: 3,
                  height: barH,
                  margin: const EdgeInsets.symmetric(horizontal: 1.5),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(AppRadius.full),
                    color: _isActive
                        ? accentColor
                        : colors.textDisabled.withValues(alpha: 0.45),
                  ),
                );
              }).toList(growable: false),
            ),
          ),
          const SizedBox(height: AppSpacing.s12),

          // Status Title + Monospace Timer MM:SS
          Text(
            statusText,
            textAlign: TextAlign.center,
            style: context.appText.titleMedium?.copyWith(
              color: _isActive ? accentColor : colors.textPrimary,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: AppSpacing.s4),
          Text(
            _formatTime(widget.recordingSeconds),
            style: context.appText.bodySmall?.copyWith(
              color: colors.textSecondary,
              fontWeight: FontWeight.w600,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
          ),

          // Real-Time Volume Level Indicator when actively listening
          if (widget.isListening) ...[
            const SizedBox(height: AppSpacing.s12),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  LucideIcons.volumeX,
                  size: 14,
                  color: colors.textSecondary,
                ),
                const SizedBox(width: AppSpacing.s8),
                ClipRRect(
                  borderRadius: BorderRadius.circular(AppRadius.full),
                  child: Container(
                    width: 112,
                    height: 6,
                    color: colors.surfaceAlt,
                    child: FractionallySizedBox(
                      alignment: Alignment.centerLeft,
                      widthFactor: volumeRatio.clamp(0.08, 1.0),
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          color: accentColor,
                          borderRadius: BorderRadius.circular(AppRadius.full),
                        ),
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.s8),
                Icon(
                  LucideIcons.volume2,
                  size: 14,
                  color: colors.textSecondary,
                ),
              ],
            ),
          ],

          // Live streaming partial speech caption
          if (widget.isListening && widget.partialTranscript.trim().isNotEmpty) ...[
            const SizedBox(height: AppSpacing.s12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.s12,
                vertical: AppSpacing.s8,
              ),
              decoration: BoxDecoration(
                color: colors.primaryLight.withValues(alpha: 0.7),
                borderRadius: BorderRadius.circular(AppRadius.md),
                border: Border.all(
                  color: colors.primary.withValues(alpha: 0.28),
                ),
              ),
              child: Text(
                widget.partialTranscript,
                textAlign: TextAlign.center,
                style: context.appText.bodyMedium?.copyWith(
                  color: colors.textPrimary,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
          ],

          // Explicit Cancel / Send actions while listening
          if (widget.isListening &&
              (widget.onCancelListening != null || widget.onStopAndSend != null)) ...[
            const SizedBox(height: AppSpacing.s12),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                if (widget.onCancelListening != null)
                  OutlinedButton.icon(
                    onPressed: widget.onCancelListening,
                    icon: const Icon(LucideIcons.x, size: 15),
                    label: Text(widget.strings.cancelLabel),
                  ),
                if (widget.onCancelListening != null &&
                    widget.onStopAndSend != null)
                  const SizedBox(width: AppSpacing.s12),
                if (widget.onStopAndSend != null)
                  FilledButton.icon(
                    style: FilledButton.styleFrom(
                      backgroundColor: colors.primaryStrong,
                    ),
                    onPressed: widget.onStopAndSend,
                    icon: const Icon(LucideIcons.send, size: 15),
                    label: Text(widget.strings.sendMessageTooltip),
                  ),
              ],
            ),
          ],

          const SizedBox(height: AppSpacing.s12),
          // AI Voice Assistant Sparkle Indicator
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                LucideIcons.sparkles,
                size: 14,
                color: _isActive ? accentColor : colors.primary,
              ),
              const SizedBox(width: AppSpacing.s4),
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
    final scale = 1.0 + progress * 0.65;
    final opacity = (1.0 - progress).clamp(0.0, 0.55);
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
              width: 2,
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
    required this.isDark,
  });

  final double progress;
  final bool isActive;
  final Color accentColor;
  final bool isDark;

  @override
  void paint(Canvas canvas, Size size) {
    const count = 20;
    for (var i = 0; i < count; i++) {
      // Deterministic orbital/drifting layout with golden-angle distribution
      final angle = i * 2.399963 + (isActive ? progress * math.pi * 2 : 0.0);
      final radiusFactor = 0.24 + ((i % 5) * 0.075);
      final rx = size.width * 0.45 * radiusFactor;
      final ry = size.height * 0.45 * radiusFactor;
      final cx = size.width * 0.5 + math.cos(angle) * rx;
      final cy = size.height * 0.5 + math.sin(angle * 1.15) * ry;
      final radius = 1.4 + (i % 3) * 0.85;
      final alpha = isActive
          ? (0.20 + 0.30 * (0.5 + 0.5 * math.sin(progress * math.pi * 2 + i)))
          : (isDark ? 0.22 : 0.16);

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
        oldDelegate.isDark != isDark;
  }
}
