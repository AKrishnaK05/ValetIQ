import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:valetiq_valet_app/design_system/valet_theme.dart';
import 'package:valetiq_valet_app/design_system/crew_components.dart';

void main() {
  testWidgets('Daylight and Nighttime themes & Crew components render cleanly', (tester) async {
    String selectedFuel = '75%';

    await tester.pumpWidget(
      MaterialApp(
        theme: ValetTheme.daylightTheme(),
        darkTheme: ValetTheme.nighttimeTheme(),
        home: Scaffold(
          body: Column(
            children: [
              const TaskSummaryCard(
                priorityLabel: 'COLLECTION · COL-774120',
                registrationNumber: 'DL03ZZ9010',
                vehicleModel: 'Tata Safari',
                guidance: 'Facility A · Bay A-03',
              ),
              const GpsPermissionBadge(state: GpsTrackingDisplayState.permissionNeeded),
              InspectionPresetChips(
                options: const ['Empty/Low', '25%', '50%', '75%', '100%'],
                selected: selectedFuel,
                onSelected: (v) => selectedFuel = v,
              ),
              PrimaryTaskButton(label: 'Accept Task', onPressed: () {}),
            ],
          ),
        ),
      ),
    );

    expect(find.text('DL03ZZ9010'), findsOneWidget);
    expect(find.text('GPS: Permission needed'), findsOneWidget);
    expect(find.text('Accept Task'), findsOneWidget);

    final btnBox = tester.getSize(find.byType(PrimaryTaskButton));
    expect(btnBox.height, greaterThanOrEqualTo(56.0));
  });
}
