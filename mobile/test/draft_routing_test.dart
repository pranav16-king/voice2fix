import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/i18n/locale_provider.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/draft_card_widget.dart';

void main() {
  const data = <String, dynamic>{
    'draft_id': 'DRF-20261216-0001',
    'category_id': 'C004',
    'category': 'Water Supply',
    'subcategory': 'Irregular water supply',
    'department': 'Water Supply Department',
    'description': 'पाणी येत नाही',
    'broad_location_taluka': 'Nanded',
    'broad_location_locality': 'सिडको',
    'language': 'en',
    'urgency': 'MEDIUM',
  };
  test('Legacy chat resolves only matching analysis and respects explicit null',
      () {
    final legacy = {
      ...data,
      'category_id': 'C006',
      'category': 'Sanitation and Waste',
      'subcategory': 'Missed waste collection'
    }..remove('department');
    const analysis = {
      'category_id': 'C006',
      'department': 'Sanitation Department'
    };
    expect(GrievanceDraft.fromJson(legacy, analysis: analysis).department,
        'Sanitation Department');
    expect(
        GrievanceDraft.fromJson({...legacy, 'category_id': 'C007'},
                analysis: analysis)
            .department,
        isEmpty);
    expect(
        GrievanceDraft.fromJson({...legacy, 'department': null},
                analysis: analysis)
            .department,
        isEmpty);
  });
  test('Changing the leaf clears stale routing', () {
    final legacy = {...data}..remove('department');
    final catalog = [CategoryOption.fromJson(data)];
    expect(GrievanceDraft.fromJson(legacy, catalog: catalog).department,
        'Water Supply Department');
    expect(
        GrievanceDraft.fromJson({...legacy, 'category_id': 'C003'},
                catalog: catalog)
            .department,
        isEmpty);
    expect(
        GrievanceDraft.fromJson({...legacy, 'department': null},
                catalog: catalog)
            .department,
        isEmpty);
    final draft = GrievanceDraft.fromJson(data);
    expect(draft.copyWith(version: 2).department, data['department']);
    expect(
        GrievanceDraft.fromJson(
                {...data, 'category_id': 'C008', 'department': null},
                previous: draft)
            .department,
        isEmpty);
    expect(draft.copyWith(categoryId: 'C008').department, isEmpty);
  });
  testWidgets('Draft lists all three routing fields and wraps photo actions',
      (tester) async {
    GoogleFonts.config.allowRuntimeFetching = false;
    SharedPreferences.setMockInitialValues({LocaleNotifier.prefKey: 'en'});
    final prefs = await SharedPreferences.getInstance();
    final strings = AppStrings.of(AppLanguage.en);
    await tester.pumpWidget(ProviderScope(
        overrides: [sharedPreferencesProvider.overrideWithValue(prefs)],
        child: MaterialApp(
            theme: AppTheme.light(AppLanguage.en),
            home: Scaffold(
                body: SingleChildScrollView(
                    child: SizedBox(
                        width: 304,
                        child: DraftCardWidget(
                            draft: GrievanceDraft.fromJson(data),
                            strings: strings,
                            onAddPhoto: () {},
                            onContinueWithoutPhoto: () {},
                            onModify: () {},
                            onCancel: () {},
                            onConfirm: () {})))))));
    await tester.pump();
    for (final field in [
      'Department',
      'Water Supply Department',
      'Main category',
      'Water Supply',
      'Subcategory',
      'Irregular water supply',
      strings.addPhotoLabel,
      strings.continueWithoutPhotoLabel
    ]) {
      expect(find.text(field), findsOneWidget);
    }
    expect(tester.takeException(), isNull);
  });
}
