import 'local_3d_asset_server_stub.dart'
    if (dart.library.io) 'local_3d_asset_server_io.dart' as impl;

/// Resolves a loopback HTTP URL serving bundled 3D robot assets for native
/// WebViews (avoiding `file://` ES-module CORS restrictions), or returns
/// `null` on Web where Flutter serves `assets/assets/3d/...` natively.
Future<String?> ensureLocal3dViewerUrl({
  required bool isDark,
  required String voiceState,
  bool transparent = true,
}) {
  return impl.ensureLocal3dViewerUrl(
    isDark: isDark,
    voiceState: voiceState,
    transparent: transparent,
  );
}
