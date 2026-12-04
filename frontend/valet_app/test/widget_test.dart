import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:valetiq_valet_app/core/location/location_service.dart';
import 'package:valetiq_valet_app/core/media/media_capture_service.dart';
import 'package:valetiq_valet_app/core/storage/credential_store.dart';
import 'package:valetiq_valet_app/main.dart';

void main() {
  testWidgets('ValetIQ Crew renders unprefilled sign-in screen and toggles theme', (WidgetTester tester) async {
    await tester.pumpWidget(
      ValetIQApp(
        credentialStore: MemoryCrewCredentialStore(),
        locationService: StubCrewLocationService(),
        mediaService: StubCrewMediaService(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('ValetIQ Crew'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);
    // Ensure no hardcoded demo credentials are prefilled
    expect(find.text('valet1@restauranta.com'), findsNothing);
    expect(find.text('Valet@123'), findsNothing);

    await tester.tap(find.byIcon(Icons.wb_sunny_outlined));
    await tester.pumpAndSettle();
    expect(find.byIcon(Icons.nightlight_round), findsOneWidget);
  });
}
