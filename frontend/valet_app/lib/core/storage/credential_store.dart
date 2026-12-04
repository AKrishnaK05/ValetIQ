import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class StoredCrewSession {
  StoredCrewSession({
    required this.accessToken,
    required this.refreshToken,
    required this.userId,
    required this.businessId,
    required this.baseUrl,
  });

  final String accessToken;
  final String refreshToken;
  final String userId;
  final String? businessId;
  final String baseUrl;

  Map<String, dynamic> toJson() => {
        'access_token': accessToken,
        'refresh_token': refreshToken,
        'user_id': userId,
        'business_id': businessId,
        'base_url': baseUrl,
      };

  factory StoredCrewSession.fromJson(Map<String, dynamic> json) => StoredCrewSession(
        accessToken: json['access_token'] as String,
        refreshToken: json['refresh_token'] as String,
        userId: json['user_id'] as String,
        businessId: json['business_id'] as String?,
        baseUrl: json['base_url'] as String,
      );
}

abstract class CrewCredentialStore {
  Future<StoredCrewSession?> read();
  Future<void> write(StoredCrewSession session);
  Future<void> clear();
}

class SecureCrewCredentialStore implements CrewCredentialStore {
  static const _storageKey = 'valetiq_crew_session_v3';
  final FlutterSecureStorage _storage = const FlutterSecureStorage();

  @override
  Future<StoredCrewSession?> read() async {
    try {
      final raw = await _storage.read(key: _storageKey);
      if (raw == null || raw.isEmpty) return null;
      return StoredCrewSession.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> write(StoredCrewSession session) async {
    await _storage.write(key: _storageKey, value: jsonEncode(session.toJson()));
  }

  @override
  Future<void> clear() async {
    await _storage.delete(key: _storageKey);
  }
}

class MemoryCrewCredentialStore implements CrewCredentialStore {
  StoredCrewSession? _session;

  @override
  Future<StoredCrewSession?> read() async => _session;

  @override
  Future<void> write(StoredCrewSession session) async {
    _session = session;
  }

  @override
  Future<void> clear() async {
    _session = null;
  }
}
