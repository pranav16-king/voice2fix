import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:image_picker/image_picker.dart';

/// What the officer captured on site, ready to upload.
class CapturedEvidence {
  const CapturedEvidence({
    this.before,
    required this.after,
    required this.description,
    required this.capturedAt,
    this.latitude,
    this.longitude,
    this.accuracy,
    this.altitude,
    this.captureSource = 'LIVE_CAMERA',
    this.beforeCapturedAt,
    this.timezone,
  });

  final Uint8List? before;
  final Uint8List after;
  final String description;
  final DateTime capturedAt;
  final double? latitude;
  final double? longitude;
  final double? accuracy;
  final double? altitude;
  final String captureSource;
  final DateTime? beforeCapturedAt;
  final String? timezone;

  /// Form fields of `POST /api/grievances/{id}/evidence`.
  Map<String, dynamic> fields(String taskId) => <String, dynamic>{
        'task_id': taskId,
        'description': description,
        'completion_date': capturedAt.toIso8601String().substring(0, 10),
        'device_captured_at': capturedAt.toUtc().toIso8601String(),
        'after_capture_source': captureSource,
        'after_captured_at': capturedAt.toUtc().toIso8601String(),
        if (latitude != null) 'latitude': latitude,
        if (longitude != null) 'longitude': longitude,
        if (accuracy != null) 'accuracy_m': accuracy,
        if (latitude != null) 'after_latitude': latitude,
        if (longitude != null) 'after_longitude': longitude,
        if (accuracy != null) 'after_accuracy_m': accuracy,
        if (altitude != null) 'after_altitude_m': altitude,
        if (before != null) 'before_capture_source': captureSource,
        if (before != null && beforeCapturedAt != null)
          'before_captured_at': beforeCapturedAt!.toUtc().toIso8601String(),
        if (timezone != null && timezone!.isNotEmpty) 'timezone': timezone,
      };
}

Future<Uint8List?> takePhoto() async {
  final file = await ImagePicker().pickImage(
    source: ImageSource.camera,
    maxWidth: 1600,
    imageQuality: 85,
  );
  return file?.readAsBytes();
}

/// Null when the officer declines or the phone has no fix; the upload still works.
Future<({double latitude, double longitude, double accuracy, double? altitude})?>
    currentPlaceDetails() async {
  try {
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      return null;
    }
    final position = await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.high,
        timeLimit: Duration(seconds: 15),
      ),
    );
    return (
      latitude: position.latitude,
      longitude: position.longitude,
      accuracy: position.accuracy,
      altitude: position.altitude.isFinite ? position.altitude : null,
    );
  } catch (_) {
    return null;
  }
}

/// Null when the officer declines or the phone has no fix; the upload still works.
Future<({double latitude, double longitude, double accuracy})?> currentPlace() async {
  final place = await currentPlaceDetails();
  if (place == null) return null;
  return (
    latitude: place.latitude,
    longitude: place.longitude,
    accuracy: place.accuracy,
  );
}

class EvidenceCaptureScreen extends StatefulWidget {
  const EvidenceCaptureScreen({
    super.key,
    required this.taskTitle,
    required this.onSubmit,
    this.pickPhoto = takePhoto,
    this.locate,
    this.hasCitizenBeforePhoto = false,
    this.citizenBeforePhotoCount = 0,
  });

  final String taskTitle;

  /// Returns an error message, or null when the evidence was accepted.
  final Future<String?> Function(CapturedEvidence evidence) onSubmit;
  final Future<Uint8List?> Function() pickPhoto;
  final Future<({double latitude, double longitude, double accuracy})?> Function()? locate;
  final bool hasCitizenBeforePhoto;
  final int citizenBeforePhotoCount;

  @override
  State<EvidenceCaptureScreen> createState() => _EvidenceCaptureScreenState();
}

