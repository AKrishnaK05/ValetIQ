import 'package:flutter/foundation.dart';

/// Runtime configuration for ValetIQ Crew.
/// Never hardcodes production credentials or prefilled passwords.
class CrewConfig {
  static const String _envApiBaseUrl = String.fromEnvironment(
    'VALETIQ_API_BASE_URL',
    defaultValue: '',
  );

  static String get defaultApiBaseUrl {
    if (_envApiBaseUrl.isNotEmpty) return _envApiBaseUrl;
    return kReleaseMode ? 'https://api.valetiq.com/api/v1' : 'http://10.0.2.2:8000/api/v1';
  }

  static const bool _allowOriginOverrideFlag = bool.fromEnvironment(
    'VALETIQ_ALLOW_ORIGIN_OVERRIDE',
    defaultValue: false,
  );

  /// Restricts editable backend origin to debug builds or explicitly authorized builds.
  static bool get allowCustomOriginOverride => kDebugMode || _allowOriginOverrideFlag;

  /// Enforces HTTPS in release builds unless custom origin override was explicitly authorized.
  static bool isPermittedBaseUrl(String rawUrl) {
    final uri = Uri.tryParse(rawUrl.trim());
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) return false;
    if (kReleaseMode && !_allowOriginOverrideFlag) {
      return uri.scheme == 'https';
    }
    return uri.scheme == 'https' || uri.scheme == 'http';
  }
}
