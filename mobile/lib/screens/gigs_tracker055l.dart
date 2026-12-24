import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';

class GigsTracker055l extends StatefulWidget {
  const GigsTracker055l({super.key});
  @override
  State<GigsTracker055l> createState() => _GigsTracker055lState();
}
class _GigsTracker055lState extends State<GigsTracker055l> {
  final _epoch = AuthApi.sessionGeneration;
  final _owner = AuthApi.account?['id'];
  bool get _allowed => _owner != null && _owner == AuthApi.account?['id'] && _epoch == AuthApi.sessionGeneration && AuthApi.canOpenPaidOnline;
  final List<dynamic> _rows = [];
  int? _next;
  bool _busy = false;
  String? _error;
  static const _stages = ['preparing','applied','interview','offer','closed'];
  @override
  void initState() { super.initState(); _load(); }
  Future<void> _load({bool more = false}) async {
    if (_busy || !_allowed) { return; }
    setState(() { _busy = true; _error = null; });
    try {
      final data = await AuthApi.gigs('applications/${more && _next != null ? '?before=$_next' : ''}');
      if (!mounted || !_allowed) { return; }
      setState(() {
        if (!more) { _rows.clear(); }
        _rows.addAll(data['results'] as List? ?? []);
        _next = data['next_before'] as int?;
      });
    } catch (_) {
      if (mounted && _allowed) { setState(() { _rows.clear(); _next = null; _error = 'Could not verify your application list. Retry online.'; }); }
    } finally {
      if (mounted) { setState(() => _busy = false); }
    }
  }
  Future<void> _change(dynamic row, String stage) async {
    if (_busy || !_allowed) { return; }
    setState(() => _busy = true);
    try {
      await AuthApi.gigs('jobs/${row['id']}/application/', method: 'POST', data: {'status': stage});
      if (mounted && _allowed) { setState(() { row['status'] = stage; }); }
    } catch (_) {
      if (mounted && _allowed) { ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not save status. Retry online.'))); }
    } finally {
      if (mounted) { setState(() => _busy = false); }
    }
  }
  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'gigs',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if (!_allowed) { return const Scaffold(body: Center(child: Text('Verified paid or complimentary access required.'))); }
    return Scaffold(appBar: AppBar(title: const Text('My applications'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "My applications", steps: ["Review your tracked applications.", "Use the menu beside a listing to update its status.", "Pull to refresh or load more results."])))), body: RefreshIndicator(onRefresh: () => _load(), child: ListView(padding: const EdgeInsets.all(16), children: [
const StudyHeroM08(title:'Keep your career journey organized',subtitle:'Track applications and update your own progress.',icon:Icons.work_outline,eyebrow:'MY APPLICATIONS'),const SizedBox(height:12),
      const Text('Private, self-reported progress. Campus Walk does not submit applications.'),
      if (_error != null) ...[Text(_error!), TextButton(onPressed: _busy ? null : () => _load(), child: const Text('Retry'))],
      if (_busy) const LinearProgressIndicator(),
      if (!_busy && _rows.isEmpty && _error == null) const Text('No tracked applications yet.'),
      for (final row in _rows) Card(child: ListTile(title: Text('${row['title']}'), subtitle: Text('${row['employer']} • ${row['status']}'), trailing: PopupMenuButton<String>(enabled: !_busy, onSelected: (stage) => _change(row, stage), itemBuilder: (_) => _stages.map((s) => PopupMenuItem(value: s, child: Text(s))).toList()))),
      if (_next != null) OutlinedButton(onPressed: _busy ? null : () => _load(more: true), child: const Text('Load more')),
    ])));
  }
}
