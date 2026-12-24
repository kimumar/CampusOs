import '../widgets/campus_feedback056.dart';
import '../widgets/study_visual_m08.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';

/// Recovery UI for an online feature. No protected child mounts until the
/// existing account authority confirms the session and that feature's rights.
class OnlineFeature056 extends StatefulWidget {
  const OnlineFeature056({super.key, required this.allowed, required this.lockedMessage, required this.builder, this.promotion});
  final bool Function() allowed;
  final String lockedMessage;
  final WidgetBuilder builder;
  final WidgetBuilder? promotion;
  @override State<OnlineFeature056> createState() => _OnlineFeature056State();
}
class _OnlineFeature056State extends State<OnlineFeature056> {
  final _generation = AuthApi.sessionGeneration;
  final _accountId = AuthApi.account?['id']?.toString();
  bool _busy = false;
  String? _error;
  bool get _sameAccount => _generation==AuthApi.sessionGeneration && _accountId != null && _accountId == AuthApi.account?['id']?.toString();
  @override void initState() {
    super.initState();
    if (_sameAccount && !AuthApi.onlineSessionVerified) _verify();
  }
  Future<void> _verify() async {
    if (_busy || !_sameAccount) return;
    setState(() { _busy = true; _error = null; });
    try { await AuthApi.loadMe(); }
    catch (error) { if (mounted) setState(() => _error = AuthApi.verificationMessage(error)); }
    finally { if (mounted) setState(() => _busy = false); }
  }
  @override Widget build(BuildContext context) => ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_buildContent(context));
  Widget _buildContent(BuildContext context) {
    if (_sameAccount && !_busy && AuthApi.onlineSessionVerified && widget.allowed()) {
      return KeyedSubtree(key:ValueKey(AuthApi.remoteAccessFingerprint),child:widget.builder(context));
    }
    if (_sameAccount && !_busy && AuthApi.freeLocalAccess && !AuthApi.currentPremiumAccess && widget.promotion!=null) {
      return widget.promotion!(context);
    }
    final message = !_sameAccount ? 'Sign in again to use this feature.' : _busy ? 'Verifying your account…' :
      _error ?? (!AuthApi.onlineSessionVerified ? 'Connect to Campus Walk and retry account verification.' :
        AuthApi.account?['email_verified'] != true ? 'Verify your email before using this feature.' : widget.lockedMessage);
    return Center(child: SingleChildScrollView(padding: const EdgeInsets.all(24), child: Column(
      mainAxisSize: MainAxisSize.min, children: [
        if (_busy) const CampusLoading056(label: 'Verifying your account…') else StudyHeroM08(title:'Reconnect when you are ready',subtitle:message,icon:Icons.wifi_find,eyebrow:'ONLINE SERVICE'),
        if (_sameAccount && !_busy) ...[
          const SizedBox(height: 12), OutlinedButton(onPressed: _verify, child: const Text('Retry verification')),
        ],
      ],
    )));
  }
}
