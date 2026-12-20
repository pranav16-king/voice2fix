import 'dart:async';
import 'dart:js_interop';
import 'dart:ui_web' as ui_web;

import 'package:flutter/widgets.dart';
import 'package:web/web.dart' as web;

import 'robot_web_embed.dart';

class _WebRobotEmbedHandle implements RobotWebEmbedHandle {
  _WebRobotEmbedHandle(this._iframe, this._sub);

  final web.HTMLIFrameElement _iframe;
  final StreamSubscription<web.MessageEvent>? _sub;

  @override
  void postVoiceState(String voiceState, double amplitude) {
    final win = _iframe.contentWindow;
    if (win == null) return;
    final payload = <String, Object?>{
      'type': 'voiceState',
      'state': voiceState,
      'level': amplitude,
    }.jsify();
    win.postMessage(payload, '*'.toJS);
  }

  @override
  void sendCommand(String command) {
    final win = _iframe.contentWindow;
    if (win == null) return;
    final payload = <String, Object?>{
      'type': 'robotCmd',
      'cmd': command,
    }.jsify();
    win.postMessage(payload, '*'.toJS);
  }

  @override
  void dispose() {
    unawaited(_sub?.cancel());
  }
}

int _robotEmbedSeq = 0;

Widget? buildRobotWebGLWidget({
  required String viewerUrl,
  required String initialState,
  required double initialAmplitude,
  required void Function(RobotWebEmbedHandle handle) onHandleCreated,
  VoidCallback? onReady,
  VoidCallback? onError,
}) {
  return _RobotWebGLHost(
    viewerUrl: viewerUrl,
    initialState: initialState,
    initialAmplitude: initialAmplitude,
    onHandleCreated: onHandleCreated,
    onReady: onReady,
    onError: onError,
  );
}

class _RobotWebGLHost extends StatefulWidget {
  const _RobotWebGLHost({
    required this.viewerUrl,
    required this.initialState,
    required this.initialAmplitude,
    required this.onHandleCreated,
    this.onReady,
    this.onError,
  });

  final String viewerUrl;
  final String initialState;
  final double initialAmplitude;
  final void Function(RobotWebEmbedHandle handle) onHandleCreated;
  final VoidCallback? onReady;
  final VoidCallback? onError;

  @override
  State<_RobotWebGLHost> createState() => _RobotWebGLHostState();
}

class _RobotWebGLHostState extends State<_RobotWebGLHost> {
  late final String _viewType;
  late final web.HTMLIFrameElement _iframe;
  late final _WebRobotEmbedHandle _handle;
  bool _readySignaled = false;

  @override
  void initState() {
    super.initState();
    _viewType = 'voice2fix-robot-3d-${++_robotEmbedSeq}';
    _iframe = (web.document.createElement('iframe') as web.HTMLIFrameElement)
      ..src = widget.viewerUrl
      ..allow = 'autoplay'
      ..style.border = 'none'
      ..style.width = '100%'
      ..style.height = '100%'
      ..style.backgroundColor = 'transparent'
      ..style.pointerEvents = 'none';

    final msgSub = web.window.onMessage.listen((event) {
      final raw = event.data?.dartify();
      if (raw is Map) {
        final type = raw['type']?.toString();
        if (type == 'robotReady') {
          if (!_readySignaled) {
            _readySignaled = true;
            widget.onReady?.call();
          }
          _handle.postVoiceState(widget.initialState, widget.initialAmplitude);
        } else if (type == 'robotError') {
          widget.onError?.call();
        }
      }
    });

    _iframe.onLoad.listen((_) {
      if (!mounted) return;
      _handle.postVoiceState(widget.initialState, widget.initialAmplitude);
    });
    _iframe.onError.listen((_) {
      if (mounted) widget.onError?.call();
    });

    _handle = _WebRobotEmbedHandle(_iframe, msgSub);

    ui_web.platformViewRegistry.registerViewFactory(
      _viewType,
      (int viewId) => _iframe,
    );

    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.onHandleCreated(_handle);
    });
  }

  @override
  void didUpdateWidget(covariant _RobotWebGLHost oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.viewerUrl != widget.viewerUrl) {
      _readySignaled = false;
      _iframe.src = widget.viewerUrl;
    }
  }

  @override
  void dispose() {
    _handle.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return HtmlElementView(viewType: _viewType);
  }
}
