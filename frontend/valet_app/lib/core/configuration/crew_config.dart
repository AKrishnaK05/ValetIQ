/// Runtime configuration for ValetIQ Crew.
/// Never hardcodes production credentials or prefilled passwords.
class CrewConfig {
  static const String defaultApiBaseUrl = String.fromEnvironment(
    'VALETIQ_API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000/api/v1',
  );

  static const bool allowCustomOriginOverride = bool.fromEnvironment(
    'VALETIQ_ALLOW_ORIGIN_OVERRIDE',
    defaultValue: true,
  );
}
