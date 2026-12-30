import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/widgets/whatsapp_fab.dart';

void main() {
  test('link opens the agent with a greeting the agent recognises', () {
    final uri = whatsAppUri(kWhatsAppNumber, AppLanguage.en);
    expect(uri.toString(), 'https://wa.me/919623604404?text=Hello');
    expect(whatsAppUri('1', AppLanguage.mr).queryParameters['text'], 'नमस्कार');
  });

  testWidgets('button sits bottom-right and hides for the keyboard',
      (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    Widget app() => const MaterialApp(
          home: WhatsAppOverlay(
            language: AppLanguage.en,
            bottom: 104,
            child: Scaffold(),
          ),
        );
    await tester.pumpWidget(app());
    await tester.pumpAndSettle();
    final rect = tester.getRect(find.byKey(const ValueKey('whatsapp_fab')));
    expect(rect.right, 304);
    expect(rect.bottom, 536);

    tester.view.viewInsets = const FakeViewPadding(bottom: 250);
    await tester.pumpWidget(app());
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('whatsapp_fab')), findsNothing);
  });
}
