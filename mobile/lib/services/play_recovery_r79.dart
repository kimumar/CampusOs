import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:in_app_purchase/in_app_purchase.dart';
import 'auth_api.dart';

/// One store subscription for the entire app. Never grant access or acknowledge
/// locally; AuthApi's verified server response and session fence are authoritative.
class PlayRecoveryR79 with WidgetsBindingObserver {
  PlayRecoveryR79._();
  static final instance = PlayRecoveryR79._();
  static bool get enabled => !kIsWeb && defaultTargetPlatform == TargetPlatform.android &&
      ((kDebugMode && const bool.fromEnvironment('CW_GOOGLE_LICENSE_TEST')) ||
       (!kDebugMode && const bool.fromEnvironment('CW_GOOGLE_LIVE_BILLING')));
  final updates = ValueNotifier<int>(0);
  StreamSubscription<List<PurchaseDetails>>? _listener;
  Future<void> _serial = Future<void>.value();
  final _clock = Stopwatch()..start();
  int? _lastRestore;
  int? _epoch;
  String? _account;
  String? message;
  bool pending = false;
  bool _restoring = false;

  bool _same(int epoch, String id) => AuthApi.sessionGeneration == epoch &&
      AuthApi.account?['id']?.toString() == id && AuthApi.onlineSessionVerified;
  void _publish(int epoch, String id, String text, {required bool isPending}) {
    if (!_same(epoch,id)) return;
    _epoch=epoch; _account=id; message=text; pending=isPending; updates.value++;
  }
  bool get current => _epoch == AuthApi.sessionGeneration && _account != null &&
      _account == AuthApi.account?['id']?.toString();
  void start() {
    if (!enabled || _listener != null) return;
    WidgetsBinding.instance.addObserver(this);
    _listener=InAppPurchase.instance.purchaseStream.listen(_enqueue,onError:(Object _) {
      final id=AuthApi.account?['id']?.toString();
      if(id!=null) _publish(AuthApi.sessionGeneration,id,'Store update unavailable. Restore purchases when connected.',isPending:false);
    });
  }
  void _enqueue(List<PurchaseDetails> rows) {
    final epoch=AuthApi.sessionGeneration, id=AuthApi.account?['id']?.toString();
    // When signed out or offline do not attach tokens to an account. Resume will
    // query the store again for the currently authenticated account.
    if(id==null || !_same(epoch,id)) return;
    _serial=_serial.then((_) async {
      if(!_same(epoch,id)) return;
      try {
        final config=await AuthApi.playBillingStatusM01();
        if(!_same(epoch,id) || config['enabled']!=true || config['sandbox']!=kDebugMode) return;
        for(final row in rows) {
          if(!_same(epoch,id)) return;
          if(row.productID!=config['product']) continue;
          final waiting=row.status==PurchaseStatus.pending;
          if(waiting) _publish(epoch,id,'Purchase pending. Do not purchase again.',isPending:true);
          if(waiting && kDebugMode) continue;
          if(waiting || row.status==PurchaseStatus.purchased || row.status==PurchaseStatus.restored) {
            final token=row.verificationData.serverVerificationData;
            if(token.isEmpty) continue;
            try {
              final result=await AuthApi.playVerifyM01(token);
              if(!_same(epoch,id)) return;
              if(waiting) continue;
              if(result['verified']==true && result['sandbox']==kDebugMode && result['acknowledged']==true) {
                _publish(epoch,id,kDebugMode?'Test purchase verified. No real subscription or cash reward was granted.':'Purchase verified. Refresh your Campus Walk access status.',isPending:false);
                // Account refresh is not entitlement creation; it reads the server.
                try { await AuthApi.loadMe(); } catch (_) {/* existing session handling */}
              } else {
                _publish(epoch,id,'Purchase recorded for review. Restore purchases later.',isPending:false);
              }
            } catch (_) {
              _publish(epoch,id,'Verification unavailable. Restore purchases; do not pay again.',isPending:waiting);
            }
          } else {
            _publish(epoch,id,'Purchase not completed. Check Google Play purchase history before trying again.',isPending:false);
          }
        }
      } catch (_) {
        _publish(epoch,id,'Google Play verification unavailable. Restore purchases later.',isPending:false);
      }
    });
  }
  Future<void> recover({bool manual=false}) async {
    if(!enabled) return;
    final epoch=AuthApi.sessionGeneration, id=AuthApi.account?['id']?.toString();
    if(id==null || !_same(epoch,id) || _restoring) return;
    if(_epoch!=epoch || _account!=id) { _lastRestore=null; message=null; pending=false; _epoch=epoch; _account=id; }
    if(!manual && _lastRestore!=null && _clock.elapsedMilliseconds-_lastRestore!<60000) return;
    _restoring=true;
    try {
      final config=await AuthApi.playBillingStatusM01();
      if(!_same(epoch,id) || config['enabled']!=true || config['sandbox']!=kDebugMode) return;
      if(!await InAppPurchase.instance.isAvailable() || !_same(epoch,id)) return;
      final binding=config['account_binding'];
      if(binding is! String || binding.isEmpty || !_same(epoch,id))return;
      await InAppPurchase.instance.restorePurchases(applicationUserName:binding);
      if(_same(epoch,id))_lastRestore=_clock.elapsedMilliseconds;
    } catch (_) {
      if(manual) _publish(epoch,id,'Restore unavailable. Try again when connected.',isPending:pending);
    } finally { _restoring=false; }
  }
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if(state==AppLifecycleState.resumed) unawaited(recover());
  }
  void stop() {
    WidgetsBinding.instance.removeObserver(this);
    unawaited(_listener?.cancel()); _listener=null;
  }
}
