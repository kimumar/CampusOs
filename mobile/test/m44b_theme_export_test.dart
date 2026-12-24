import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/core/app_theme.dart';

// Build-time export only; no device or server computation. Run with
// CW_THEME_EXPORT=/absolute/path/to/auth_theme_resolved_r250.css flutter test test/m44b_theme_export_test.dart
String hex(Color color)=>'#${(color.toARGB32() & 0xffffff).toRadixString(16).padLeft(6,'0')}';
void main(){
  testWidgets('export the actual auth-derived scheme, not guessed colors',(tester) async {
    final css=StringBuffer('/* Generated from CampusTheme.authGradient. */\n');
    for(final entry in {'light':CampusTheme.light,'dark':CampusTheme.dark,'night':CampusTheme.nightComfort}.entries){
      late LinearGradient gradient;
      await tester.pumpWidget(MaterialApp(theme:entry.value,home:Builder(builder:(context){gradient=CampusTheme.authGradient(context);return const SizedBox();})));
      expect(gradient.begin,Alignment.topLeft);expect(gradient.end,Alignment.bottomRight);expect(gradient.stops,[0,.53,1]);
      final variables='--auth-start:${hex(gradient.colors[0])};--panel:${hex(gradient.colors[1])};--auth-end:${hex(gradient.colors[2])}';
      css.writeln(':root[data-theme=${entry.key}]{$variables}');
      if(entry.key=='light')css.writeln(':root:not([data-theme]),:root[data-theme=system]{$variables}');
      if(entry.key=='dark')css.writeln('@media(prefers-color-scheme:dark){:root:not([data-theme]),:root[data-theme=system]{$variables}}');
    }
    css.writeln('body{background:linear-gradient(to bottom right,var(--auth-start) 0%,var(--panel) 53%,var(--auth-end) 100%);background-attachment:fixed}');
    final path=Platform.environment['CW_THEME_EXPORT'];if(path!=null&&path.isNotEmpty)File(path).writeAsStringSync(css.toString());
  });
}
