import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/officer/evidence_capture_screen.dart';
import 'package:swag_citizen_mobile/features/officer/officer_tasks_screen.dart';

void main() {
  testWidgets('evidence needs both photos, then carries task, time and place', (tester) async {
    CapturedEvidence? sent;
    await tester.pumpWidget(MaterialApp(
      home: EvidenceCaptureScreen(
        taskTitle: 'Repair the pipe',
        pickPhoto: () async => Uint8List.fromList(<int>[1, 2, 3]),
        locate: () async => (latitude: 19.1, longitude: 75.2, accuracy: 8.0),
        onSubmit: (evidence) async {
          sent = evidence;
          return 'The server said no.';
        },
      ),
    ));

    Future<void> tap(String text) async {
      await tester.ensureVisible(find.text(text));
      await tester.tap(find.text(text));
      await tester.pumpAndSettle();
    }

    await tap('Submit evidence');
    expect(sent, isNull);
    expect(find.text('Take both photos and say what was repaired.'), findsOneWidget);

    await tap('Take before photo');
    await tap('Take after photo');
    await tap('Add my current location');
    await tester.enterText(find.byType(TextField), 'Replaced the broken pipe');
    await tap('Submit evidence');

    final fields = sent!.fields('TSK-1');
    expect(fields['task_id'], 'TSK-1');
    expect(fields['latitude'], 19.1);
    expect(fields['device_captured_at'], isNotEmpty);
    // a refused upload keeps the screen and the photos
    expect(find.text('The server said no.'), findsOneWidget);
  });

  testWidgets('a task card offers only what the status allows', (tester) async {
    final statuses = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: OfficerTaskCard(
          task: const <String, dynamic>{
            'title': 'Repair the road',
            'ticket_id': 'T-1',
            'department': 'Roads',
            'status': 'READY',
            'escalation_level': 1,
          },
          onStatus: statuses.add,
          onEvidence: () {},
          onTransfer: () {},
          onAcceptTransfer: () {},
          onRejectTransfer: () {},
        ),
      ),
    ));

    expect(find.text('Escalated (level 1)'), findsOneWidget);
    expect(find.text('Work finished'), findsNothing);
    await tester.tap(find.text('Start work'));
    expect(statuses, <String>['IN_PROGRESS']);
  });
}
