import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../core/i18n/app_strings.dart';
import 'voice_hardware_service.dart';

class DraftLocation {
  const DraftLocation(this.taluka, this.locality,
      {this.latitude, this.longitude});
  final String taluka;
  final String locality;
  final double? latitude;
  final double? longitude;
  String get label {
    final l = locality.trim();
    final t = taluka.trim();
    return <String>{if (l.isNotEmpty) l, if (t.isNotEmpty) t}.join(', ');
  }

  Map<String, dynamic> get fields => {
        'broad_location_taluka': taluka.trim(),
        'broad_location_locality': locality.trim(),
        if (latitude != null &&
            longitude != null &&
            latitude!.isFinite &&
            longitude!.isFinite) ...{
          'latitude': latitude,
          'longitude': longitude,
        }
      };
}

Future<DraftLocation?> chooseDraftLocation(
        BuildContext context, AppStrings strings, VoiceHardwareService hardware,
        {bool gps = true, String taluka = '', String locality = ''}) =>
    showModalBottomSheet<DraftLocation>(
        context: context,
        isScrollControlled: true,
        useSafeArea: true,
        builder: (_) =>
            _LocationSheet(strings, hardware, gps, taluka, locality));

class _LocationSheet extends StatefulWidget {
  const _LocationSheet(
      this.strings, this.hardware, this.gps, this.taluka, this.locality);
  final AppStrings strings;
  final VoiceHardwareService hardware;
  final bool gps;
  final String taluka;
  final String locality;
  @override
  State<_LocationSheet> createState() => _LocationSheetState();
}

class _LocationSheetState extends State<_LocationSheet> {
  late final taluka = TextEditingController(text: widget.taluka);
  late final locality = TextEditingController(text: widget.locality);
  bool busy = false;
  bool geocodeEmpty = false;
  double? lat, lon;
  LocationCaptureIssue? issue;
  String tr(String en, String hi, String mr) =>
      switch (widget.strings.language) {
        AppLanguage.hi => hi,
        AppLanguage.mr => mr,
        _ => en,
      };

  @override
  void initState() {
    super.initState();
    if (widget.gps) unawaited(detect());
  }

  @override
  void dispose() {
    taluka.dispose();
    locality.dispose();
    super.dispose();
  }

  Future<void> detect() async {
    if (busy) return;
    setState(() {
      busy = true;
      issue = null;
      geocodeEmpty = false;
    });
    try {
      final position = await widget.hardware.getCurrentPosition();
      if (!mounted) return;
      if (!position.latitude.isFinite || !position.longitude.isFinite) {
        issue = LocationCaptureIssue.unavailable;
        return;
      }
      lat = position.latitude;
      lon = position.longitude;
      Map<String, String?>? labels;
      try {
        labels = await const MethodChannel('com.voice2fix.civic/geocode')
            .invokeMapMethod<String, String?>('resolve', {
          'latitude': lat,
          'longitude': lon
        }).timeout(const Duration(seconds: 5));
      } on Exception {
        // Keep the GPS fix. Android's geocoder may be absent or offline.
      }
      if (!mounted) return;
      final resolvedTaluka = (labels?['taluka'] ?? '').trim();
      final resolvedLocality = (labels?['locality'] ?? '').trim();
      if (resolvedTaluka.isNotEmpty) {
        taluka.text = resolvedTaluka;
      }
      if (resolvedLocality.isNotEmpty) {
        locality.text = resolvedLocality;
      } else {
        geocodeEmpty = true;
      }
    } on LocationCaptureException catch (e) {
      issue = e.issue;
    } finally {
      if (mounted) {
        setState(() {
          busy = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final strings = widget.strings;
    final message = switch (issue) {
      LocationCaptureIssue.serviceDisabled => tr(
          'Turn on location, then retry or enter the place below.',
          'लोकेशन चालू करके फिर कोशिश करें या पता लिखें।',
          'स्थान सुरू करून पुन्हा प्रयत्न करा किंवा पत्ता लिहा.'),
      LocationCaptureIssue.denied || LocationCaptureIssue.deniedForever => tr(
          'Allow location access or enter the place below.',
          'लोकेशन की अनुमति दें या पता लिखें।',
          'स्थानाची परवानगी द्या किंवा पत्ता लिहा.'),
      LocationCaptureIssue.unavailable => tr(
          'GPS unavailable. Retry or enter the place below.',
          'GPS उपलब्ध नहीं है। पता लिखें।',
          'GPS उपलब्ध नाही. पत्ता लिहा.'),
      null => (geocodeEmpty && locality.text.trim().isEmpty)
          ? tr(
              'GPS captured. Address lookup unavailable — enter the locality below.',
              'GPS मिल गया। पता उपलब्ध नहीं है — नीचे इलाका लिखें।',
              'GPS मिळाला. पत्ता उपलब्ध नाही — खाली परिसर लिहा.')
          : tr(
              'Check the taluka and locality before saving.',
              'सहेजने से पहले तहसील और इलाका जाँचें।',
              'जतन करण्यापूर्वी तालुका आणि परिसर तपासा.'),
    };
    return SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
            20, 20, 20, 24 + MediaQuery.viewInsetsOf(context).bottom),
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(strings.locationField,
              style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 12),
          if (busy) ...[
            const LinearProgressIndicator(),
            const SizedBox(height: 12),
            Text(strings.useGpsTooltip)
          ] else ...[
            Text(message),
            if (issue == LocationCaptureIssue.serviceDisabled ||
                issue == LocationCaptureIssue.deniedForever)
              TextButton(
                  onPressed: () async {
                    try {
                      if (issue == LocationCaptureIssue.serviceDisabled) {
                        await widget.hardware.openLocationSettings();
                      } else {
                        await widget.hardware.openAppSettings();
                      }
                    } catch (_) {
                      // Platform settings intent may be unavailable on desktop/web.
                    }
                  },
                  child: Text(
                      tr('Open settings', 'सेटिंग्स खोलें', 'सेटिंग्ज उघडा'))),
            if (lat != null)
              ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.my_location),
                  title: Text(
                      '${lat!.toStringAsFixed(5)}, ${lon!.toStringAsFixed(5)}'),
                  trailing: IconButton(
                      icon: const Icon(Icons.clear),
                      tooltip:
                          MaterialLocalizations.of(context).deleteButtonTooltip,
                      onPressed: () => setState(() {
                            lat = null;
                            lon = null;
                          }))),
            const SizedBox(height: 14),
            TextField(
                controller: taluka,
                decoration: InputDecoration(labelText: strings.talukaField)),
            const SizedBox(height: 12),
            TextField(
                controller: locality,
                decoration: InputDecoration(labelText: strings.localityField),
                onChanged: (_) => setState(() {})),
            const SizedBox(height: 12),
            TextButton.icon(
                onPressed: detect,
                icon: const Icon(Icons.gps_fixed),
                label: Text(strings.useGpsTooltip)),
            FilledButton(
                onPressed: locality.text.trim().isEmpty
                    ? null
                    : () => Navigator.pop(
                        context,
                        DraftLocation(taluka.text.trim(), locality.text.trim(),
                            latitude: lat, longitude: lon)),
                child: Text(strings.saveChanges)),
          ],
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(strings.cancelLabel)),
        ]));
  }
}
