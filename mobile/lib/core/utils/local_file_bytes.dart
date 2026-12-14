import 'dart:typed_data';

import 'local_file_bytes_stub.dart'
    if (dart.library.io) 'local_file_bytes_io.dart'
    if (dart.library.js_interop) 'local_file_bytes_web.dart' as impl;

/// Reads bytes from a native filesystem path (mobile/desktop) or `blob:`/`http:` URI (web).
Future<Uint8List?> readLocalOrBlobBytes(String path) =>
    impl.readLocalOrBlobBytes(path);

/// Returns true if a local file exists on disk (IO) or looks like a valid web media URL.
bool localAudioPathExists(String path) => impl.localAudioPathExists(path);
