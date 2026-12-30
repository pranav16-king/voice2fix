import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';

const Map<String, ({String assetKey, String mimeType})> _assetRoutes = {
  '/3d/robot_viewer.html': (
    assetKey: 'assets/3d/robot_viewer.html',
    mimeType: 'text/html; charset=utf-8',
  ),
  '/3d/three.module.min.js': (
    assetKey: 'assets/3d/three.module.min.js',
    mimeType: 'application/javascript; charset=utf-8',
  ),
  '/3d/GLTFLoader.js': (
    assetKey: 'assets/3d/GLTFLoader.js',
    mimeType: 'application/javascript; charset=utf-8',
  ),
  '/3d/BufferGeometryUtils.js': (
    assetKey: 'assets/3d/BufferGeometryUtils.js',
    mimeType: 'application/javascript; charset=utf-8',
  ),
  '/utils/BufferGeometryUtils.js': (
    assetKey: 'assets/utils/BufferGeometryUtils.js',
    mimeType: 'application/javascript; charset=utf-8',
  ),
  '/3d/genkub-greeting-robot.glb': (
    assetKey: 'assets/3d/genkub-greeting-robot.glb',
    mimeType: 'model/gltf-binary',
  ),
};

HttpServer? _server;
Future<int>? _portFuture;

Future<int> _startServerOnce() async {
  final existing = _server;
  if (existing != null) return existing.port;

  final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
  _server = server;
  unawaited(_serveRequests(server));
  return server.port;
}

Future<void> _serveRequests(HttpServer server) async {
  await for (final request in server) {
    final res = request.response;
    try {
      if (request.uri.path == '/favicon.ico') {
        res.statusCode = HttpStatus.noContent;
        await res.close();
        continue;
      }
      final entry = _assetRoutes[request.uri.path];
      if (entry == null) {
        res.statusCode = HttpStatus.notFound;
        res.write('Not found');
        await res.close();
        continue;
      }
      final byteData = await rootBundle.load(entry.assetKey);
      final bytes = byteData.buffer.asUint8List(
        byteData.offsetInBytes,
        byteData.lengthInBytes,
      );
      res.statusCode = HttpStatus.ok;
      res.headers.set(HttpHeaders.contentTypeHeader, entry.mimeType);
      res.headers.set(HttpHeaders.cacheControlHeader, 'public, max-age=3600');
      res.headers.set('Access-Control-Allow-Origin', '*');
      res.add(bytes);
      await res.close();
    } catch (_) {
      res.statusCode = HttpStatus.internalServerError;
      await res.close();
    }
  }
}

Future<String?> ensureLocal3dViewerUrl({
  required bool isDark,
  required String voiceState,
  bool transparent = true,
}) async {
  try {
    final port = await (_portFuture ??= _startServerOnce());
    final safeTheme = isDark ? 'dark' : 'light';
    final normalizedState = voiceState.trim().toLowerCase();
    final safeState = switch (normalizedState) {
      'listening' || 'thinking' || 'speaking' => normalizedState,
      _ => 'idle',
    };
    final tFlag = transparent ? '1' : '0';
    return 'http://127.0.0.1:$port/3d/robot_viewer.html'
        '?theme=$safeTheme&state=$safeState&transparent=$tFlag';
  } catch (_) {
    _portFuture = null;
    return null;
  }
}
