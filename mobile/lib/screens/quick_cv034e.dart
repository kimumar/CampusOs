import 'academic_allowances_m24.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import '../services/auth_api.dart';
import '../services/academic_quota_m24.dart';
import '../services/account_scope.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';

bool cvPremium034e() {
  return AuthApi.freeLocalAccess && AuthApi.remoteFeatureEnabled('cv') && AuthApi.account?['email_verified'] == true;
}
class QuickCv034e extends StatefulWidget {
  const QuickCv034e({super.key});
  @override
  State<QuickCv034e> createState() => _QuickCv034eState();
}
class _QuickCv034eState extends State<QuickCv034e> {
  final fields = {for (final label in ['Full name', 'Target role', 'Contact', 'Education', 'Skills', 'Projects', 'Experience']) label: TextEditingController()};
  bool busy = false;
  bool compact = false;
  late final String owner = AccountScope.id;
  final int generation = AuthApi.sessionGeneration;
  bool get allowed => generation == AuthApi.sessionGeneration && cvPremium034e() && AuthApi.account?['id'].toString() == owner;
  Future<void> draft(String action) async {
    if (busy || !allowed) return;
    setState(() => busy = true);
    try {
      final box = await Hive.openBox<dynamic>('campus_cv_drafts_035');
      if (!mounted || !allowed) return;
      if (action == 'save') {
        await box.put(owner, {'fields': fields.map((k,v) => MapEntry(k,v.text)), 'compact': compact});
      } else if (action == 'load') {
        final raw = box.get(owner);
        if (raw is Map && raw['fields'] is Map) {
          final values = raw['fields'] as Map;
          for (final entry in fields.entries) { entry.value.text = (values[entry.key] ?? '').toString(); }
          compact = raw['compact'] == true;
        }
      } else { await box.delete(owner); }
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Local draft action completed.')));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not access local CV draft.')));
    } finally { if (mounted) setState(() => busy = false); }
  }
  @override
  void dispose() { for (final c in fields.values) { c.dispose(); } super.dispose(); }
  Future<void> export() async {
    if (busy || !allowed) return;
    if (fields['Full name']!.text.trim().isEmpty || fields['Target role']!.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Enter your name and target role.'))); return;
    }
    setState(() => busy = true);
    try {
      final data = fields.map((k,v) => MapEntry(k,v.text.trim()));
      final doc = pw.Document();
      doc.addPage(pw.MultiPage(pageFormat: PdfPageFormat.a4, margin: pw.EdgeInsets.all(compact ? 28 : 42), build: (_) => [
        pw.Text(data['Full name']!, style: pw.TextStyle(fontSize: compact ? 19 : 23, fontWeight: pw.FontWeight.bold)),
        pw.Text(data['Target role']!, style: const pw.TextStyle(fontSize: 14)),
        if (data['Contact']!.isNotEmpty) pw.Text(data['Contact']!),
        pw.SizedBox(height: 16),
        for (final key in ['Education', 'Skills', 'Projects', 'Experience'])
          if (data[key]!.isNotEmpty) ...[
            pw.Text(key.toUpperCase(), style: pw.TextStyle(fontSize: 12, fontWeight: pw.FontWeight.bold)),
            pw.Divider(),
            for (final line in data[key]!.split('\n')) pw.Paragraph(text: line),
            pw.SizedBox(height: compact ? 6 : 12),
          ],
      ]));
      final bytes = await doc.save();
      if (!mounted || !allowed) return;
      await AcademicQuotaM24.use('cv_export');
      if (!mounted || !allowed) return;
      await Printing.sharePdf(bytes: bytes, filename: 'CampusWalk-CV.pdf');
    } catch (error) {
      if (mounted) showAcademicAllowanceNotice(context,error);
    } finally { if (mounted) setState(() => busy = false); }
  }
  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'cv',builder:_buildContent);
  Widget _buildContent(BuildContext context) => Scaffold(appBar: AppBar(title: const Text('Quick CV'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Quick CV", steps: ["Enter your contact, education, skills and experience.", "Choose a layout and save a draft if needed.", "Export and share your CV PDF."])))), body: !allowed
    ? const Center(child: Text('Sign in to access your CV drafts.'))
    : ListView(padding: const EdgeInsets.all(16), children: [
const StudyHeroM08(title:'Present your strengths',subtitle:'Create a clear CV using your own education, skills and experience.',icon:Icons.description_outlined,eyebrow:'QUICK CV'),const SizedBox(height:12),
        const Text('Create a clean CV using your real skills and experience. Leave irrelevant sections blank. Save a local draft explicitly, or export without storing it.'),
        Wrap(spacing: 8, children: [
          ChoiceChip(label: const Text('Classic'), selected: !compact, onSelected: busy ? null : (_) => setState(() => compact = false)),
          ChoiceChip(label: const Text('Compact'), selected: compact, onSelected: busy ? null : (_) => setState(() => compact = true)),
          OutlinedButton(onPressed: busy ? null : () => draft('save'), child: const Text('Save draft')),
          OutlinedButton(onPressed: busy ? null : () => draft('load'), child: const Text('Load draft')),
          OutlinedButton(onPressed: busy ? null : () => draft('delete'), child: const Text('Delete saved draft')),
        ]),
        for (final entry in fields.entries) Padding(padding: const EdgeInsets.only(top: 12), child: TextField(controller: entry.value, maxLength: 1500, minLines: 1, maxLines: 5, decoration: InputDecoration(labelText: entry.key, border: const OutlineInputBorder()))),
        FilledButton.icon(onPressed: busy ? null : export, icon: const Icon(Icons.picture_as_pdf), label: const Text('Export and share PDF')),
      ]));
}
