import 'dart:typed_data';

import 'package:http/http.dart' as http;

Future<Uint8List?> readLocalOrBlobBytes(String path) async {
  final clean = path.trim();
  if (clean.startsWith('blob:') ||
      clean.startsWith('http://') ||
      clean.startsWith('https://')) {
    try {
      return await http.readBytes(Uri.parse(clean));
    } catch (_) {
      return null;
    }
  }
  return null;
}

bool localAudioPathExists(String path) {
  final clean = path.trim();
  return clean.startsWith('blob:') ||
      clean.startsWith('http://') ||
      clean.startsWith('https://');
}
