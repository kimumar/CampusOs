import 'dart:async';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'auth_api.dart';
import 'local_inbox053.dart';

/// Explicit opt-in. Generic notifications never contain academic scopes.
class CampusPush054 {
  static const project = String.fromEnvironment('CW_FCM_PROJECT_ID');
  static const apiKey = String.fromEnvironment('CW_FCM_API_KEY');
  static const sender = String.fromEnvironment('CW_FCM_SENDER_ID');
  static const androidApp = String.fromEnvironment('CW_FCM_ANDROID_APP_ID');
  static const iosApp = String.fromEnvironment('CW_FCM_IOS_APP_ID');
  static const iosBundle = String.fromEnvironment('CW_FCM_IOS_BUNDLE_ID');
  static StreamSubscription<String>? _registered;
  static StreamSubscription<String>? _unregistered;
  static StreamSubscription<RemoteMessage>? _messages;
  static String? _account;
  static String? _fid;
  static Future<void> _operations = Future<void>.value();
  static Future<void> _events = Future<void>.value();
  static bool get available => !kIsWeb && project.isNotEmpty &&
      apiKey.isNotEmpty && sender.isNotEmpty &&
      ((defaultTargetPlatform == TargetPlatform.android && androidApp.isNotEmpty) ||
       (defaultTargetPlatform == TargetPlatform.iOS && iosApp.isNotEmpty && iosBundle.isNotEmpty));
  static bool _same(String account) => _account == account &&
      AuthApi.account?['id']?.toString() == account;

  // Serialize enable/disable, including logout. A failed operation must not poison the queue.
  static Future<void> _serialize(Future<void> Function() action) {
    final next = _operations.then((_) => action());
    _operations = next.then<void>((_) {}, onError: (Object e, StackTrace s) {});
    return next;
  }
  static Future<void> enable() => _serialize(_enable);
  static Future<void> disable() => _serialize(_disable);

  static Future<void> _enable() async {
    if (!available) { throw StateError('Remote notifications are not configured'); }
    final account = AuthApi.account?['id']?.toString();
    if (account == null) { throw StateError('Sign in first'); }
    await _disable();
    if (Firebase.apps.isEmpty) {
      await Firebase.initializeApp(options: FirebaseOptions(
        apiKey: apiKey, appId: defaultTargetPlatform == TargetPlatform.iOS ? iosApp : androidApp,
        messagingSenderId: sender, projectId: project,
        iosBundleId: defaultTargetPlatform == TargetPlatform.iOS ? iosBundle : null));
    }
    final messaging = FirebaseMessaging.instance;
    await messaging.setAutoInitEnabled(false);
    final permission = await messaging.requestPermission();
    if (permission.authorizationStatus == AuthorizationStatus.denied ||
        permission.authorizationStatus == AuthorizationStatus.notDetermined) {
      throw StateError('Notification permission denied');
    }
    if (AuthApi.account?['id']?.toString() != account) { throw StateError('Account changed'); }
    _account = account;
    final first = Completer<void>();
    // Subscribe before register: FID is emitted asynchronously, not returned by register().
    _registered = messaging.onRegistered.listen((fid) {
      _events = _events.then((_) async {
        try {
          if (!_same(account)) { throw StateError('Account changed'); }
          await AuthApi.cwic('push/registration/', method: 'POST', data: {'fid': fid});
          if (!_same(account)) { throw StateError('Account changed'); }
          _fid = fid;
          if (!first.isCompleted) { first.complete(); }
        } catch (e, s) {
          if (!first.isCompleted) { first.completeError(e, s); }
        }
      });
    }, onError: (Object e, StackTrace s) {
      if (!first.isCompleted) { first.completeError(e, s); }
    });
    _unregistered = messaging.onUnregistered.listen((fid) {
      _events = _events.then((_) async {
        if (_same(account) && _fid == fid) {
          _fid = null;
          try { await AuthApi.cwic('push/registration/', method: 'DELETE'); }
          catch (_) { /* Session expiry and invalid-FID handling provide recovery. */ }
        }
      });
    }, onError: (Object e, StackTrace s) {});
    try {
      await Future.wait<void>([first.future, messaging.register()], eagerError: true)
          .timeout(const Duration(seconds: 45));
      if (!_same(account)) { throw StateError('Account changed'); }
      _messages = FirebaseMessaging.onMessage.listen((msg) async {
        if (_same(account) && msg.data['action'] == 'refresh_inbox') {
          try { await LocalInbox053.refresh(); }
          catch (_) { /* Authorized inbox can recover on demand. */ }
        }
      });
    } catch (_) {
      await _disable();
      rethrow;
    }
  }

  static Future<void> _disable() async {
    final account = _account;
    _account = null;
    _fid = null;
    await _registered?.cancel();
    await _unregistered?.cancel();
    await _messages?.cancel();
    _registered = null;
    _unregistered = null;
    _messages = null;
    await _events;
    if (account != null && account == AuthApi.account?['id']?.toString()) {
      try { await AuthApi.cwic('push/registration/', method: 'DELETE'); }
      catch (_) { /* Session revocation and invalid-FID handling provide recovery. */ }
    }
    if (available && Firebase.apps.isNotEmpty) {
      try {
        await FirebaseMessaging.instance.setAutoInitEnabled(false);
        await FirebaseMessaging.instance.unregister().timeout(const Duration(seconds: 15));
      } catch (_) { /* Generic notifications contain no private academic information. */ }
    }
  }
}
