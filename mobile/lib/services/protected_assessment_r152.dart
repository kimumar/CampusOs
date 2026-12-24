import 'dart:math';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Android screenshot mitigation only. Never asserts that a second device is blocked.
class ProtectedAssessmentR152 {
  static String newLease() { final r=Random.secure();return List.generate(16,(_)=>r.nextInt(256).toRadixString(16).padLeft(2,'0')).join(); }
  static const _channel = MethodChannel('campuswalk/protected-assessment');
  static bool get supported => !kIsWeb && defaultTargetPlatform == TargetPlatform.android;
  static Future<bool> acquire(String lease) async {
    if (!supported) return false;
    try { return await _channel.invokeMethod<bool>('acquire', {'lease':lease}) == true; }
    on PlatformException { return false; }
    on MissingPluginException { return false; }
  }
  static Future<void> release(String lease) async {
    if (!supported) return;
    try { await _channel.invokeMethod<bool>('release', {'lease':lease}); }
    on PlatformException { /* Leave protected rather than claim release. */ }
    on MissingPluginException { }
  }
}
