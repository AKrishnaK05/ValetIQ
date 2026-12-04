import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

class ValetApiException implements Exception {
  ValetApiException(this.message, this.statusCode, {this.code});

  final String message;
  final int statusCode;
  final String? code;

  bool get isUnauthorized => statusCode == 401;
  bool get isConflict => statusCode == 409;
  bool get isTransient => statusCode == 0 || statusCode == 429 || statusCode >= 500;

  @override
  String toString() => message;
}

class WsTicket {
  WsTicket({required this.ticket, required this.expiresIn, required this.protocol});

  final String ticket;
  final int expiresIn;
  final String protocol;
}

class ValetApiClient {
  ValetApiClient({
    this.baseUrl = 'http://10.0.2.2:8000/api/v1',
    http.Client? httpClient,
    this.onSessionExpired,
  }) : _client = httpClient ?? http.Client();

  String baseUrl;
  final http.Client _client;
  final void Function()? onSessionExpired;

  String? accessToken;
  String? refreshToken;
  String? userId;
  String? businessId;

  Future<bool>? _refreshInFlight;
  int _logoutEpoch = 0;

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (accessToken != null) 'Authorization': 'Bearer $accessToken',
      };

  Uri get wsEndpointUri {
    final httpUri = Uri.parse(baseUrl);
    final scheme = httpUri.scheme == 'https' ? 'wss' : 'ws';
    final portPart = httpUri.hasPort ? ':${httpUri.port}' : '';
    return Uri.parse('$scheme://${httpUri.host}$portPart/ws/valet');
  }

  Uri _resolveMediaUri(String photoUrl) {
    if (photoUrl.startsWith('http://') || photoUrl.startsWith('https://')) {
      return Uri.parse(photoUrl);
    }
    final apiUri = Uri.parse(baseUrl);
    final portPart = apiUri.hasPort ? ':${apiUri.port}' : '';
    final normalized = photoUrl.startsWith('/') ? photoUrl : '/$photoUrl';
    return Uri.parse('${apiUri.scheme}://${apiUri.host}$portPart$normalized');
  }

  Future<http.Response> _sendWithAuth(
    Future<http.Response> Function() fn, {
    bool allowRefresh = true,
  }) async {
    final res = await fn();
    if (res.statusCode == 401 && allowRefresh && refreshToken != null) {
      final refreshed = await tryRefreshToken();
      if (refreshed) {
        return fn();
      }
      onSessionExpired?.call();
    }
    return res;
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    if (res.statusCode != 200) {
      throw _buildError(res);
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    accessToken = data['access_token'] as String?;
    refreshToken = data['refresh_token'] as String?;
    userId = data['user_id'] as String?;
    businessId = data['business_id'] as String?;
    return data;
  }

  Future<Map<String, dynamic>> getMe() async {
    final res = await _sendWithAuth(
      () => _client.get(Uri.parse('$baseUrl/auth/me'), headers: _headers),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<bool> tryRefreshToken() {
    if (_refreshInFlight != null) return _refreshInFlight!;
    final currentRefresh = refreshToken;
    if (currentRefresh == null) return Future.value(false);

    final startEpoch = _logoutEpoch;
    final completer = Completer<bool>();
    _refreshInFlight = completer.future;

    () async {
      try {
        final res = await _client.post(
          Uri.parse('$baseUrl/auth/refresh'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'refresh_token': currentRefresh}),
        );
        if (_logoutEpoch != startEpoch) {
          completer.complete(false);
          return;
        }
        if (res.statusCode != 200) {
          if (res.statusCode == 401 || res.statusCode == 403) {
            accessToken = null;
            refreshToken = null;
          }
          completer.complete(false);
          return;
        }
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        if (_logoutEpoch != startEpoch) {
          completer.complete(false);
          return;
        }
        accessToken = data['access_token'] as String?;
        refreshToken = data['refresh_token'] as String?;
        completer.complete(accessToken != null);
      } catch (_) {
        completer.complete(false);
      } finally {
        _refreshInFlight = null;
      }
    }();

    return completer.future;
  }

  Future<void> logout() async {
    _logoutEpoch += 1;
    _refreshInFlight = null;
    final tok = accessToken;
    accessToken = null;
    refreshToken = null;
    userId = null;
    businessId = null;
    if (tok == null) return;
    try {
      await _client.post(
        Uri.parse('$baseUrl/auth/logout'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $tok',
        },
      );
    } catch (_) {
      // Local credentials already cleared
    }
  }

  Future<WsTicket> createWsTicket() async {
    final res = await _sendWithAuth(
      () => _client.post(
        Uri.parse('$baseUrl/ws-ticket'),
        headers: _headers,
        body: jsonEncode({'scope': 'valet'}),
      ),
    );
    if (res.statusCode != 200) throw _buildError(res);
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    return WsTicket(
      ticket: data['ticket'] as String,
      expiresIn: (data['expires_in'] as num?)?.toInt() ?? 30,
      protocol: (data['protocol'] as String?) ?? 'valetiq.v1',
    );
  }

  Future<Map<String, dynamic>> uploadPhotoBytes(
    String sessionId,
    List<int> bytes, {
    String filename = 'inspection.jpg',
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/sessions/$sessionId/photos'));
    if (accessToken != null) {
      req.headers['Authorization'] = 'Bearer $accessToken';
    }
    final lower = filename.toLowerCase();
    final mediaType = lower.endsWith('.png')
        ? MediaType('image', 'png')
        : lower.endsWith('.webp')
            ? MediaType('image', 'webp')
            : (lower.endsWith('.jpg') || lower.endsWith('.jpeg'))
                ? MediaType('image', 'jpeg')
                : MediaType('application', 'octet-stream');
    req.files.add(
      http.MultipartFile.fromBytes(
        'file',
        bytes,
        filename: filename,
        contentType: mediaType,
      ),
    );
    final streamed = await _client.send(req);
    final res = await http.Response.fromStream(streamed);
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Uint8List> fetchPrivatePhotoBytes(String photoUrl) async {
    final res = await _sendWithAuth(
      () => _client.get(
        _resolveMediaUri(photoUrl),
        headers: {if (accessToken != null) 'Authorization': 'Bearer $accessToken'},
      ),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return res.bodyBytes;
  }

  Future<List<dynamic>> getMyAssignments() async {
    final res = await _sendWithAuth(
      () => _client.get(Uri.parse('$baseUrl/valets/me/assignments'), headers: _headers),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<List<dynamic>> getSessions() async {
    final res = await _sendWithAuth(
      () => _client.get(Uri.parse('$baseUrl/sessions'), headers: _headers),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<Map<String, dynamic>> getSession(String sessionId) async {
    final res = await _sendWithAuth(
      () => _client.get(Uri.parse('$baseUrl/sessions/$sessionId'), headers: _headers),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getMyMetrics() async {
    final res = await _sendWithAuth(
      () => _client.get(Uri.parse('$baseUrl/valets/me/metrics'), headers: _headers),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateStatus(String status) async {
    final res = await _sendWithAuth(
      () => _client.patch(
        Uri.parse('$baseUrl/valets/me/status'),
        headers: _headers,
        body: jsonEncode({'availability_status': status}),
      ),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> sendActiveLocation(double lat, double lng) async {
    final res = await _sendWithAuth(
      () => _client.post(
        Uri.parse('$baseUrl/valets/me/location'),
        headers: _headers,
        body: jsonEncode({'latitude': lat, 'longitude': lng}),
      ),
      allowRefresh: false,
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> respondAssignment(
    String assignmentId, {
    required bool accept,
    String? reason,
  }) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/valets/assignments/$assignmentId/respond'),
      headers: _headers,
      body: jsonEncode({'accept': accept, 'rejection_reason': reason}),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> collectVehicle(
    String sessionId, {
    int? fuelLevelPct,
    required bool existingDamageFlag,
    String? damageNotes,
    List<String> photoUrls = const [],
  }) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/sessions/$sessionId/collect'),
      headers: _headers,
      body: jsonEncode({
        'fuel_level_pct': fuelLevelPct,
        'existing_damage_flag': existingDamageFlag,
        'damage_notes': damageNotes,
        'photo_urls': photoUrls,
      }),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> confirmParked(String sessionId) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/sessions/$sessionId/confirm-parked'),
      headers: _headers,
      body: jsonEncode({}),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> advanceRetrievalProgress(String sessionId, String stage) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/sessions/$sessionId/retrieval-progress'),
      headers: _headers,
      body: jsonEncode({'stage': stage}),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> regenerateHandoverCode(String sessionId) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/sessions/$sessionId/handover-code/regenerate'),
      headers: _headers,
      body: jsonEncode({}),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> verifyHandoverOtp(String sessionId, String otp) async {
    final res = await _client.post(
      Uri.parse('$baseUrl/sessions/$sessionId/verify-handover'),
      headers: _headers,
      body: jsonEncode({'otp': otp}),
    );
    if (res.statusCode != 200) throw _buildError(res);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  ValetApiException _buildError(http.Response res) {
    try {
      final body = jsonDecode(res.body);
      if (body is Map && body['detail'] is Map) {
        final detail = body['detail'] as Map;
        return ValetApiException(
          detail['message']?.toString() ?? 'Request failed (${res.statusCode})',
          res.statusCode,
          code: detail['code']?.toString(),
        );
      }
      return ValetApiException(
        body['detail']?.toString() ?? 'Request failed (${res.statusCode})',
        res.statusCode,
      );
    } catch (_) {
      return ValetApiException('Request failed (${res.statusCode})', res.statusCode);
    }
  }
}
