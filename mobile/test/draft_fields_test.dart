import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/draft_card_widget.dart';

Widget _wrapDraft(GrievanceDraft draft, AppLanguage lang) {
  return ProviderScope(
    child: MaterialApp(
      theme: AppTheme.light(lang),
      home: Scaffold(
        body: SingleChildScrollView(
          child: SizedBox(
            width: 320,
            child: DraftCardWidget(
              draft: draft,
              strings: AppStrings.of(lang),
              showActions: false,
            ),
          ),
        ),
      ),
    ),
  );
}

void main() {
  testWidgets('renders Issue Duration, People Affected, and Priority: Medium cleanly',
      (tester) async {
    final draft = GrievanceDraft.fromJson({
      'draft_id': 'DRF-20261225-0010',
      'session_id': 'SES-1',
      'version': 1,
      'status': 'DRAFT_READY',
      'language': 'en',
      'category': 'Water Supply',
      'subcategory': 'Pipeline leakage',
      'department': 'Water Supply Department',
      'description': 'Pipeline leakage in Ardhapur.',
      'location': 'Ardhapur',
      'urgency': 'MEDIUM',
      'priority': 'MEDIUM',
      'issue_duration': {
        'original_text': 'last one week',
        'value': 7,
        'unit': 'days',
        'normalized_days': 7,
        'is_approximate': false,
        'display': '7 days',
        'source': 'citizen_reported',
      },
      'affected_people': {
        'count': 30,
        'is_approximate': false,
        'display': '30 people',
        'source': 'citizen_reported',
      },
    });

    await tester.pumpWidget(_wrapDraft(draft, AppLanguage.en));
    await tester.pump();

    expect(find.text('Issue Duration'), findsOneWidget);
    expect(find.text('People Affected'), findsOneWidget);
    expect(find.text('7 days'), findsOneWidget);
    expect(find.text('30 people'), findsOneWidget);
    expect(find.text('Priority: Medium'), findsOneWidget);
  });

  testWidgets('distinguishes households from People Affected and shows Marathi labels',
      (tester) async {
    final draft = GrievanceDraft.fromJson({
      'draft_id': 'DRF-20261225-0011',
      'session_id': 'SES-2',
      'version': 1,
      'status': 'DRAFT_READY',
      'language': 'mr',
      'category': 'Education',
      'subcategory': 'Government school infrastructure issue',
      'department': 'Education Department',
      'description': 'तीन दिवसांपासून पाणी येत नाही आणि 20 families affected आहेत.',
      'location': 'Mukhed',
      'urgency': 'MEDIUM',
      'duration_text': '3 days',
      'affected_households': 20,
      'affected_households_unit': 'families',
    });

    await tester.pumpWidget(_wrapDraft(draft, AppLanguage.mr));
    await tester.pump();

    expect(find.text('समस्येचा कालावधी'), findsOneWidget);
    expect(find.text('प्रभावित व्यक्तींची संख्या'), findsOneWidget);
    expect(find.text('नमूद केलेले नाही'), findsOneWidget);
    expect(find.text('20 families reported'), findsOneWidget);
    expect(find.text('प्राधान्य: मूल्यांकन प्रलंबित'), findsOneWidget);
  });
}
