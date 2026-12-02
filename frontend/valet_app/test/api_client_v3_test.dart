import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:valetiq_valet_app/services/api_client.dart';

void main() {
  test('createWsTicket uses POST /ws-ticket and wsEndpointUri omits query token', () async {
    late http.Request captured;
    final mock = MockClient((req) async {
      captured = req;
      return http.Response(
        jsonEncode({'ticket': 'single-use-1', 'expires_in': 30, 'protocol': 'valetiq.v1'}),
        200,
      );
    });

    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'staff-jwt';
    final wsTicket = await api.createWsTicket();

    expect(captured.url.path, '/api/v1/ws-ticket');
    expect(jsonDecode(captured.body), {'scope': 'valet'});
    expect(wsTicket.ticket, 'single-use-1');
    expect(wsTicket.protocol, 'valetiq.v1');
    expect(api.wsEndpointUri.toString(), 'ws://localhost:8000/ws/valet');
    expect(api.wsEndpointUri.queryParameters, isEmpty);
  });

  test('fetchPrivatePhotoBytes sends Bearer header and throws ValetApiException on 403', () async {
    final mock = MockClient((req) async {
      expect(req.headers['Authorization'], 'Bearer staff-jwt');
      if (req.url.path.endsWith('forbidden.png')) {
        return http.Response(jsonEncode({'detail': {'message': 'Forbidden'}}), 403);
      }
      return http.Response.bytes(Uint8List.fromList([1, 2, 3]), 200);
    });

    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'staff-jwt';

    final bytes = await api.fetchPrivatePhotoBytes('/api/v1/sessions/s-1/photos/ok.png');
    expect(bytes, [1, 2, 3]);

    expect(
      () => api.fetchPrivatePhotoBytes('/api/v1/sessions/s-1/photos/forbidden.png'),
      throwsA(isA<ValetApiException>().having((e) => e.statusCode, 'statusCode', 403)),
    );
  });

  test('logout clears local credentials and calls POST /auth/logout', () async {
    String? logoutPath;
    final mock = MockClient((req) async {
      logoutPath = req.url.path;
      return http.Response('', 204);
    });

    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'staff-jwt';
    api.refreshToken = 'staff-refresh';

    await api.logout();
    expect(logoutPath, '/api/v1/auth/logout');
    expect(api.accessToken, isNull);
    expect(api.refreshToken, isNull);
  });

  test('regenerateHandoverCode calls POST /sessions/{id}/handover-code/regenerate', () async {
    String? calledPath;
    final mock = MockClient((req) async {
      calledPath = req.url.path;
      return http.Response(jsonEncode({'expires_at': '2026-12-01T12:00:00Z'}), 200);
    });

    final api = ValetApiClient(baseUrl: 'http://localhost:8000/api/v1', httpClient: mock);
    api.accessToken = 'staff-jwt';
    final res = await api.regenerateHandoverCode('session-1');
    expect(calledPath, '/api/v1/sessions/session-1/handover-code/regenerate');
    expect(res['expires_at'], '2026-12-01T12:00:00Z');
  });
}
