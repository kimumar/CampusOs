import 'dart:async';
import 'package:flutter/widgets.dart';
import 'auth_api.dart';
import 'dashboard_sync_m16.dart';

/// Account-scoped, foreground-only policy invalidation. The token is not a
/// payment authorization. On failure never continue to display a current quote.
/// No polling while the route is covered, app is backgrounded or disposed.
class PolicyRefreshM09 with WidgetsBindingObserver {
  PolicyRefreshM09({required this.visible, required this.reload, required this.invalidate, this.onVerified});
  final bool Function() visible;
  final Future<bool> Function() reload;
  final VoidCallback invalidate;
  final VoidCallback? onVerified;
  final String? _account = AuthApi.account?['id']?.toString();
  final int _generation = AuthApi.sessionGeneration;
  Timer? _timer;
  String? _revision,_authorityFingerprint;
  bool _running = false;
  bool _disposed = false;
  bool _foreground = true;
  bool _invalid = false;
  final Stopwatch _pollClock = Stopwatch()..start();
  int _failures=0;
  int _retryAt=0;
  bool get isVerified => _same && _revision != null && !_invalid && AuthApi.onlineSessionVerified && _authorityFingerprint==AuthApi.remoteAccessFingerprint;

  bool get _same => !_disposed && _account != null &&
      _account == AuthApi.account?['id']?.toString() &&
      _generation == AuthApi.sessionGeneration;

  static Future<String> currentRevision() async {
    final account = AuthApi.account?['id']?.toString();
    final epoch = AuthApi.sessionGeneration;
    if (account == null) throw StateError('Account required');
    final response = await AuthApi.accountPolicyRevisionM09();
    final token = response['revision'];
    if (epoch != AuthApi.sessionGeneration || account != AuthApi.account?['id']?.toString() ||
        response['account_id']?.toString() != account || token is! String ||
        !RegExp(r'^[0-9a-f]{64}$').hasMatch(token)) {
      throw StateError('Policy revision could not be verified');
    }
    return token;
  }

  void start() {
    if (_disposed || _timer != null) return;
    WidgetsBinding.instance.addObserver(this);
    AuthApi.remotePolicyChanges.addListener(_authorityChanged);
    final lifecycle = WidgetsBinding.instance.lifecycleState;
    _foreground = lifecycle == null || lifecycle == AppLifecycleState.resumed;
    _timer = Timer.periodic(const Duration(seconds: 15), (_) => unawaited(check()));
    WidgetsBinding.instance.addPostFrameCallback((_) { unawaited(check()); });
  }

  void _authorityChanged(){if(_authorityFingerprint!=AuthApi.remoteAccessFingerprint || !AuthApi.onlineSessionVerified)_markInvalid();}

  void _markInvalid() {
    if (_disposed || _invalid) return;
    _invalid = true;
    invalidate();
  }

  Future<void> refreshOnReveal() async {
    _markInvalid();
    await check(force:true);
  }

  Future<void> check({bool force=false}) async {
    if (_disposed || !_foreground || _running || !visible()) return;
    if (!_same) { _markInvalid(); return; }
    if(!force && _pollClock.elapsedMilliseconds < _retryAt)return;
    _running = true;
    try {
      final token = await currentRevision();
      if (!_same || !_foreground || !visible()) return;
      _failures=0;_retryAt=0;
      DashboardSyncM16.observePolicyRevision(token);
      if (_revision != token || _invalid) {
        // Invalidate before replacing the visible financial snapshot.
        _markInvalid();
        if (await reload() && _same && !_disposed) {
          if (await currentRevision() != token) {
            _invalid=false; _markInvalid(); return;
          }
          if (!_same || _disposed) return;
          _revision = token;
          _authorityFingerprint=AuthApi.remoteAccessFingerprint;
          _invalid = false;
          onVerified?.call();
        } else {
          _invalid=false; _markInvalid();
        }
      }
    } catch (_) {
      _failures=(_failures+1).clamp(1,3).toInt();
      _retryAt=_pollClock.elapsedMilliseconds+15000*(1<<(_failures-1));
      if (!_disposed && visible()) {
        DashboardSyncM16.observePolicyRevision(null);
        // A reload may have populated data before the final revision check failed.
        _invalid=false; _markInvalid();
      }
    } finally { _running = false; }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _foreground = state == AppLifecycleState.resumed;
    if (_foreground) { unawaited(check(force:true)); }
  }

  void dispose() {
    _disposed = true;
    _timer?.cancel();
    AuthApi.remotePolicyChanges.removeListener(_authorityChanged);
    WidgetsBinding.instance.removeObserver(this);
  }
}

/// A stale confirmation must be reviewed again. No automatic mutation or retry.
class PolicyConfirmationM09 extends StatefulWidget {
  const PolicyConfirmationM09({super.key, required this.revision, required this.child,
    required this.staleChild, this.onChanged, this.canInvalidate, this.readRevision});
  final String revision;
  final Widget child;
  final Widget staleChild;
  final VoidCallback? onChanged;
  final bool Function()? canInvalidate;
  final Future<String> Function()? readRevision;
  @override State<PolicyConfirmationM09> createState() => _PolicyConfirmationM09State();
}
class _PolicyConfirmationM09State extends State<PolicyConfirmationM09> with WidgetsBindingObserver {
  Timer? _timer;
  bool _stale = false;
  bool _checking = false;
  bool _foreground = true;
  final int _epoch = AuthApi.sessionGeneration;
  @override void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _timer = Timer.periodic(const Duration(seconds: 15), (_) => unawaited(_check()));
    final lifecycle=WidgetsBinding.instance.lifecycleState;
    _foreground=lifecycle==null||lifecycle==AppLifecycleState.resumed;
    WidgetsBinding.instance.addPostFrameCallback((_) { unawaited(_check()); });
  }
  Future<void> _check() async {
    if (_checking || _stale || !_foreground || !mounted || widget.canInvalidate?.call()==false) return;
    _checking = true;
    bool valid = false;
    bool changed = false;
    try {
      final token=await (widget.readRevision ?? PolicyRefreshM09.currentRevision)();
      valid = _epoch == AuthApi.sessionGeneration && token==widget.revision;
      changed = _epoch == AuthApi.sessionGeneration && token!=widget.revision;
    } catch (_) { /* Stale. */ }
    if (mounted && !valid && widget.canInvalidate?.call()!=false) {
      setState(() => _stale = true);
      if (changed) widget.onChanged?.call();
    }
    _checking = false;
  }
  @override void didChangeAppLifecycleState(AppLifecycleState state) {
    _foreground = state == AppLifecycleState.resumed;
    if (_foreground) unawaited(_check());
  }
  @override void dispose() {
    _timer?.cancel(); WidgetsBinding.instance.removeObserver(this); super.dispose();
  }
  @override Widget build(BuildContext context) => _stale ? widget.staleChild : widget.child;
}
