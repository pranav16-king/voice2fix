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
import 'local_3d_asset_server.dart';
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

class _Voice3dFloatingAgentState extends ConsumerState<Voice3dFloatingAgent>
    with SingleTickerProviderStateMixin {
  int _waveSeq = 0;
  late final AnimationController _auraController = AnimationController(
    vsync: this,
    duration: AppMotion.glowBreathing,
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final disableMotion = MediaQuery.of(context).disableAnimations ||
        !AppMotion.enableContinuousAnimations;
    if (disableMotion) {
      _auraController.stop();
    } else if (!_auraController.isAnimating) {
      _auraController.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _auraController.dispose();
    super.dispose();
  }

  String _voiceStateFor(ChatState chat) {
    if (chat.isConfirming) return 'researching';
    if (chat.isSending ||
        chat.isModifying ||
        chat.voicePhase == VoiceConversationPhase.processing) {
      return chat.isCheckingIntent ? 'thinking' : 'researching';
    }
    if (chat.voicePhase == VoiceConversationPhase.finalizingTranscript ||
        chat.voicePhase == VoiceConversationPhase.validatingLanguage) {
      return 'thinking';
    }
    if (chat.isSpeaking ||
        chat.voicePhase == VoiceConversationPhase.aiSpeaking) {
      return chat.agentMood == 'sad' ? 'sad' : 'speaking';
    }
    if (chat.voicePhase == VoiceConversationPhase.waitingForContinuation ||
        chat.voicePhase == VoiceConversationPhase.userSpeaking ||
        chat.voicePhase == VoiceConversationPhase.interrupted ||
        chat.isListening) {
      return 'listening';
    }
    if (chat.voicePhase == VoiceConversationPhase.connecting ||
        chat.voicePhase == VoiceConversationPhase.reconnecting) {
      return 'thinking';
    }
    if (chat.errorBanner != null ||
        chat.voicePhase == VoiceConversationPhase.error ||
        chat.agentMood == 'sad') {
      return 'sad';
    }
    if (chat.agentMood == 'happy') return 'happy';
    return 'idle';
  }

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final chat = ref.watch(chatProvider);
    final notifier = ref.read(chatProvider.notifier);
    final baseUrl = ref.watch(apiBaseUrlProvider);

    final voiceState = _voiceStateFor(chat);

    final partial = chat.livePartialTranscript.trim();
    final buffered = chat.bufferedUtterance.trim();
    final statusText = switch (chat.voicePhase) {
      VoiceConversationPhase.waitingForContinuation => buffered.isNotEmpty
          ? '"$buffered..."'
          : strings.listeningStatusLabel,
      VoiceConversationPhase.finalizingTranscript => strings.thinkingLabel,
      VoiceConversationPhase.validatingLanguage => strings.thinkingLabel,
      VoiceConversationPhase.interrupted => strings.listeningStatusLabel,
      _ => switch (voiceState) {
          'listening' => partial.isNotEmpty
              ? '"$partial"'
              : (buffered.isNotEmpty
                  ? '"$buffered..."'
                  : strings.listeningStatusLabel),
          'thinking' => strings.thinkingLabel,
          'researching' => strings.researchingLabel,
          'speaking' => strings.speakingStatusLabel,
          'happy' => strings.happyStatusLabel,
          'sad' => strings.notFoundStatusLabel,
          _ => strings.voice3dReadyNext,
        },
    };

    final auraColor = switch (voiceState) {
      'listening' => HealthOsTokens.greenGlow,
      'thinking' => HealthOsTokens.lav400,
      'researching' => HealthOsTokens.blue400,
      'speaking' => HealthOsTokens.blue300,
      'happy' => HealthOsTokens.green500,
      'sad' => HealthOsTokens.orange500,
      _ => HealthOsTokens.blue300,
    };

    final bubbleBorderColor = switch (voiceState) {
      'listening' => HealthOsTokens.green500.withValues(alpha: 0.45),
      'thinking' => HealthOsTokens.lav400.withValues(alpha: 0.55),
      'researching' => HealthOsTokens.blue400.withValues(alpha: 0.55),
      'speaking' => HealthOsTokens.blue600.withValues(alpha: 0.45),
      'happy' => HealthOsTokens.green500.withValues(alpha: 0.5),
      'sad' => HealthOsTokens.orange500.withValues(alpha: 0.55),
      _ => HealthOsTokens.borderHairline,
    };

    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0.88, end: 1.0),
      duration: AppMotion.sheet,
      curve: AppMotion.sheetSpring,
      builder: (context, introScale, child) {
        if (introScale >= 0.999) return child!;
        return Transform.scale(
          scale: introScale,
          child: child,
        );
      },
      child: GestureDetector(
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
              // Compact live speech/emotion bubble + unobtrusive close (X) inline at top
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 2),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    Expanded(
                      child: AnimatedContainer(
                        duration: AppMotion.fast,
                        curve: AppMotion.easeOut,
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 5,
                        ),
                        decoration: BoxDecoration(
                          color: HealthOsTokens.bgSurface.withValues(alpha: 0.96),
                          borderRadius: BorderRadius.circular(AppRadius.md),
                          border: Border.all(color: bubbleBorderColor),
                          boxShadow: AppShadows.shadow2,
                        ),
                        child: AnimatedSwitcher(
                          duration: AppMotion.tabFade,
                          switchInCurve: AppMotion.easeOut,
                          switchOutCurve: AppMotion.easeOut,
                          child: Row(
                            key: ValueKey<String>('$voiceState|$statusText'),
                            children: [
                              if (voiceState == 'listening')
                                ValueListenableBuilder<double>(
                                  valueListenable: notifier.micLevelNotifier,
                                  builder: (_, amp, __) =>
                                      _MiniWaveBarsIndicator(
                                    color: HealthOsTokens.green500,
                                    amplitude: amp,
                                  ),
                                )
                              else if (voiceState == 'thinking')
                                const _MiniThinkingDotsIndicator(
                                  color: HealthOsTokens.lav700,
                                )
                              else if (voiceState == 'researching')
                                const _MiniThinkingDotsIndicator(
                                  color: HealthOsTokens.blue600,
                                )
                              else if (voiceState == 'speaking')
                                const _MiniWaveBarsIndicator(
                                  color: HealthOsTokens.blue600,
                                  amplitude: 0.8,
                                )
                              else if (voiceState == 'happy')
                                const Icon(
                                  LucideIcons.smile,
                                  size: 13,
                                  color: HealthOsTokens.green700,
                                )
                              else if (voiceState == 'sad')
                                const Icon(
                                  LucideIcons.frown,
                                  size: 13,
                                  color: HealthOsTokens.orange500,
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
                                      'listening' || 'happy' =>
                                        HealthOsTokens.green700,
                                      'thinking' => HealthOsTokens.lav700,
                                      'researching' || 'speaking' =>
                                        HealthOsTokens.blue800,
                                      'sad' => HealthOsTokens.orange500,
                                      _ => HealthOsTokens.ink900,
                                    },
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 4),
                    Tooltip(
                      message: strings.voice3dBackToChat,
                      child: Material(
                        color: Colors.transparent,
                        child: InkWell(
                          borderRadius: BorderRadius.circular(AppRadius.full),
                          onTap: () {
                            unawaited(notifier.close3dAgentDock());
                          },
                          child: Container(
                            width: 26,
                            height: 26,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: HealthOsTokens.bgSurface
                                  .withValues(alpha: 0.96),
                              border: Border.all(
                                color: HealthOsTokens.borderHairline,
                              ),
                              boxShadow: AppShadows.shadow2,
                            ),
                            child: const Icon(
                              LucideIcons.x,
                              size: 12,
                              color: HealthOsTokens.ink800,
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // Transparent 3D WebGL GENKUB Robot with soft breathing HealthOS glow orb aura behind it;
              // Tap triggers playful wave & resumes live listening cleanly; drag/long-press repositions anywhere.
              Expanded(
                child: GestureDetector(
                  behavior: HitTestBehavior.translucent,
                  onTap: () {
                    HapticFeedback.lightImpact();
                    notifier.unlockAudioGesture();
                    setState(() => _waveSeq++);
                    if (chat.isSpeaking) {
                      unawaited(notifier.stopSpeaking().then((_) {
                        if (mounted) {
                          unawaited(notifier.startListening());
                        }
                      }));
                    } else if (!chat.isListening && !chat.isSending) {
                      unawaited(notifier.startListening());
                    }
                  },
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      RepaintBoundary(
                        child: AnimatedBuilder(
                          animation: _auraController,
                        builder: (context, _) {
                          final breathScale =
                              0.94 + _auraController.value * 0.12;
                          return Transform.scale(
                            scale: breathScale,
                            child: Container(
                              width: 118,
                              height: 118,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                gradient: RadialGradient(
                                  colors: [
                                    auraColor.withValues(alpha: 0.34),
                                    auraColor.withValues(alpha: 0.12),
                                    auraColor.withValues(alpha: 0.0),
                                  ],
                                  stops: const [0.0, 0.55, 1.0],
                                ),
                              ),
                            ),
                          );
                        },
                      ),
                      ),
                      Positioned.fill(
                        child: RepaintBoundary(
                          child: IgnorePointer(
                            ignoring: true,
                            child: ValueListenableBuilder<double>(
                              valueListenable: notifier.micLevelNotifier,
                              builder: (_, amp, __) => _Voice3dRobotStage(
                                baseUrl: baseUrl,
                                isDark: false,
                                voiceState: voiceState,
                                amplitude: amp,
                                waveSeq: _waveSeq,
                              ),
                            ),
                          ),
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
    required this.waveSeq,
  });

  final String baseUrl;
  final bool isDark;
  final String voiceState;
  final double amplitude;
  final int waveSeq;

  @override
  State<_Voice3dRobotStage> createState() => _Voice3dRobotStageState();
}

class _Voice3dRobotStageState extends State<_Voice3dRobotStage> {
  WebViewController? _webController;
  RobotWebEmbedHandle? _webEmbedHandle;
  String? _webViewerUrl;
  Timer? _fallbackWatchdog;
  bool _triedBackendFallback = false;
  bool _webReady = false;
  bool _webError = false;

  @override
  void initState() {
    super.initState();
    unawaited(_initWebViewIfAvailable());
  }

  String _safeStateParam() {
    final normalizedState = widget.voiceState.trim().toLowerCase();
    return switch (normalizedState) {
      'listening' ||
      'thinking' ||
      'researching' ||
      'speaking' ||
      'happy' ||
      'sad' =>
        normalizedState,
      _ => 'idle',
    };
  }

  String _backendViewerUrl() {
    final themeParam = widget.isDark ? 'dark' : 'light';
    return '${widget.baseUrl}/api/assets/3d/robot-viewer?theme=$themeParam&state=${_safeStateParam()}&transparent=1';
  }

  void _armFallbackWatchdog() {
    _fallbackWatchdog?.cancel();
    _fallbackWatchdog = Timer(const Duration(seconds: 3), () {
      if (!mounted || _webReady || _triedBackendFallback) return;
      _fallbackToBackendViewer();
    });
  }

  void _fallbackToBackendViewer() {
    if (!mounted || _triedBackendFallback) {
      if (mounted && !_webReady) setState(() => _webError = true);
      return;
    }
    _triedBackendFallback = true;
    final fallbackUrl = _backendViewerUrl();
    if (kIsWeb) {
      setState(() {
        _webError = false;
        _webViewerUrl = fallbackUrl;
      });
      return;
    }
    final controller = _webController;
    if (controller != null) {
      setState(() => _webError = false);
      unawaited(controller.loadRequest(Uri.parse(fallbackUrl)));
    } else {
      setState(() => _webError = true);
    }
  }

  Future<void> _initWebViewIfAvailable() async {
    final themeParam = widget.isDark ? 'dark' : 'light';
    final safeState = _safeStateParam();

    if (kIsWeb) {
      _webViewerUrl =
          'assets/assets/3d/robot_viewer.html?theme=$themeParam&state=$safeState&transparent=1';
      _armFallbackWatchdog();
      return;
    }

    if (WebViewPlatform.instance == null) return;
    final localUrl = await ensureLocal3dViewerUrl(
      isDark: widget.isDark,
      voiceState: safeState,
      transparent: true,
    );
    if (!mounted) return;

    final targetUrl = localUrl ?? _backendViewerUrl();
    if (localUrl == null) _triedBackendFallback = true;

    try {
      final controller = WebViewController()
        ..setJavaScriptMode(JavaScriptMode.unrestricted)
        ..setBackgroundColor(Colors.transparent)
        ..addJavaScriptChannel(
          'VoiceBridge',
          onMessageReceived: (msg) {
            if (!mounted) return;
            if (msg.message == 'ready') {
              _fallbackWatchdog?.cancel();
              setState(() {
                _webReady = true;
                _webError = false;
              });
              _pushVoiceStateToWeb();
            } else if (msg.message.startsWith('error:')) {
              _fallbackToBackendViewer();
            }
          },
        )
        ..setNavigationDelegate(
          NavigationDelegate(
            onPageFinished: (_) {
              if (!mounted || _webReady) return;
              // Allow Three.js module + GLB a moment to post 'ready', otherwise ensure visibility
              Timer(const Duration(milliseconds: 600), () {
                if (mounted && !_webReady && !_webError) {
                  setState(() => _webReady = true);
                  _pushVoiceStateToWeb();
                }
              });
            },
            onWebResourceError: (err) {
              if (err.isForMainFrame == true) {
                _fallbackToBackendViewer();
              }
            },
          ),
        )
        ..loadRequest(Uri.parse(targetUrl));
      _armFallbackWatchdog();
      setState(() => _webController = controller);
    } catch (_) {
      _fallbackToBackendViewer();
    }
  }

  void _sendWaveCommand() {
    if (kIsWeb) {
      _webEmbedHandle?.sendCommand('wave');
      return;
    }
    final controller = _webController;
    if (controller == null || !_webReady) return;
    unawaited(controller.runJavaScript(
      "window.robotAction && window.robotAction('wave');",
    ));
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
    if (oldWidget.waveSeq != widget.waveSeq) {
      _sendWaveCommand();
    }
  }

  @override
  void dispose() {
    _fallbackWatchdog?.cancel();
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
            child: WebViewWidget(controller: _webController!),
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
                  onReady: () {
                    _fallbackWatchdog?.cancel();
                    if (mounted && !_webReady) {
                      setState(() {
                        _webReady = true;
                        _webError = false;
                      });
                    }
                    _pushVoiceStateToWeb();
                  },
                  onError: _fallbackToBackendViewer,
                ) ??
                const SizedBox.shrink(),
          ),
      ],
    );
  }
}
