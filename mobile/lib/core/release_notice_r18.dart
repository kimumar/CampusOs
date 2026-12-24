import 'dart:async';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../services/auth_api.dart';

/// An advisory only: never replaces the navigator, login or Trust recovery.
class ReleaseNotice extends StatefulWidget {
  const ReleaseNotice({super.key, required this.child});
  final Widget child;
  static const listing = 'https://play.google.com/store/apps/details?id=com.example.campusos_mobile';
  static String? notice(Map<String, dynamic> data, int build) {
    final lo = data['minimum_build'], hi = data['recommended_build'];
    if (lo is! int || hi is! int || lo < 0 || hi < lo || hi > 2100000000 || build < 0 || data['update_url'] != listing) return null;
    final expected = build < lo ? 'required' : build < hi ? 'recommended' : 'current';
    return data['update_state'] == expected && expected != 'current' ? expected : null;
  }
  @override State<ReleaseNotice> createState() => _ReleaseNoticeState();
}
class _ReleaseNoticeState extends State<ReleaseNotice> with WidgetsBindingObserver {
  String? _notice;
  bool get _pendingLegal => AuthApi.onlineSessionVerified && AuthApi.account?['pending_legal_acknowledgements'] is List && (AuthApi.account!['pending_legal_acknowledgements'] as List).isNotEmpty;
  bool _busy = false;
  Timer? _timer;
  @override void initState() {
    super.initState(); WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) { if (mounted) _refresh(); });
    _timer = Timer.periodic(const Duration(minutes: 5), (_) {
      if (WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed) _refresh();
    });
  }
  @override void didChangeAppLifecycleState(AppLifecycleState state) { if (state == AppLifecycleState.resumed) _refresh(); }
  Future<void> _refresh() async {
    if (_busy || !mounted) return;
    _busy = true;
    try {
      final value = ReleaseNotice.notice(await AuthApi.releaseStatus(advisory: true), AuthApi.buildNumber);
      if (mounted) setState(() => _notice = value);
    } catch (_) { if (mounted) setState(() => _notice = null); }
    finally { _busy = false; }
  }
  @override void dispose() { _timer?.cancel(); WidgetsBinding.instance.removeObserver(this); super.dispose(); }
  @override Widget build(BuildContext context) {
    // Keep the navigator mounted with a stable widget tree across notice changes.
    return Column(children: [
      _notice == null ? const SizedBox.shrink() : Material(color: Theme.of(context).colorScheme.secondaryContainer,
        child: SafeArea(bottom: false, child: Padding(padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Row(children: [Expanded(child: Text(_notice == 'required' ? 'Update required for selected online edits. Your account and recovery remain available.' : 'A Campus Walk update is available.')),
            TextButton(onPressed: () async { try { await launchUrl(Uri.parse(ReleaseNotice.listing), mode: LaunchMode.externalApplication); } catch (_) {} }, child: const Text('Update'))])))),
      if(_pendingLegal) Material(color:Theme.of(context).colorScheme.secondaryContainer,child:const SafeArea(bottom:false,child:Padding(padding:EdgeInsets.all(8),child:Text('New published policies require review. Open Profile → Privacy and rights → Published policies to acknowledge the current versions.')))),
      Expanded(child: widget.child),
    ]);
  }
}
