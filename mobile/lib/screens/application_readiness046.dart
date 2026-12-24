import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import '../services/account_scope.dart';
import '../services/auth_api.dart';
import '../services/skill_match046.dart';

class ApplicationReadiness046 extends StatefulWidget {
  const ApplicationReadiness046({super.key, required this.job});
  final Map<String, dynamic> job;
  @override State<ApplicationReadiness046> createState() => _ApplicationReadiness046State();
}
class _ApplicationReadiness046State extends State<ApplicationReadiness046> {
  static const stages = ['Exploring', 'Preparing', 'Applied', 'Interview', 'Offer', 'Closed'];
  static const checks = ['I read the original employer requirements', 'I confirmed location and compensation conditions', 'I can demonstrate the required core skills', 'My CV contains only truthful evidence', 'I prepared examples of relevant work', 'I checked the deadline and application instructions'];
  Box<dynamic>? store;
  String? key;
  String? profileKey;
  final profileText = TextEditingController();
  final listingText = TextEditingController();
  String stage = 'Exploring';
  Set<int> complete = {};
  Set<String> declaredSkills = {};
  final gaps = TextEditingController();
  final interviewNotes = TextEditingController();
  late final int generation;
  bool get current => generation == AuthApi.sessionGeneration && AuthApi.canOpenPaidOnline;
  bool busy = true;
  bool saving = false;
  String? error;
  @override void initState() { super.initState(); generation = AuthApi.sessionGeneration; _load(); }
  Future<void> _load() async {
    try {
      if (!current) throw StateError('Verified paid access required');
      final id = widget.job['id'];
      if (id == null) throw StateError('Missing job ID');
      final scoped = AccountScope.key('application046:$id');
      final box = await Hive.openBox<dynamic>('campus_application_readiness046');
      if (!mounted) return;
      if (!current || !AccountScope.owns(scoped)) throw StateError('Account changed');
      final raw = box.get(scoped);
      final profileScoped = AccountScope.key('skill_profile046d');
      final rawProfile = box.get(profileScoped);
      final profile = rawProfile is Map ? rawProfile : const {};
      final data = raw is Map ? raw : const {};
      setState(() {
        key = scoped; profileKey = profileScoped; store = box;
        profileText.text = (profile['text'] ?? '').toString();
        stage = stages.contains(data['stage']) ? data['stage'].toString() : stages.first;
        complete = (data['checks'] is List ? data['checks'] as List : const []).whereType<int>().where((i) => i >= 0 && i < checks.length).toSet();
        declaredSkills = (profile['skills'] is List ? profile['skills'] as List : data['skills'] is List ? data['skills'] as List : const []).whereType<String>().where(skillTerms046.containsKey).toSet();
        gaps.text = (data['gaps'] ?? '').toString(); interviewNotes.text = (data['interview_notes056'] ?? '').toString(); busy = false;
      });
    } catch (_) { if (mounted) setState(() { busy = false; error = 'Could not load private application notes.'; }); }
  }
  Future<void> _save() async {
    if (saving || !current || store == null || key == null) return;
    setState(() => saving = true);
    try {
      if (!current || !AccountScope.owns(key) || !AccountScope.owns(profileKey)) throw StateError('Account changed');
      await store!.put(key!, {'stage':stage, 'checks':complete.toList(), 'gaps':gaps.text.trim(), 'skills':declaredSkills.toList(), 'interview_notes056':interviewNotes.text.trim()});
      if (!current || !AccountScope.owns(profileKey)) throw StateError('Account changed');
      await store!.put(profileKey!, {'text':profileText.text.trim(), 'skills':declaredSkills.toList()});
      if (mounted && current) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Application preparation saved on this device.')));
    } catch (_) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not save. Check your account and retry.'))); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override void dispose() { gaps.dispose(); interviewNotes.dispose(); profileText.dispose(); listingText.dispose(); super.dispose(); }
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'gigs',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if (!current) return const Scaffold(body: Center(child: Text('Verified paid or complimentary access required. Reopen this job after signing in.')));
    final title = (widget.job['title'] ?? 'this opportunity').toString();
    final evidence = vacancySkills046d(widget.job['skill_evidence'], '${widget.job['description'] ?? ''}\n${listingText.text}');
    final mentioned = evidence.map((e)=>e.skill).toList();
    final suggestions = profileSuggestions046d(profileText.text);
    final required = evidence.where((e)=>e.level=='required').toList();
    final matched = matchedSkills046(mentioned, declaredSkills);
    final missing = gaps046(mentioned, declaredSkills);
    return Scaffold(appBar: AppBar(title: const Text('Application readiness'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Application readiness", steps: ["Review the job requirements.", "Record how your experience matches the relevant skills.", "Use the checklist to identify gaps before applying."])))), body: busy
      ? const Center(child: CircularProgressIndicator())
      : error != null ? Center(child: Text(error!)) : ListView(padding: const EdgeInsets.all(16), children: [
const StudyHeroM08(title:'Prepare with confidence',subtitle:'Organize your real skills and application checklist.',icon:Icons.checklist,eyebrow:'CAREER PREPARATION'),const SizedBox(height:12),
        Text(title, style: Theme.of(context).textTheme.headlineSmall),
        const Text('Personal preparation checklist, not an employer eligibility score. Review the live listing first.'),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(initialValue:stage, decoration:const InputDecoration(labelText:'Application status'), items:stages.map((s)=>DropdownMenuItem(value:s,child:Text(s))).toList(), onChanged:saving?null:(s){if(s!=null)setState(()=>stage=s);}),
        const SizedBox(height: 12),
        Text('${complete.length} of ${checks.length} preparation steps complete'),
        LinearProgressIndicator(value:complete.length/checks.length),
        for(var i=0;i<checks.length;i++) CheckboxListTile(value:complete.contains(i),title:Text(checks[i]),onChanged:saving?null:(v)=>setState((){if(v==true){complete.add(i);}else{complete.remove(i);}})),
        const SizedBox(height: 12),
        const SizedBox.shrink(),
        const Text('Private skills profile', style:TextStyle(fontWeight:FontWeight.bold)),
        const Text('Describe skills and real projects in your own words. Suggestions are not claims; confirm only skills you can demonstrate. Your profile is saved on this device for use with other vacancies.'),
        TextField(controller:profileText,maxLines:4,maxLength:3000,enabled:!saving,onChanged:(_)=>setState((){}),decoration:const InputDecoration(labelText:'Your actual experience and skills',hintText:'Example: I built dashboards in Power BI and queried relational databases.',border:OutlineInputBorder())),
        Wrap(spacing:8,children:[for(final skill in {...suggestions,...declaredSkills}) FilterChip(label:Text(skill),selected:declaredSkills.contains(skill),onSelected:saving?null:(v)=>setState((){if(v){declaredSkills.add(skill);}else{declaredSkills.remove(skill);}}))]),
        const SizedBox(height:12),
        const SizedBox.shrink(),
        const Text('Vacancy skill evidence',style:TextStyle(fontWeight:FontWeight.bold)),
        const Text('Derived from available approved listing evidence. Related skills suggest learning pathways, not equivalence. This is not an employer eligibility score.'),
        TextField(controller:listingText,maxLines:3,maxLength:6000,enabled:!saving,onChanged:(_)=>setState((){}),decoration:const InputDecoration(labelText:'Optional: paste vacancy requirements for local comparison',border:OutlineInputBorder())),
        if(mentioned.isEmpty) const Text('No reliable skill evidence available yet. Read the original listing or paste its requirements here.'),
        if(required.isNotEmpty) Text('Self-declared required-skill overlap: ${required.where((e)=>declaredSkills.contains(e.skill)).length}/${required.length} detected requirements'),
        for(final item in evidence) ListTile(contentPadding:EdgeInsets.zero,
          title:Text(item.skill),subtitle:Text('${item.level} • ${declaredSkills.contains(item.skill)?'Self-declared direct match':transferable046d(item.skill,declaredSkills).isNotEmpty?'Related experience: ${transferable046d(item.skill,declaredSkills).join(', ')} — verify separately':'Not yet confirmed'}'),
          trailing:Checkbox(value:declaredSkills.contains(item.skill),onChanged:saving?null:(v)=>setState((){if(v==true){declaredSkills.add(item.skill);}else{declaredSkills.remove(item.skill);}}))),
        if(missing.isNotEmpty) Text('Review or develop: ${missing.join(', ')}'),
        for(final skill in matched.take(3)) Text('Practice: Describe a real example where you used $skill and how you verified the outcome.'),
        TextField(controller:gaps,maxLines:4,maxLength:2000,enabled:!saving,decoration:const InputDecoration(labelText:'Skills to develop / next steps',hintText:'Use the actual listing. Record what you need to practise.',border:OutlineInputBorder())),
        const SizedBox(height: 12),
        const SizedBox.shrink(),
        const Text('Interview practice', style:TextStyle(fontWeight:FontWeight.bold)),
        Text('1. Why are you interested in $title?'),
        const Text('2. Describe a relevant task you completed and what you learned.'),
        const Text('3. Explain a mistake you corrected and how you checked your work.'),
        const Text('4. What skill from the job description do you need to improve?'),
        const SizedBox(height: 8),
        for (final item in required.take(5)) ListTile(contentPadding: EdgeInsets.zero, leading: const Icon(Icons.chat_bubble_outline), title: Text('How have you used ${item.skill}?'), subtitle: const Text('Describe the situation, your action and a result you can substantiate.')),
        TextField(controller:interviewNotes,maxLines:6,maxLength:3000,enabled:!saving,decoration:const InputDecoration(labelText:'Private interview practice notes',hintText:'Situation • Task • Action • Result. Use only real examples.',border:OutlineInputBorder())),
        const SizedBox(height: 12),
        FilledButton(onPressed:saving?null:_save,child:Text(saving?'Saving...':'Save preparation')),
      ]));
  }
}
