import 'package:flutter/material.dart';
import '../../core/configuration/crew_config.dart';
import '../../core/storage/credential_store.dart';
import '../../design_system/crew_components.dart';
import '../../design_system/valet_theme.dart';
import '../../services/api_client.dart';

class CrewLoginScreen extends StatefulWidget {
  const CrewLoginScreen({
    super.key,
    required this.api,
    required this.credentialStore,
    required this.onAuthenticated,
    required this.isDark,
    required this.onToggleTheme,
    this.sessionNotice,
  });

  final ValetApiClient api;
  final CrewCredentialStore credentialStore;
  final VoidCallback onAuthenticated;
  final bool isDark;
  final VoidCallback onToggleTheme;
  final String? sessionNotice;

  @override
  State<CrewLoginScreen> createState() => _CrewLoginScreenState();
}

class _CrewLoginScreenState extends State<CrewLoginScreen> {
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  late final TextEditingController _urlCtrl = TextEditingController(
    text: widget.api.baseUrl.isNotEmpty ? widget.api.baseUrl : CrewConfig.defaultApiBaseUrl,
  );
  bool _obscurePassword = true;
  bool _loading = false;
  String? _error;

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passCtrl.dispose();
    _urlCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final email = _emailCtrl.text.trim();
    final pass = _passCtrl.text;
    if (email.isEmpty || pass.isEmpty) {
      setState(() => _error = 'Enter your staff email and password.');
      return;
    }

    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final candidateUrl = CrewConfig.allowCustomOriginOverride && _urlCtrl.text.trim().isNotEmpty
          ? _urlCtrl.text.trim()
          : widget.api.baseUrl;
      if (!CrewConfig.isPermittedBaseUrl(candidateUrl)) {
        throw ValetApiException('Invalid or insecure backend API URL.', 400);
      }
      widget.api.baseUrl = candidateUrl;
      final res = await widget.api.login(email, pass);
      if (res['role'] != 'VALET') {
        await widget.api.logout();
        throw ValetApiException('Please sign in with an authorized VALET account.', 403);
      }
      await widget.credentialStore.write(
        StoredCrewSession(
          accessToken: widget.api.accessToken!,
          refreshToken: widget.api.refreshToken ?? '',
          userId: widget.api.userId ?? '',
          businessId: widget.api.businessId,
          baseUrl: widget.api.baseUrl,
        ),
      );
      widget.onAuthenticated();
    } catch (e) {
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        actions: [
          IconButton(
            tooltip: widget.isDark ? 'Switch to Daylight theme' : 'Switch to Nighttime theme',
            onPressed: widget.onToggleTheme,
            icon: Icon(widget.isDark ? Icons.wb_sunny_outlined : Icons.nightlight_round),
          ),
        ],
      ),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(22),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Center(child: ValetBrandMark(size: 42)),
                      const SizedBox(height: 12),
                      const Text(
                        'ValetIQ Crew',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 24, fontWeight: FontWeight.w900),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Field Operations & Secure Vehicle Handover',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 13,
                          color: Theme.of(context).colorScheme.onSurface.withValues(alpha: 0.72),
                        ),
                      ),
                      const SizedBox(height: 18),
                      if (widget.sessionNotice != null)
                        Container(
                          padding: const EdgeInsets.all(10),
                          margin: const EdgeInsets.only(bottom: 12),
                          decoration: BoxDecoration(
                            color: ValetPalette.warning.withValues(alpha: 0.16),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: ValetPalette.warning.withValues(alpha: 0.5)),
                          ),
                          child: Text(
                            widget.sessionNotice!,
                            style: TextStyle(
                              fontWeight: FontWeight.w600,
                              color: widget.isDark
                                  ? ValetPalette.warningTextNight
                                  : ValetPalette.warningTextDay,
                            ),
                          ),
                        ),
                      if (_error != null)
                        Container(
                          padding: const EdgeInsets.all(10),
                          margin: const EdgeInsets.only(bottom: 12),
                          decoration: BoxDecoration(
                            color: ValetPalette.danger.withValues(alpha: 0.16),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: ValetPalette.danger.withValues(alpha: 0.5)),
                          ),
                          child: Text(
                            _error!,
                            style: TextStyle(
                              color: widget.isDark
                                  ? ValetPalette.dangerTextNight
                                  : ValetPalette.dangerTextDay,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      if (CrewConfig.allowCustomOriginOverride) ...[
                        TextField(
                          controller: _urlCtrl,
                          keyboardType: TextInputType.url,
                          decoration: const InputDecoration(
                            labelText: 'Backend API URL',
                            border: OutlineInputBorder(),
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],
                      TextField(
                        controller: _emailCtrl,
                        keyboardType: TextInputType.emailAddress,
                        autofillHints: const [AutofillHints.username],
                        decoration: const InputDecoration(
                          labelText: 'Staff Email',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _passCtrl,
                        obscureText: _obscurePassword,
                        autofillHints: const [AutofillHints.password],
                        decoration: InputDecoration(
                          labelText: 'Password',
                          border: const OutlineInputBorder(),
                          suffixIcon: IconButton(
                            tooltip: _obscurePassword ? 'Show password' : 'Hide password',
                            onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
                            icon: Icon(_obscurePassword ? Icons.visibility : Icons.visibility_off),
                          ),
                        ),
                      ),
                      const SizedBox(height: 18),
                      PrimaryTaskButton(
                        label: 'Sign In',
                        isLoading: _loading,
                        onPressed: _submit,
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
