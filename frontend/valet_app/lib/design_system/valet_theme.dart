import 'package:flutter/material.dart';

/// ValetIQ Crew Design Tokens & High-Contrast Field Themes (Daylight & Nighttime).
class ValetPalette {
  // Nighttime High-Contrast
  static const Color nightCanvas = Color(0xFF000000);
  static const Color nightSurface = Color(0xFF111114);
  static const Color nightBorder = Color(0xFF27272A);
  static const Color nightText = Color(0xFFFFFFFF);
  static const Color nightMuted = Color(0xFFA1A1AA);
  static const Color nightPrimary = Color(0xFF22C55E);
  static const Color nightOnPrimary = Color(0xFF052E16);
  static const Color nightPriority = Color(0xFFFCD34D);

  // Outdoor Daylight High-Contrast
  static const Color dayCanvas = Color(0xFFFFFFFF);
  static const Color daySurface = Color(0xFFF4F4F5);
  static const Color dayBorder = Color(0xFF18181B);
  static const Color dayText = Color(0xFF09090B);
  static const Color dayMuted = Color(0xFF3F3F46);
  static const Color dayPrimary = Color(0xFF15803D);
  static const Color dayOnPrimary = Color(0xFFFFFFFF);
  static const Color dayPriority = Color(0xFF92400E);

  // Semantic
  static const Color danger = Color(0xFFEF4444);
  static const Color warning = Color(0xFFF59E0B);
}

class ValetTypography {
  static const TextStyle plate = TextStyle(
    fontSize: 28,
    fontWeight: FontWeight.w900,
    letterSpacing: 0.6,
    fontFeatures: [FontFeature.tabularFigures()],
  );

  static const TextStyle priorityLabel = TextStyle(
    fontSize: 11.5,
    fontWeight: FontWeight.w800,
    letterSpacing: 0.9,
  );

  static const TextStyle guidance = TextStyle(
    fontSize: 14.5,
    fontWeight: FontWeight.w600,
  );
}

class ValetTheme {
  static ThemeData nighttimeTheme() {
    return ThemeData(
      brightness: Brightness.dark,
      scaffoldBackgroundColor: ValetPalette.nightCanvas,
      colorScheme: const ColorScheme.dark(
        primary: ValetPalette.nightPrimary,
        onPrimary: ValetPalette.nightOnPrimary,
        surface: ValetPalette.nightSurface,
        onSurface: ValetPalette.nightText,
        error: ValetPalette.danger,
      ),
      cardTheme: CardThemeData(
        color: ValetPalette.nightSurface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: ValetPalette.nightBorder, width: 2),
        ),
      ),
      useMaterial3: true,
    );
  }

  static ThemeData daylightTheme() {
    return ThemeData(
      brightness: Brightness.light,
      scaffoldBackgroundColor: ValetPalette.dayCanvas,
      colorScheme: const ColorScheme.light(
        primary: ValetPalette.dayPrimary,
        onPrimary: ValetPalette.dayOnPrimary,
        surface: ValetPalette.daySurface,
        onSurface: ValetPalette.dayText,
        error: ValetPalette.danger,
      ),
      cardTheme: CardThemeData(
        color: ValetPalette.daySurface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: ValetPalette.dayBorder, width: 2),
        ),
      ),
      useMaterial3: true,
    );
  }
}
