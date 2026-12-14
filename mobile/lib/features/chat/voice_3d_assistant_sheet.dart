import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../../core/config/api_config.dart';
import '../../core/i18n/locale_provider.dart';
import '../../core/theme/app_tokens.dart';
import 'chat_provider.dart';
import 'robot_web_embed.dart';

/// Launches/toggles the compact movable corner 3D AI Agent inside Chat
/// without opening a separate modal/screen.
Future<void> showVoice3dAssistantSheet(
  BuildContext context, {
  bool autoStartListening = false,
}) {
  return ProviderScope.containerOf(context, listen: false)
      .read(chatProvider.notifier)
      .toggle3dAgentDock(autoListen: autoStartListening);
}

/// Compact, translucent 3D GENKUB AI Agent companion anchored on one side
/// of the Chat viewport. Supports:
/// - Opening on mic tap and closing on mic re-tap (or X)
/// - Live Listen -> live partial words -> AI Chat reply & Speak -> auto re-listen
/// - Long-press anywhere (or drag top grip) to move freely around the screen
class Voice3dFloatingAgent extends ConsumerStatefulWidget {
  const Voice3dFloatingAgent({
    super.key,
    required this.isDraggingPosition,
    required this.onPanStart,
    required this.onPanUpdate,
    required this.onPanEnd,
    required this.onLongPressStart,
    required this.onLongPressMoveUpdate,
    required this.onLongPressEnd,
  });

  final bool isDraggingPosition;
  final GestureDragStartCallback onPanStart;
  final GestureDragUpdateCallback onPanUpdate;
  final GestureDragEndCallback onPanEnd;
  final GestureLongPressStartCallback onLongPressStart;
  final GestureLongPressMoveUpdateCallback onLongPressMoveUpdate;
  final GestureLongPressEndCallback onLongPressEnd;

  static const double cardWidth = 158;
  static const double cardHeight = 198;

  @override
  ConsumerState<Voice3dFloatingAgent> createState() =>
      _Voice3dFloatingAgentState();
}

class _Voice3dFloatingAgentState extends ConsumerState<Voice3dFloatingAgent> {
  Timer? _autoRelistenTimer;

  @override
  void dispose() {
    _autoRelistenTimer?.cancel();
    super.dispose();
  }

  String _voiceStateFor(ChatState chat) {
    if (chat.isRecording) return 'listening';
    if (chat.isSending) return 'thinking';
    if (chat.isSpeaking) return 'speaking';
    return 'idle';
  }

  double _currentAmplitude(ChatState chat) {
    if (chat.waveformLevels.isEmpty) return 0.35;
    return chat.waveformLevels.last.clamp(0.0, 1.0);
  }

