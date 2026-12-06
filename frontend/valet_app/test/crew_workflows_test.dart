import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:valetiq_valet_app/core/location/location_service.dart';
import 'package:valetiq_valet_app/core/media/media_capture_service.dart';
import 'package:valetiq_valet_app/core/storage/credential_store.dart';
import 'package:valetiq_valet_app/design_system/valet_theme.dart';
import 'package:valetiq_valet_app/features/dashboard/crew_dashboard_screen.dart';
import 'package:valetiq_valet_app/features/tasks/crew_task_detail_screen.dart';
import 'package:valetiq_valet_app/main.dart';
import 'package:valetiq_valet_app/models/crew_models.dart';
import 'package:valetiq_valet_app/services/api_client.dart';

void main() {
  test('parking and handover guidance follows the confirmed session state', () {
    final parked = mapCrewTaskPhase(
      sessionStatus: 'PARKED',
      assignmentType: 'COLLECTION',
      assignmentStatus: 'ASSIGNED',
    );
    expect(crewTaskGuidance(parked, null), 'Vehicle parked. Collection complete.');
    expect(
      crewTaskGuidance(CrewTaskPhase.completed, null),
      'Vehicle returned to the guest. Handover complete.',
    );
  });

  test('mapCrewTaskPhase maps server states deterministically without modulo progression', () {
    expect(
      mapCrewTaskPhase(sessionStatus: 'COLLECTION_ASSIGNED', assignmentType: 'COLLECTION', assignmentStatus: 'ASSIGNED'),
      CrewTaskPhase.collectionRespond,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'COLLECTION_ASSIGNED', assignmentType: 'COLLECTION', assignmentStatus: 'ACCEPTED'),
      CrewTaskPhase.collectionInspection,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'PARKING_ASSIGNED', assignmentType: 'COLLECTION', assignmentStatus: 'ACCEPTED'),
      CrewTaskPhase.parkingConfirm,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'RETRIEVAL_ASSIGNED', assignmentType: 'RETRIEVAL', assignmentStatus: 'ACCEPTED'),
      CrewTaskPhase.retrievalStart,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'RETRIEVING', assignmentType: 'RETRIEVAL', assignmentStatus: 'ACCEPTED'),
      CrewTaskPhase.retrievalMarkReady,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'READY_FOR_PICKUP', assignmentType: 'RETRIEVAL', assignmentStatus: 'ACCEPTED'),
      CrewTaskPhase.readyForPickup,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'COMPLETED', assignmentType: 'RETRIEVAL', assignmentStatus: 'COMPLETED'),
      CrewTaskPhase.completed,
    );
    expect(
      mapCrewTaskPhase(sessionStatus: 'CANCELLED', assignmentType: 'COLLECTION', assignmentStatus: 'CANCELLED'),
      CrewTaskPhase.cancelled,
    );
  });

  testWidgets('Session restoration clears expired 401 credential and shows notice', (tester) async {
    final store = MemoryCrewCredentialStore();
    await store.write(
      StoredCrewSession(
        accessToken: 'expired-jwt',
        refreshToken: 'expired-ref',
        userId: 'u-1',
        businessId: 'b-1',
        baseUrl: 'http://localhost:8000/api/v1',
      ),
    );
    final mock = MockClient((req) async => http.Response(jsonEncode({'detail': 'Expired'}), 401));
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);

    await tester.pumpWidget(
      ValetIQApp(
        apiClient: api,
        credentialStore: store,
        locationService: StubCrewLocationService(),
        mediaService: StubCrewMediaService(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('ValetIQ Crew'), findsOneWidget);
    expect(find.textContaining('expired or revoked'), findsOneWidget);
    expect(await store.read(), isNull);
  });

  testWidgets('CrewDashboardScreen renders Next Task, availability, and GPS state', (tester) async {
    final mock = MockClient((req) async {
      if (req.url.path.endsWith('/ws-ticket')) {
        return http.Response(jsonEncode({'detail': 'Offline in test'}), 503);
      }
      if (req.url.path.endsWith('/assignments')) {
        return http.Response(
          jsonEncode([
            {
              'assignment_id': 'a-1',
              'session_id': 's-1',
              'ticket_code': 'VIQ-4821',
              'assignment_type': 'COLLECTION',
              'assignment_status': 'ASSIGNED',
              'registration_number': 'DL01AB1234',
              'vehicle_model': 'Porsche Taycan',
            }
          ]),
          200,
        );
      }
      return http.Response(
        jsonEncode({
          'availability_status': 'AVAILABLE',
          'completed_assignments': 4,
          'active_assignment_count': 1,
          'gps_tracking_active': false,
        }),
        200,
      );
    });
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'jwt';

    await tester.pumpWidget(
      MaterialApp(
        theme: ValetTheme.nighttimeTheme(),
        home: CrewDashboardScreen(
          api: api,
          locationService: StubCrewLocationService(status: CrewGpsPermissionState.granted),
          mediaService: StubCrewMediaService(),
          onLogout: () {},
          isDark: true,
          onToggleTheme: () {},
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('DL01AB1234'), findsOneWidget);
    expect(find.text('Accept Collection Task'), findsOneWidget);
    expect(find.text('GPS: Ready (paused)'), findsOneWidget);
    expect(find.text('Synced'), findsOneWidget);
    expect(find.text('Available'), findsOneWidget);
    expect(find.text('On break'), findsOneWidget);
    expect(find.text('Off duty'), findsOneWidget);
  });

  testWidgets('CrewTaskDetailScreen handles failed OTP and confirms completion on valid OTP', (tester) async {
    var status = 'READY_FOR_PICKUP';
    final mock = MockClient((req) async {
      if (req.url.path.endsWith('/verify-handover')) {
        final body = jsonDecode(req.body) as Map<String, dynamic>;
        if (body['otp'] != '482915') {
          return http.Response(jsonEncode({'detail': {'message': 'Invalid handover code'}}), 400);
        }
        status = 'COMPLETED';
        return http.Response(jsonEncode({'session_status': 'COMPLETED'}), 200);
      }
      return http.Response(
        jsonEncode({
          'session_id': 's-1',
          'ticket_code': 'VIQ-4821',
          'session_status': status,
          'registration_number': 'DL01AB1234',
          'vehicle_model': 'Porsche Taycan',
          'inspection_photo_urls': const [],
        }),
        200,
      );
    });
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'jwt';

    await tester.pumpWidget(
      MaterialApp(
        theme: ValetTheme.nighttimeTheme(),
        home: CrewTaskDetailScreen(
          api: api,
          mediaService: StubCrewMediaService(),
          wsConnected: true,
          assignment: CrewAssignment(
            assignmentId: 'a-1',
            sessionId: 's-1',
            ticketCode: 'VIQ-4821',
            assignmentType: 'RETRIEVAL',
            assignmentStatus: 'ACCEPTED',
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Incorrect OTP stays in ready state and shows error
    await tester.enterText(find.byType(TextField), '000000');
    await tester.tap(find.text('Verify Code & Complete Handover'));
    await tester.pumpAndSettle();
    expect(find.text('Invalid handover code'), findsOneWidget);

    // Valid OTP transitions to server-confirmed Task Completed
    await tester.enterText(find.byType(TextField), '482915');
    await tester.tap(find.text('Verify Code & Complete Handover'));
    await tester.pumpAndSettle();
    expect(find.text('Task Completed'), findsOneWidget);
  });

  testWidgets('CrewTaskDetailScreen blocks collection when photo upload fails and allows retry', (tester) async {
    var shouldFailUpload = true;
    final mock = MockClient((req) async {
      if (req.url.path.endsWith('/photos')) {
        if (shouldFailUpload) {
          return http.Response(jsonEncode({'detail': 'Upload failed'}), 503);
        }
        return http.Response(jsonEncode({'photo_url': '/api/v1/sessions/s-1/photos/p1.png'}), 200);
      }
      return http.Response(
        jsonEncode({
          'session_id': 's-1',
          'ticket_code': 'VIQ-4821',
          'session_status': 'COLLECTION_ASSIGNED',
          'registration_number': 'DL01AB1234',
          'vehicle_model': 'Porsche Taycan',
          'inspection_photo_urls': const [],
        }),
        200,
      );
    });
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'jwt';

    final tinyPng = Uint8List.fromList([
      0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D,
      0x49, 0x48, 0x44, 0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
      0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4, 0x89, 0x00, 0x00, 0x00,
      0x0A, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9C, 0x63, 0x00, 0x01, 0x00, 0x00,
      0x05, 0x00, 0x01, 0x0D, 0x0A, 0x2D, 0xB4, 0x00, 0x00, 0x00, 0x00, 0x49,
      0x45, 0x4E, 0x44, 0xAE, 0x42, 0x60, 0x82,
    ]);

    await tester.pumpWidget(
      MaterialApp(
        theme: ValetTheme.nighttimeTheme(),
        home: CrewTaskDetailScreen(
          api: api,
          mediaService: StubCrewMediaService(
            photo: CapturedInspectionPhoto(bytes: tinyPng, filename: 'inspect.png'),
          ),
          wsConnected: true,
          assignment: CrewAssignment(
            assignmentId: 'a-1',
            sessionId: 's-1',
            ticketCode: 'VIQ-4821',
            assignmentType: 'COLLECTION',
            assignmentStatus: 'ACCEPTED',
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Capture Photo'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Capture Photo'));
    await tester.pumpAndSettle();
    expect(find.text('Retry Upload'), findsOneWidget);

    shouldFailUpload = false;
    await tester.ensureVisible(find.text('Retry Upload'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Retry Upload'));
    await tester.pumpAndSettle();
    expect(find.text('Inspection photo uploaded cleanly.'), findsOneWidget);
  });

  testWidgets('Dashboard hydrates authoritative plate and Accept opens inspection directly', (tester) async {
    var assignmentStatus = 'ASSIGNED';
    final mock = MockClient((req) async {
      if (req.url.path.endsWith('/ws-ticket')) {
        return http.Response(jsonEncode({'detail': 'Offline'}), 503);
      }
      if (req.url.path.endsWith('/assignments')) {
        return http.Response(
          jsonEncode([
            {
              'assignment_id': 'a-99',
              'session_id': 's-99',
              'ticket_code': 'VIQ-9999',
              'assignment_type': 'COLLECTION',
              'assignment_status': assignmentStatus,
              'session_status': 'COLLECTION_ASSIGNED',
            }
          ]),
          200,
        );
      }
      if (req.url.path.endsWith('/sessions/s-99')) {
        return http.Response(
          jsonEncode({
            'session_id': 's-99',
            'ticket_code': 'VIQ-9999',
            'session_status': 'COLLECTION_ASSIGNED',
            'registration_number': 'KA05CR9717',
            'vehicle_model': 'Porsche 911',
            'inspection_photo_urls': const [],
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/respond')) {
        assignmentStatus = 'ACCEPTED';
        return http.Response(jsonEncode({'assignment_status': 'ACCEPTED'}), 200);
      }
      return http.Response(
        jsonEncode({
          'availability_status': 'AVAILABLE',
          'completed_assignments': 0,
          'active_assignment_count': 1,
          'gps_tracking_active': true,
        }),
        200,
      );
    });
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'jwt';

    await tester.pumpWidget(
      MaterialApp(
        theme: ValetTheme.daylightTheme(),
        home: CrewDashboardScreen(
          api: api,
          locationService: StubCrewLocationService(status: CrewGpsPermissionState.granted),
          mediaService: StubCrewMediaService(),
          onLogout: () {},
          isDark: false,
          onToggleTheme: () {},
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('KA05CR9717'), findsOneWidget);
    expect(find.text('GPS: Dispatch standby'), findsOneWidget);

    await tester.tap(find.text('Accept Collection Task'));
    await tester.pumpAndSettle();

    expect(find.text('Vehicle inspection'), findsOneWidget);
    expect(find.text('Vehicle Inspection & Receipt'), findsOneWidget);
    expect(find.text('Accept Assignment'), findsNothing);
    expect(find.text('Custom Fuel Level (%)'), findsNothing);
  });

  testWidgets('Offline empty state avoids false empty-queue assurance and disables availability edits', (tester) async {
    var statusPatchCalled = false;
    final mock = MockClient((req) async {
      if (req.method == 'PATCH' && req.url.path.endsWith('/status')) {
        statusPatchCalled = true;
      }
      throw Exception('Network unreachable');
    });
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'jwt';

    await tester.pumpWidget(
      MaterialApp(
        theme: ValetTheme.nighttimeTheme(),
        home: CrewDashboardScreen(
          api: api,
          locationService: StubCrewLocationService(status: CrewGpsPermissionState.granted),
          mediaService: StubCrewMediaService(),
          onLogout: () {},
          isDark: true,
          onToggleTheme: () {},
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Last confirmed: No active tasks'), findsOneWidget);
    expect(find.text('Reconnect to check for new assignments.'), findsOneWidget);
    expect(find.text('Reconnect to update availability.'), findsOneWidget);

    await tester.tap(find.text('On break'));
    await tester.pumpAndSettle();
    expect(statusPatchCalled, isFalse);
  });

  testWidgets('Inspection form supports large system font and reveals Custom fuel input only when selected', (tester) async {
    tester.view.physicalSize = const Size(320, 568);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final mock = MockClient((req) async => http.Response(
          jsonEncode({
            'session_id': 's-1',
            'ticket_code': 'VIQ-LONG-1234567890',
            'session_status': 'COLLECTION_ASSIGNED',
            'registration_number': 'KA05CR9717',
            'vehicle_model': 'Porsche 911',
            'inspection_photo_urls': const [],
          }),
          200,
        ));
    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'jwt';

    await tester.pumpWidget(
      MediaQuery(
        data: const MediaQueryData(textScaler: TextScaler.linear(1.5)),
        child: MaterialApp(
          theme: ValetTheme.daylightTheme(),
          home: CrewTaskDetailScreen(
            api: api,
            mediaService: StubCrewMediaService(),
            wsConnected: true,
            assignment: CrewAssignment(
              assignmentId: 'a-1',
              sessionId: 's-1',
              ticketCode: 'VIQ-LONG-1234567890',
              assignmentType: 'COLLECTION',
              assignmentStatus: 'ACCEPTED',
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.scrollUntilVisible(
      find.text('Empty'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Empty'), findsOneWidget);
    expect(find.text('Custom Fuel Level (%)'), findsNothing);
    await tester.scrollUntilVisible(
      find.text('Custom'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.ensureVisible(find.text('Custom'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Custom'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Custom Fuel Level (%)'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.ensureVisible(find.text('Custom Fuel Level (%)'));
    await tester.pumpAndSettle();
    expect(find.text('Custom Fuel Level (%)'), findsOneWidget);
  });
}
