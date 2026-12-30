import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/complaint/missing_information_card.dart';

void main() {
  testWidgets('sends only what the citizen filled in', (tester) async {
    Map<String, String>? sent;
    await tester.pumpWidget(ProviderScope(
      child: MaterialApp(
        home: Scaffold(
          body: MissingInformationCard(
            fields: const [
              {'name': 'meter_serial', 'type': 'text', 'question': 'Meter serial?'},
              {'name': 'pole_count', 'type': 'number', 'question': 'How many poles?'},
            ],
            onSubmit: (answers) async {
              sent = answers;
              return null;
            },
          ),
        ),
      ),
    ));
    await tester.enterText(find.byKey(const ValueKey<String>('meter_serial')), ' MS-7 ');
    await tester.tap(find.byType(FilledButton));
    await tester.pumpAndSettle();
    expect(sent, {'meter_serial': 'MS-7'});
  });
}