  String _fmtTimer(int secs) {
    final m = (secs ~/ 60).toString().padLeft(2, '0');
    final s = (secs % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    ref.listen<bool>(
      chatProvider.select((s) => s.isSpeaking),
      (prev, next) {
        if (prev == true && !next) {
          _autoRelistenTimer?.cancel();
          _autoRelistenTimer = Timer(const Duration(milliseconds: 280), () {
            if (!mounted) return;
            final current = ref.read(chatProvider);
            if (current.is3dAgentVisible &&
                current.liveTalkEnabled &&
                !current.isRecording &&
                !current.isSending &&
                !current.isSpeaking &&
                current.errorBanner == null) {
              unawaited(ref.read(chatProvider.notifier).startRecording());
            }
          });
        }
      },
    );

    final strings = ref.watch(stringsProvider);
    final chat = ref.watch(chatProvider);
    final notifier = ref.read(chatProvider.notifier);
    final baseUrl = ref.watch(apiBaseUrlProvider);

    final voiceState = _voiceStateFor(chat);
    final amplitude = _currentAmplitude(chat);

    final statusText = switch (voiceState) {
      'listening' => chat.livePartialTranscript.trim().isNotEmpty
          ? '"${chat.livePartialTranscript.trim()}"'
          : '${strings.listeningStatusLabel} ${_fmtTimer(chat.recordingSeconds)}',
      'thinking' => strings.thinkingLabel,
      'speaking' => strings.speakingStatusLabel,
      _ => strings.voice3dTapToListen,
    };

    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onPanStart: widget.onPanStart,
      onPanUpdate: widget.onPanUpdate,
      onPanEnd: widget.onPanEnd,
      onLongPressStart: widget.onLongPressStart,
      onLongPressMoveUpdate: widget.onLongPressMoveUpdate,
      onLongPressEnd: widget.onLongPressEnd,
      child: AnimatedScale(
        scale: widget.isDraggingPosition ? 1.05 : 1.0,
        duration: AppMotion.fast,
        child: SizedBox(
          width: Voice3dFloatingAgent.cardWidth,
          height: Voice3dFloatingAgent.cardHeight,
          child: Column(
            children: [
              // Floating speech & emotion bubble ABOVE the 3D robot (no rectangular box behind robot)
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 2),
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: HealthOsTokens.bgSurface.withValues(alpha: 0.96),
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    border: Border.all(color: HealthOsTokens.borderHairline),
                    boxShadow: AppShadows.shadow2,
                  ),
                  child: Row(
                    children: [
                      if (voiceState == 'listening')
                        _MiniWaveBarsIndicator(
                          color: HealthOsTokens.green500,
                          amplitude: amplitude,
                        )
                      else if (voiceState == 'thinking')
                        const _MiniThinkingDotsIndicator(
                          color: HealthOsTokens.lav700,
                        )
                      else if (voiceState == 'speaking')
                        const _MiniWaveBarsIndicator(
                          color: HealthOsTokens.blue600,
                          amplitude: 0.8,
                        )
                      else
                        Icon(
                          widget.isDraggingPosition
                              ? LucideIcons.move
                              : LucideIcons.gripHorizontal,
                          size: 12,
                          color: HealthOsTokens.ink500,
                        ),
                      const SizedBox(width: 5),
                      Expanded(
                        child: Text(
                          widget.isDraggingPosition
                              ? strings.ctrlMove
                              : statusText,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: context.appText.labelMedium?.copyWith(
                            fontSize: 11,
                            fontWeight: FontWeight.w500,
                            color: switch (voiceState) {
                              'listening' => HealthOsTokens.green700,
                              'thinking' => HealthOsTokens.lav700,
                              'speaking' => HealthOsTokens.blue800,
                              _ => HealthOsTokens.ink900,
                            },
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),

              // Transparent 3D WebGL GENKUB Robot floating cleanly without card background;
              // IgnorePointer lets users drag directly on the 3D model to reposition it anywhere.
              Expanded(
                child: IgnorePointer(
                  ignoring: true,
                  child: _Voice3dRobotStage(
                    baseUrl: baseUrl,
                    isDark: false,
                    voiceState: voiceState,
                    amplitude: amplitude,
                  ),
                ),
              ),

              // Compact floating micro controls tucked neatly under the robot
              Padding(
                padding: const EdgeInsets.only(bottom: 2),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Material(
                      color: Colors.transparent,
                      child: InkWell(
                        borderRadius: BorderRadius.circular(AppRadius.full),
                        onTap: chat.isSending && !chat.isRecording
                            ? null
                            : () {
                                HapticFeedback.mediumImpact();
                                notifier.unlockAudioGesture();
                                _autoRelistenTimer?.cancel();
                                if (chat.isRecording) {
                                  unawaited(notifier.stopAndSendRecording());
                                } else {
                                  if (chat.isSpeaking) {
                                    unawaited(notifier.stopSpeaking());
                                  }
                                  unawaited(notifier.startRecording());
                                }
                              },
                        child: Container(
                          height: 30,
                          padding: const EdgeInsets.symmetric(horizontal: 10),
                          decoration: BoxDecoration(
                            color: chat.isRecording
                                ? HealthOsTokens.green500
                                : (voiceState == 'thinking'
                                    ? HealthOsTokens.lav400
                                    : HealthOsTokens.ink800),
                            borderRadius: BorderRadius.circular(AppRadius.full),
                            boxShadow: AppShadows.shadow2,
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                chat.isRecording
                                    ? LucideIcons.square
                                    : LucideIcons.mic,
                                size: 13,
                                color: voiceState == 'thinking'
                                    ? HealthOsTokens.ink900
                                    : HealthOsTokens.onDark,
                              ),
                              const SizedBox(width: 4),
                              Text(
                                chat.isRecording
                                    ? strings.voice3dStopListening
                                    : strings.voice3dTapToListen,
                                style: context.appText.labelMedium?.copyWith(
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w500,
                                  color: voiceState == 'thinking'
                                      ? HealthOsTokens.ink900
                                      : HealthOsTokens.onDark,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 5),
                    Tooltip(
                      message: strings.voice3dBackToChat,
                      child: Material(
                        color: Colors.transparent,
                        child: InkWell(
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          onTap: () {
                            _autoRelistenTimer?.cancel();
                            unawaited(notifier.close3dAgentDock());
                          },
                          child: Container(
                            width: 28,
                            height: 28,
                            decoration: const BoxDecoration(
                              shape: BoxShape.circle,
                              color: HealthOsTokens.bgSurface,
                              boxShadow: AppShadows.shadow2,
                            ),
                            child: const Icon(
                              LucideIcons.x,
                              size: 13,
                              color: HealthOsTokens.ink800,
                            ),
                          ),
                        ),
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

class _MiniWaveBarsIndicator extends StatefulWidget {
  const _MiniWaveBarsIndicator({
    required this.color,
    required this.amplitude,
  });

  final Color color;
  final double amplitude;

  @override
  State<_MiniWaveBarsIndicator> createState() => _MiniWaveBarsIndicatorState();
}

class _MiniWaveBarsIndicatorState extends State<_MiniWaveBarsIndicator>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 650),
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
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        return Row(
          mainAxisSize: MainAxisSize.min,
          children: List.generate(3, (i) {
            final t = (_controller.value * 2 * 3.14159) + (i * 1.4);
            final wave = 0.45 +
                0.55 * (0.5 + 0.5 * (t.remainder(6.283) > 3.14 ? -1.0 : 1.0));
            final h =
                (5.0 + wave * (6.0 + widget.amplitude * 4.0)).clamp(4.0, 14.0);
            return Container(
              width: 2.5,
              height: h,
              margin: const EdgeInsets.only(right: 2),
              decoration: BoxDecoration(
                color: widget.color,
                borderRadius: BorderRadius.circular(AppRadius.full),
              ),
            );
          }),
        );
      },
    );
  }
}

class _MiniThinkingDotsIndicator extends StatefulWidget {
  const _MiniThinkingDotsIndicator({required this.color});

  final Color color;

  @override
  State<_MiniThinkingDotsIndicator> createState() =>
      _MiniThinkingDotsIndicatorState();
}

class _MiniThinkingDotsIndicatorState extends State<_MiniThinkingDotsIndicator>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 850),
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
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        return Row(
          mainAxisSize: MainAxisSize.min,
          children: List.generate(3, (i) {
            final active = ((_controller.value * 3).floor() % 3) == i;
            return Container(
              width: 4.5,
              height: 4.5,
              margin: const EdgeInsets.only(right: 2.5),
              decoration: BoxDecoration(
                color: widget.color.withValues(alpha: active ? 1.0 : 0.3),
                shape: BoxShape.circle,
              ),
            );
          }),
        );
      },
    );
  }
}

class _Voice3dRobotStage extends StatefulWidget {
  const _Voice3dRobotStage({
    required this.baseUrl,
    required this.isDark,
    required this.voiceState,
    required this.amplitude,
  });

  final String baseUrl;
  final bool isDark;
  final String voiceState;
  final double amplitude;

  @override
  State<_Voice3dRobotStage> createState() => _Voice3dRobotStageState();
}

class _Voice3dRobotStageState extends State<_Voice3dRobotStage> {
  WebViewController? _webController;
  RobotWebEmbedHandle? _webEmbedHandle;
  String? _webViewerUrl;
  bool _webReady = false;
  bool _webError = false;

  @override
  void initState() {
    super.initState();
    _initWebViewIfAvailable();
  }

  void _initWebViewIfAvailable() {
    final themeParam = widget.isDark ? 'dark' : 'light';
    final url =
        '${widget.baseUrl}/api/assets/3d/robot-viewer?theme=$themeParam&state=${widget.voiceState}&transparent=1';
    if (kIsWeb) {
      _webViewerUrl = url;
      return;
    }
    if (WebViewPlatform.instance == null) return;
    try {
      final controller = WebViewController()
        ..setJavaScriptMode(JavaScriptMode.unrestricted)
        ..setBackgroundColor(Colors.transparent)
        ..addJavaScriptChannel(
          'VoiceBridge',
          onMessageReceived: (msg) {
            if (!mounted) return;
            if (msg.message == 'ready') {
              setState(() => _webReady = true);
              _pushVoiceStateToWeb();
            } else if (msg.message.startsWith('error:')) {
              setState(() => _webError = true);
            }
          },
        )
        ..setNavigationDelegate(
          NavigationDelegate(
            onWebResourceError: (_) {
              if (mounted) setState(() => _webError = true);
            },
          ),
        )
        ..loadRequest(Uri.parse(url));
      _webController = controller;
    } catch (_) {
      _webError = true;
    }
  }

  void _pushVoiceStateToWeb() {
    if (kIsWeb) {
      _webEmbedHandle?.postVoiceState(widget.voiceState, widget.amplitude);
      return;
    }
    final controller = _webController;
    if (controller == null || !_webReady) return;
    unawaited(controller.runJavaScript(
      "window.setVoiceState && window.setVoiceState('${widget.voiceState}', ${widget.amplitude.toStringAsFixed(3)});",
    ));
  }

  @override
  void didUpdateWidget(covariant _Voice3dRobotStage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.voiceState != widget.voiceState ||
        (oldWidget.amplitude - widget.amplitude).abs() > 0.06) {
      _pushVoiceStateToWeb();
    }
  }

  @override
  void dispose() {
    _webEmbedHandle?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final showMobileWebView = _webController != null && !_webError;
    final showBrowserWebGL = kIsWeb && _webViewerUrl != null && !_webError;
    return Stack(
      alignment: Alignment.center,
      children: [
        if (showMobileWebView)
          Positioned.fill(
            child: AnimatedOpacity(
              opacity: _webReady ? 1 : 0,
              duration: AppMotion.tabFade,
              child: WebViewWidget(controller: _webController!),
            ),
          )
        else if (showBrowserWebGL)
          Positioned.fill(
            child: buildRobotWebGLWidget(
                  viewerUrl: _webViewerUrl!,
                  initialState: widget.voiceState,
                  initialAmplitude: widget.amplitude,
                  onHandleCreated: (handle) {
                    _webEmbedHandle = handle;
                    _pushVoiceStateToWeb();
                  },
                  onReady: _pushVoiceStateToWeb,
                  onError: () {
                    if (mounted) setState(() => _webError = true);
                  },
                ) ??
                const SizedBox.shrink(),
          ),
      ],
    );
  }
}
