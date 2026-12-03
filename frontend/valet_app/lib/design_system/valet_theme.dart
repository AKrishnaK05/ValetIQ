import 'package:flutter/material.dart';

/// ValetIQ Crew Design Tokens & High-Contrast Field Themes (Daylight & Nighttime).
class ValetPalette {
  // Nighttime High-Contrast
  static const Color nightCanvas = Color(0xFF09090B);
  static const Color nightSurface = Color(0xFF121216);
  static const Color nightSurfaceElevated = Color(0xFF1C1C22);
  static const Color nightBorder = Color(0xFF2E2E36);
  static const Color nightText = Color(0xFFFAFAFA);
  static const Color nightMuted = Color(0xFFA1A1AA);
  static const Color nightPrimary = Color(0xFF22C55E);
  static const Color nightOnPrimary = Color(0xFF052E16);
  static const Color nightPriority = Color(0xFFFCD34D);

  // Outdoor Daylight High-Contrast
  static const Color dayCanvas = Color(0xFFFAFAFA);
  static const Color daySurface = Color(0xFFFFFFFF);
  static const Color daySurfaceElevated = Color(0xFFF4F4F5);
  static const Color dayBorder = Color(0xFFD4D4D8);
  static const Color dayText = Color(0xFF09090B);
  static const Color dayMuted = Color(0xFF3F3F46);
  static const Color dayPrimary = Color(0xFF15803D);
  static const Color dayOnPrimary = Color(0xFFFFFFFF);
  static const Color dayPriority = Color(0xFF92400E);

  // Semantic
  static const Color success = Color(0xFF16A34A);
  static const Color danger = Color(0xFFDC2626);
  static const Color dangerTextNight = Color(0xFFFCA5A5);
  static const Color dangerTextDay = Color(0xFF991B1B);
  static const Color warning = Color(0xFFF59E0B);
  static const Color warningTextNight = Color(0xFFFDE68A);
  static const Color warningTextDay = Color(0xFF92400E);
}

class ValetTypography {
  static const TextStyle plate = TextStyle(
    fontSize: 28,
    fontWeight: FontWeight.w900,
    letterSpacing: 0.6,
    fontFeatures: [FontFeature.tabularFigures()],
  );

  static const TextStyle bayNumber = TextStyle(
    fontSize: 24,
    fontWeight: FontWeight.w900,
    letterSpacing: 0.4,
    fontFeatures: [FontFeature.tabularFigures()],
  );

  static const TextStyle priorityLabel = TextStyle(
    fontSize: 12,
    fontWeight: FontWeight.w800,
    letterSpacing: 0.6,
  );

  static const TextStyle guidance = TextStyle(
    fontSize: 14.5,
    fontWeight: FontWeight.w600,
  );
}

class ValetTheme {
  static ThemeData nighttimeTheme() => _buildTheme(isDark: true);
  static ThemeData daylightTheme() => _buildTheme(isDark: false);

  static ThemeData _buildTheme({required bool isDark}) {
    final canvas = isDark ? ValetPalette.nightCanvas : ValetPalette.dayCanvas;
    final surface = isDark ? ValetPalette.nightSurface : ValetPalette.daySurface;
    final surfaceElevated = isDark ? ValetPalette.nightSurfaceElevated : ValetPalette.daySurfaceElevated;
    final border = isDark ? ValetPalette.nightBorder : ValetPalette.dayBorder;
    final text = isDark ? ValetPalette.nightText : ValetPalette.dayText;
    final muted = isDark ? ValetPalette.nightMuted : ValetPalette.dayMuted;
    final primary = isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary;
    final onPrimary = isDark ? ValetPalette.nightOnPrimary : ValetPalette.dayOnPrimary;

    final scheme = isDark
        ? ColorScheme.dark(
            primary: primary,
            onPrimary: onPrimary,
            secondary: primary,
            onSecondary: onPrimary,
            surface: surface,
            onSurface: text,
            error: ValetPalette.danger,
            onError: Colors.white,
          )
        : ColorScheme.light(
            primary: primary,
            onPrimary: onPrimary,
            secondary: primary,
            onSecondary: onPrimary,
            surface: surface,
            onSurface: text,
            error: ValetPalette.danger,
            onError: Colors.white,
          );

    return ThemeData(
      brightness: isDark ? Brightness.dark : Brightness.light,
      scaffoldBackgroundColor: canvas,
      colorScheme: scheme,
      appBarTheme: AppBarTheme(
        backgroundColor: surface,
        foregroundColor: text,
        elevation: 0,
        scrolledUnderElevation: 0,
        surfaceTintColor: Colors.transparent,
      ),
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: BorderSide(color: border, width: 1.5),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: surfaceElevated,
        labelStyle: TextStyle(color: muted, fontWeight: FontWeight.w600),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: border, width: 1.5),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: primary, width: 2),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: ValetPalette.danger, width: 1.5),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: ValetPalette.danger, width: 2),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(48, 48),
          foregroundColor: text,
          side: BorderSide(color: border, width: 1.5),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: const Size(48, 48),
          foregroundColor: primary,
          textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          minimumSize: const Size(48, 48),
          backgroundColor: primary,
          foregroundColor: onPrimary,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w800),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: surfaceElevated,
        selectedColor: primary,
        disabledColor: surfaceElevated.withValues(alpha: 0.5),
        labelStyle: TextStyle(color: text, fontWeight: FontWeight.w700, fontSize: 13.5),
        secondaryLabelStyle: TextStyle(color: onPrimary, fontWeight: FontWeight.w800, fontSize: 13.5),
        checkmarkColor: onPrimary,
        side: BorderSide(color: border, width: 1.5),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return onPrimary;
          return muted;
        }),
        trackColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return primary;
          return surfaceElevated;
        }),
        trackOutlineColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return primary;
          return border;
        }),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surface,
        indicatorColor: primary,
        iconTheme: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return IconThemeData(color: onPrimary);
          return IconThemeData(color: muted);
        }),
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return TextStyle(color: text, fontWeight: FontWeight.w800, fontSize: 12.5);
          }
          return TextStyle(color: muted, fontWeight: FontWeight.w600, fontSize: 12.5);
        }),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: border, width: 1.5),
        ),
      ),
      useMaterial3: true,
    );
  }
}
