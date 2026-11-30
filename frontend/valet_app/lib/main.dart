import 'package:flutter/material.dart';
import 'screens/home_screen.dart';
import 'screens/login_screen.dart';
import 'services/api_client.dart';

void main() {
  runApp(const ValetIQApp());
}

class ValetIQApp extends StatefulWidget {
  const ValetIQApp({super.key});

  @override
  State<ValetIQApp> createState() => _ValetIQAppState();
}

class _ValetIQAppState extends State<ValetIQApp> {
  final ValetApiClient _api = ValetApiClient();
  bool _authenticated = false;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ValetIQ Staff',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        colorSchemeSeed: const Color(0xFF10B981),
      ),
      home: _authenticated
          ? ValetHomeScreen(
              api: _api,
              onLogout: () => setState(() {
                _api.accessToken = null;
                _authenticated = false;
              }),
            )
          : LoginScreen(
              api: _api,
              onAuthenticated: () => setState(() => _authenticated = true),
            ),
    );
  }
}
