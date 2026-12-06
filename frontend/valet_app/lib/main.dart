import 'package:flutter/material.dart';
import 'core/configuration/crew_config.dart';
import 'core/location/location_service.dart';
import 'core/media/media_capture_service.dart';
import 'core/storage/credential_store.dart';
import 'design_system/valet_theme.dart';
import 'features/authentication/crew_login_screen.dart';
import 'features/dashboard/crew_dashboard_screen.dart';
import 'services/api_client.dart';

void main() {
  runApp(const ValetIQApp());
}

class ValetIQApp extends StatefulWidget {
  const ValetIQApp({
    super.key,
    this.apiClient,
    this.credentialStore,
    this.locationService,
    this.mediaService,
  });

  final ValetApiClient? apiClient;
  final CrewCredentialStore? credentialStore;
  final CrewLocationService? locationService;
  final CrewMediaCaptureService? mediaService;

  @override
  State<ValetIQApp> createState() => _ValetIQAppState();
}

class _ValetIQAppState extends State<ValetIQApp> {
  late final CrewCredentialStore _credentialStore =
      widget.credentialStore ?? SecureCrewCredentialStore();
  late final CrewLocationService _locationService =
      widget.locationService ?? GeolocatorCrewLocationService();
  late final CrewMediaCaptureService _mediaService =
      widget.mediaService ?? ImagePickerCrewMediaService();
  late final ValetApiClient _api = widget.apiClient ??
      ValetApiClient(
        baseUrl: CrewConfig.defaultApiBaseUrl,
        onSessionExpired: _handleSessionExpired,
      );

  bool _restoring = true;
  bool _authenticated = false;
  bool _isDark = true;
  String? _sessionNotice;

  @override
  void initState() {
    super.initState();
    _restoreSession();
  }

  void _handleSessionExpired() {
    _credentialStore.clear();
    if (mounted) {
      setState(() {
        _authenticated = false;
        _sessionNotice = 'Your session expired. Please sign in again.';
      });
    }
  }

  Future<void> _restoreSession() async {
    final stored = await _credentialStore.read();
    if (stored == null) {
      if (mounted) setState(() => _restoring = false);
      return;
    }

    if (stored.baseUrl != _api.baseUrl) {
      await _credentialStore.clear();
      if (mounted) setState(() => _restoring = false);
      return;
    }
    _api.accessToken = stored.accessToken;
    _api.refreshToken = stored.refreshToken;
    _api.userId = stored.userId;
    _api.businessId = stored.businessId;

    try {
      await _api.getMe();
      if (!mounted) return;
      setState(() {
        _authenticated = true;
        _restoring = false;
      });
    } on ValetApiException catch (e) {
      if (e.isUnauthorized || e.statusCode == 403) {
        await _credentialStore.clear();
        _api.accessToken = null;
        _api.refreshToken = null;
        if (mounted) {
          setState(() {
            _authenticated = false;
            _sessionNotice = 'Session expired or revoked. Please sign in again.';
            _restoring = false;
          });
        }
      } else {
        // Preserve valid saved credential during transient 503/network outage
        if (mounted) {
          setState(() {
            _authenticated = true;
            _restoring = false;
          });
        }
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _authenticated = true;
          _restoring = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ValetIQ Crew',
      debugShowCheckedModeBanner: false,
      theme: ValetTheme.daylightTheme(),
      darkTheme: ValetTheme.nighttimeTheme(),
      themeMode: _isDark ? ThemeMode.dark : ThemeMode.light,
      home: _restoring
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : _authenticated
              ? CrewDashboardScreen(
                  api: _api,
                  locationService: _locationService,
                  mediaService: _mediaService,
                  isDark: _isDark,
                  onToggleTheme: () => setState(() => _isDark = !_isDark),
                  onLogout: () async {
                    await _credentialStore.clear();
                    if (mounted) {
                      setState(() {
                        _authenticated = false;
                        _sessionNotice = null;
                      });
                    }
                  },
                )
              : CrewLoginScreen(
                  api: _api,
                  credentialStore: _credentialStore,
                  isDark: _isDark,
                  onToggleTheme: () => setState(() => _isDark = !_isDark),
                  sessionNotice: _sessionNotice,
                  onAuthenticated: () => setState(() {
                    _sessionNotice = null;
                    _authenticated = true;
                  }),
                ),
    );
  }
}
