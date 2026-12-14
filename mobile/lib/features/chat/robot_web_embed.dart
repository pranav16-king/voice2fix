import 'package:flutter/widgets.dart';

import 'robot_web_embed_stub.dart'
    if (dart.library.js_interop) 'robot_web_embed_web.dart' as impl;

/// Controller bridge for sending live voice state & camera commands into an embedded WebGL 3D viewer.
abstract class RobotWebEmbedHandle {
  void postVoiceState(String voiceState, double amplitude);
  void sendCommand(String command);
  void dispose();
}

/// Builds a platform WebGL 3D `<iframe>` view on Flutter Web (returns null on IO/mobile).
Widget? buildRobotWebGLWidget({
  required String viewerUrl,
  required String initialState,
  required double initialAmplitude,
  required void Function(RobotWebEmbedHandle handle) onHandleCreated,
  VoidCallback? onReady,
  VoidCallback? onError,
}) =>
    impl.buildRobotWebGLWidget(
      viewerUrl: viewerUrl,
      initialState: initialState,
      initialAmplitude: initialAmplitude,
      onHandleCreated: onHandleCreated,
      onReady: onReady,
      onError: onError,
    );
