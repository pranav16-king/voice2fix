import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/voice_hardware_service.dart';

void main() {
  group('VoiceHardwareService.selectBestFemaleVoice', () {
    const androidVoices = <Map<String, String>>[
      {'name': 'mr-in-x-mrd-local', 'locale': 'mr-IN', 'network_required': 'false'},
      {'name': 'mr-in-x-mrf-network', 'locale': 'mr-IN', 'network_required': 'true'},
      {'name': 'mr-in-x-mrf-local', 'locale': 'mr-IN', 'network_required': 'false'},
      {'name': 'hi-in-x-hid-local', 'locale': 'hi-IN', 'network_required': 'false'},
      {'name': 'hi-in-x-hia-local', 'locale': 'hi-IN', 'network_required': 'false'},
      {'name': 'hi-in-x-hib-network', 'locale': 'hi-IN', 'network_required': 'true'},
      {'name': 'en-in-x-enb-local', 'locale': 'en-IN', 'network_required': 'false'},
      {'name': 'en-in-x-end-local', 'locale': 'en-IN', 'network_required': 'false'},
      {'name': 'en-in-x-ena-local', 'locale': 'en-IN', 'network_required': 'false'},
      {'name': 'en-us-x-sfg-local', 'locale': 'en-US', 'network_required': 'false'},
    ];

    test('selects local female Marathi voice over male and network voices', () {
      final chosen = VoiceHardwareService.selectBestFemaleVoice(
        androidVoices,
        languageCode: 'mr',
      );
      expect(chosen, isNotNull);
      expect(chosen!['name'], 'mr-in-x-mrf-local');
      expect(chosen['locale'], 'mr-IN');
    });

    test('selects local female Hindi voice over male Hindi voices', () {
      final chosen = VoiceHardwareService.selectBestFemaleVoice(
        androidVoices,
        languageCode: 'hi',
      );
      expect(chosen, isNotNull);
      expect(chosen!['name'], 'hi-in-x-hia-local');
      expect(chosen['locale'], 'hi-IN');
    });

    test('selects local female Indian English voice over male and en-US voices', () {
      final chosen = VoiceHardwareService.selectBestFemaleVoice(
        androidVoices,
        languageCode: 'en',
      );
      expect(chosen, isNotNull);
      expect(chosen!['name'], 'en-in-x-ena-local');
      expect(chosen['locale'], 'en-IN');
    });

    test('selects explicit female metadata voices on web/desktop', () {
      const desktopVoices = <Map<String, String>>[
        {'name': 'Microsoft Prabhat Online (Natural)', 'locale': 'en-IN'},
        {'name': 'Microsoft Neerja Online (Natural)', 'locale': 'en-IN'},
        {'name': 'Microsoft Madhur Online (Natural)', 'locale': 'hi-IN'},
        {'name': 'Microsoft Swara Online (Natural)', 'locale': 'hi-IN'},
        {'name': 'Microsoft Manohar Online (Natural)', 'locale': 'mr-IN'},
        {'name': 'Microsoft Aarohi Online (Natural)', 'locale': 'mr-IN'},
      ];

      expect(
        VoiceHardwareService.selectBestFemaleVoice(desktopVoices, languageCode: 'en')?['name'],
        contains('Neerja'),
      );
      expect(
        VoiceHardwareService.selectBestFemaleVoice(desktopVoices, languageCode: 'hi')?['name'],
        contains('Swara'),
      );
      expect(
        VoiceHardwareService.selectBestFemaleVoice(desktopVoices, languageCode: 'mr')?['name'],
        contains('Aarohi'),
      );
    });

    test('falls back cleanly from missing Marathi pack to Hindi female', () {
      final hiOnly = androidVoices
          .where((v) => v['locale'] != 'mr-IN')
          .toList(growable: false);
      final chosen = VoiceHardwareService.selectBestFemaleVoice(
        hiOnly,
        languageCode: 'mr',
      );
      expect(chosen, isNotNull);
      expect(chosen!['name'], 'hi-in-x-hia-local');
    });

    test('returns null when device reports no voices', () {
      expect(
        VoiceHardwareService.selectBestFemaleVoice(const [], languageCode: 'mr'),
        isNull,
      );
    });
  });
}
