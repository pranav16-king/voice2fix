import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/features/dashboard/speak_home_section.dart';
import 'package:swag_citizen_mobile/features/officer/officer_tasks_screen.dart';

void main() {
  test('next task is the first one the officer can act on', () {
    final tasks = <Map<String, dynamic>>[
      {'task_id': 'a', 'status': 'BLOCKED'},
      {'task_id': 'b', 'status': 'READY'},
      {'task_id': 'c', 'status': 'IN_PROGRESS'},
    ];
    expect(pickNextTask(tasks)?['task_id'], 'b');
    expect(pickNextTask(<Map<String, dynamic>>[tasks.first]), isNull);
  });

  test('overdue and due today do not overlap', () {
    final now = DateTime(2026, 5, 10, 12);
    final past = {'deadline': '2026-05-10T09:00:00'};
    final later = {'deadline': '2026-05-10T18:00:00'};
    expect([isOverdue(past, now), isDueToday(past, now)], [true, false]);
    expect([isOverdue(later, now), isDueToday(later, now)], [false, true]);
  });

  testWidgets('a channel that cannot work explains why, on a narrow phone',
      (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    var voiceTaps = 0;
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.light(AppLanguage.en),
      home: Scaffold(
        body: ChannelGrid(
          strings: AppStrings.of(AppLanguage.en),
          onVoice: () => voiceTaps++,
          onPhoto: () {},
          onText: () {},
          whatsAppNumber: '',
        ),
      ),
    ));
    await tester.tap(find.text('Voice'));
    expect(voiceTaps, 1);
    for (final channel in ['SMS', 'WhatsApp', 'Phone Call', 'Website']) {
      await tester.tap(find.text(channel));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget, reason: channel);
      await tester.tap(find.byType(TextButton));
      await tester.pumpAndSettle();
    }
    expect(tester.takeException(), isNull);
  });
}
