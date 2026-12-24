import 'package:flutter/material.dart';

class CampusTheme {
  CampusTheme._();

  static const Color violet = Color(0xFF673AB7);
  static const Color ink = Color(0xFF251044);
  static const Color ivory = Color(0xFFFBF7ED);

  static const double bodySize = 16;
  static const double secondarySize = 14;
  static const double sectionTitleSize = 22;
  static const double headingSize = 32;
  static const double minimumTouchSize = 48;
  static const Duration motionFast = Duration(milliseconds: 160);
  static const Duration motionStandard = Duration(milliseconds: 220);
  static const double cardRadius = 22;
  static Duration motion(BuildContext context, [Duration duration = motionStandard]) =>
      MediaQuery.disableAnimationsOf(context) || MediaQuery.accessibleNavigationOf(context)
          ? Duration.zero : duration;

  static const Color gold = Color(0xFFD4AF37);
  static const Color champagne = Color(0xFFF5DF9A);
  static const Color royal = Color(0xFF251044);

  // Shared authentication-derived backdrop; keep theme surfaces opaque.
  static LinearGradient authGradient(BuildContext context) {
    final colors=Theme.of(context).colorScheme;
    return LinearGradient(begin:Alignment.topLeft,end:Alignment.bottomRight,
      colors:[colors.primaryContainer,colors.surface,colors.tertiaryContainer],stops:const [0,.53,1]);
  }
  static Widget backdrop(BuildContext context, Widget child) => DecoratedBox(
    decoration:BoxDecoration(gradient:authGradient(context)),child:child);

  static ThemeData get light => _build(
        brightness: Brightness.light,
        background: ivory,
        surface: const Color(0xFFFFFCF7),
        text: ink,
        secondaryText: const Color(0xFF666477),
        accent: violet,
      );

  static ThemeData get dark => _build(
        brightness: Brightness.dark,
        background: const Color(0xFF20152E),
        surface: const Color(0xFF30223F),
        text: const Color(0xFFF7F4FF),
        secondaryText: const Color(0xFFBBB5D0),
        accent: const Color(0xFFF5DF9A),
      );

  static ThemeData get nightComfort => _build(
        brightness: Brightness.dark,
        background: const Color(0xFF251D2D),
        surface: const Color(0xFF362A3A),
        text: const Color(0xFFF0E8E2),
        secondaryText: const Color(0xFFD1C6CF),
        accent: const Color(0xFFE2C68B),
      );

  static ThemeData _build({
    required Brightness brightness,
    required Color background,
    required Color surface,
    required Color text,
    required Color secondaryText,
    required Color accent,
  }) {
    final dark = brightness == Brightness.dark;

    final colorScheme = ColorScheme.fromSeed(
      seedColor: accent,
      brightness: brightness,
    ).copyWith(
      primary: accent,
      onPrimary: dark
          ? const Color(0xFF171422)
          : Colors.white,
      surface: surface,
      onSurface: text,
      onSurfaceVariant: secondaryText,
    );

    final textTheme = TextTheme(
      headlineLarge: TextStyle(
        fontSize: headingSize,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.8,
        color: text,
      ),
      headlineMedium: TextStyle(
        fontSize: 26,
        fontWeight: FontWeight.w800,
        color: text,
      ),
      titleLarge: TextStyle(
        fontSize: sectionTitleSize,
        fontWeight: FontWeight.w800,
        color: text,
      ),
      titleMedium: TextStyle(
        fontSize: 17,
        fontWeight: FontWeight.w700,
        color: text,
      ),
      bodyLarge: TextStyle(
        fontSize: bodySize,
        height: 1.5,
        color: text,
      ),
      bodyMedium: TextStyle(
        fontSize: secondarySize,
        height: 1.45,
        color: text,
      ),
      bodySmall: TextStyle(
        fontSize: 13,
        height: 1.4,
        color: secondaryText,
      ),
      labelLarge: TextStyle(
        fontSize: 15,
        fontWeight: FontWeight.w700,
        color: text,
      ),
      labelMedium: TextStyle(
        fontSize: 13,
        fontWeight: FontWeight.w600,
        color: secondaryText,
      ),
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: Colors.transparent,
      canvasColor: background,
      textTheme: textTheme,
      visualDensity: VisualDensity.standard,
      materialTapTargetSize: MaterialTapTargetSize.padded,

      appBarTheme: AppBarTheme(
        backgroundColor: Colors.transparent,
        surfaceTintColor: Colors.transparent,
        foregroundColor: text,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: textTheme.titleLarge,
      ),

      cardTheme: CardThemeData(
        color: surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(cardRadius),
          side: BorderSide(color: const Color(0xFFD4AF37).withValues(alpha: dark ? .22 : .32)),
        ),
      ),

      iconTheme: IconThemeData(
        color: accent,
        size: 24,
      ),

      dividerColor:
          secondaryText.withValues(alpha: 0.22),

      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: accent,
          foregroundColor: colorScheme.onPrimary,
          minimumSize: const Size(
            minimumTouchSize,
            minimumTouchSize,
          ),
          textStyle: const TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w800,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(15),
          ),
        ),
      ),

      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: accent,
          minimumSize: const Size(
            minimumTouchSize,
            minimumTouchSize,
          ),
          textStyle: const TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w700,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(15),
          ),
        ),
      ),

      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: surface,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 17,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(15),
          borderSide: BorderSide.none,
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(15),
          borderSide: BorderSide(color: secondaryText.withValues(alpha: .22)),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(15),
          borderSide: BorderSide(color: accent, width: 2),
        ),
        hintStyle: TextStyle(
          color: secondaryText,
          fontSize: 15,
        ),
      ),

      dialogTheme: DialogThemeData(
        backgroundColor: surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: surface, modalBackgroundColor: surface,
        surfaceTintColor: Colors.transparent,
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
      ),
      listTileTheme: ListTileThemeData(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        iconColor: accent,
      ),
      checkboxTheme: CheckboxThemeData(
        side: BorderSide(
          color: secondaryText,
          width: 1.6,
        ),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(5),
        ),
      ),

      progressIndicatorTheme: ProgressIndicatorThemeData(
        color: accent,
        linearTrackColor: accent.withValues(alpha: .13),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surface,
        indicatorColor:
            accent.withValues(alpha: 0.18),
        height: 68,
        labelBehavior:
            NavigationDestinationLabelBehavior.alwaysShow,
        labelTextStyle: WidgetStatePropertyAll(
          TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w700,
            color: text,
          ),
        ),
        iconTheme: WidgetStatePropertyAll(
          IconThemeData(
            color: accent,
            size: 25,
          ),
        ),
      ),

      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor:
            dark ? const Color(0xFF464151) : ink,
        contentTextStyle: const TextStyle(
          color: Colors.white,
          fontSize: 14,
        ),
      ),
    );
  }
}