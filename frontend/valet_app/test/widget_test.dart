import 'package:flutter_test/flutter_test.dart';
import 'package:valetiq_valet_app/main.dart';

void main() {
  testWidgets('ValetIQ app renders sign-in screen', (WidgetTester tester) async {
    await tester.pumpWidget(const ValetIQApp());
    expect(find.text('ValetIQ Staff App'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);
  });
}