class _EvidenceCaptureScreenState extends State<EvidenceCaptureScreen> {
  final TextEditingController _description = TextEditingController();
  Uint8List? _before;
  Uint8List? _after;
  DateTime? _beforeCapturedAt;
  DateTime? _capturedAt;
  ({double latitude, double longitude, double accuracy, double? altitude})? _place;
  String _placeNote = 'Location not added.';
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _description.dispose();
    super.dispose();
  }

  Future<void> _photo({required bool before}) async {
    final bytes = await widget.pickPhoto();
    if (bytes == null || !mounted) return;
    setState(() {
      if (before) {
        _before = bytes;
        _beforeCapturedAt = DateTime.now();
      } else {
        _after = bytes;
        _capturedAt = DateTime.now();
      }
    });
  }

  Future<void> _addPlace() async {
    setState(() => _placeNote = 'Finding your location…');
    final ({double latitude, double longitude, double accuracy, double? altitude})? place;
    if (widget.locate != null) {
      final basic = await widget.locate!();
      place = basic == null
          ? null
          : (
              latitude: basic.latitude,
              longitude: basic.longitude,
              accuracy: basic.accuracy,
              altitude: null,
            );
    } else {
      place = await currentPlaceDetails();
    }
    if (!mounted) return;
    setState(() {
      _place = place;
      _placeNote = place == null
          ? 'Location was not shared. You can still submit.'
          : 'Location added (accurate to about ${place.accuracy.round()} m).';
    });
  }

  Future<void> _send() async {
    final description = _description.text.trim();
    final needsBefore = !widget.hasCitizenBeforePhoto;
    if ((needsBefore && _before == null) || _after == null || description.length < 5) {
      setState(() => _error = needsBefore
          ? 'Take both photos and say what was repaired.'
          : 'Take the after photo and say what was repaired.');
      return;
    }
    setState(() {
      _sending = true;
      _error = null;
    });
    final capturedAt = _capturedAt!;
    final error = await widget.onSubmit(CapturedEvidence(
      before: _before,
      after: _after!,
      description: description,
      capturedAt: capturedAt,
      latitude: _place?.latitude,
      longitude: _place?.longitude,
      accuracy: _place?.accuracy,
      altitude: _place?.altitude,
      captureSource: 'LIVE_CAMERA',
      beforeCapturedAt: _before != null ? _beforeCapturedAt : null,
      timezone: capturedAt.timeZoneName,
    ));
    if (!mounted) return;
    if (error == null) {
      Navigator.of(context).pop(true);
      return;
    }
    setState(() {
      _sending = false;
      _error = error;
    });
  }

  Widget _photoButton(String label, Uint8List? bytes, {required bool before}) {
    return OutlinedButton.icon(
      onPressed: _sending ? null : () => _photo(before: before),
      icon: Icon(bytes == null ? Icons.photo_camera : Icons.check_circle),
      label: Text(bytes == null ? 'Take $label photo' : 'Retake $label photo'),
    );
  }

  @override
  Widget build(BuildContext context) {
    final beforeLabel = widget.citizenBeforePhotoCount > 0
        ? "Citizen's before photo (${widget.citizenBeforePhotoCount})"
        : "Citizen's before photo";
    return Scaffold(
      appBar: AppBar(title: const Text('Add field evidence')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: <Widget>[
          Text(widget.taskTitle, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 16),
          if (widget.hasCitizenBeforePhoto) ...<Widget>[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Icon(Icons.info_outline, size: 20),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        '$beforeLabel is linked automatically as the baseline. Take an officer before photo only if needed.',
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 8),
          ],
          _photoButton('before', _before, before: true),
          const SizedBox(height: 8),
          _photoButton('after', _after, before: false),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: _sending ? null : _addPlace,
            icon: const Icon(Icons.my_location),
            label: const Text('Add my current location'),
          ),
          Text(_placeNote),
          const SizedBox(height: 12),
          TextField(
            controller: _description,
            maxLength: 1000,
            maxLines: 3,
            decoration: const InputDecoration(labelText: 'What was repaired'),
          ),
          if (_error != null)
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          const SizedBox(height: 8),
          FilledButton(
            onPressed: _sending ? null : _send,
            child: Text(_sending ? 'Uploading and checking…' : 'Submit evidence'),
          ),
          const SizedBox(height: 8),
          const Text('A reviewer checks the photos. This does not close the complaint.'),
        ],
      ),
    );
  }
}
