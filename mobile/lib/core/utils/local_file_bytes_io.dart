import 'dart:io';
import 'dart:typed_data';

Future<Uint8List?> readLocalOrBlobBytes(String path) async {
  final file = File(path);
  if (await file.exists()) {
    return file.readAsBytes();
  }
  return null;
}

bool localAudioPathExists(String path) => File(path).existsSync();
