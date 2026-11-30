import 'dart:convert';
import 'package:http/http.dart' as http;

class ValetApiClient {
  ValetApiClient({this.baseUrl = 'http://10.0.2.2:8000/api/v1'});

  String baseUrl;
  String? accessToken;
  String? refreshToken;
  String? userId;
  String? businessId;

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (accessToken != null) 'Authorization': 'Bearer $accessToken',
      };

  String get wsUrl {
    final httpUri = Uri.parse(baseUrl);
    final scheme = httpUri.scheme == 'https' ? 'wss' : 'ws';
    return '$scheme://${httpUri.host}:${httpUri.port}/ws/valet?token=$accessToken';
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final res = await http.post(
      Uri.parse('$baseUrl/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    if (res.statusCode != 200) {
      throw Exception(_extractError(res));
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    accessToken = data['access_token'] as String?;
    refreshToken = data['refresh_token'] as String?;
    userId = data['user_id'] as String?;
    businessId = data['business_id'] as String?;
    return data;
  }

  Future<bool> tryRefreshToken() async {
    if (refreshToken == null) return false;
    final res = await http.post(
      Uri.parse('$baseUrl/auth/refresh'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'refresh_token': refreshToken}),
    );
    if (res.statusCode != 200) return false;
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    accessToken = data['access_token'] as String?;
    refreshToken = data['refresh_token'] as String?;
    return true;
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
    req.files.add(http.MultipartFile.fromBytes('file', bytes, filename: filename));
    final streamed = await req.send();
    final res = await http.Response.fromStream(streamed);
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<List<dynamic>> getMyAssignments() async {
    final res = await http.get(Uri.parse('$baseUrl/valets/me/assignments'), headers: _headers);
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<List<dynamic>> getSessions() async {
    final res = await http.get(Uri.parse('$baseUrl/sessions'), headers: _headers);
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<Map<String, dynamic>> getSession(String sessionId) async {
    final res = await http.get(Uri.parse('$baseUrl/sessions/$sessionId'), headers: _headers);
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getMyMetrics() async {
    final res = await http.get(Uri.parse('$baseUrl/valets/me/metrics'), headers: _headers);
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateStatus(String status) async {
    final res = await http.patch(
      Uri.parse('$baseUrl/valets/me/status'),
      headers: _headers,
      body: jsonEncode({'availability_status': status}),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> sendActiveLocation(double lat, double lng) async {
    final res = await http.post(
      Uri.parse('$baseUrl/valets/me/location'),
      headers: _headers,
      body: jsonEncode({'latitude': lat, 'longitude': lng}),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> respondAssignment(
    String assignmentId, {
    required bool accept,
    String? reason,
  }) async {
    final res = await http.post(
      Uri.parse('$baseUrl/valets/assignments/$assignmentId/respond'),
      headers: _headers,
      body: jsonEncode({'accept': accept, 'rejection_reason': reason}),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> collectVehicle(
    String sessionId, {
    int? fuelLevelPct,
    required bool existingDamageFlag,
    String? damageNotes,
  }) async {
    final res = await http.post(
      Uri.parse('$baseUrl/sessions/$sessionId/collect'),
      headers: _headers,
      body: jsonEncode({
        'fuel_level_pct': fuelLevelPct,
        'existing_damage_flag': existingDamageFlag,
        'damage_notes': damageNotes,
        'photo_urls': [],
      }),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> confirmParked(String sessionId) async {
    final res = await http.post(
      Uri.parse('$baseUrl/sessions/$sessionId/confirm-parked'),
      headers: _headers,
      body: jsonEncode({}),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> advanceRetrievalProgress(String sessionId, String stage) async {
    final res = await http.post(
      Uri.parse('$baseUrl/sessions/$sessionId/retrieval-progress'),
      headers: _headers,
      body: jsonEncode({'stage': stage}),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> verifyHandoverOtp(String sessionId, String otp) async {
    final res = await http.post(
      Uri.parse('$baseUrl/sessions/$sessionId/verify-handover'),
      headers: _headers,
      body: jsonEncode({'otp': otp}),
    );
    if (res.statusCode != 200) throw Exception(_extractError(res));
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  String _extractError(http.Response res) {
    try {
      final body = jsonDecode(res.body);
      if (body is Map && body['detail'] is Map) {
        return body['detail']['message']?.toString() ?? 'Request failed (${res.statusCode})';
      }
      return body['detail']?.toString() ?? 'Request failed (${res.statusCode})';
    } catch (_) {
      return 'Request failed (${res.statusCode})';
    }
  }
}
