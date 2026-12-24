import '../widgets/remote_feature_gate_r36.dart';
import 'academic_allowances_m24.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/academic_quota_m24.dart';
import '../services/academic_m02_storage.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/feature_help_m01.dart';
import '../services/course_storage.dart';
import '../services/grade_calculator.dart';

class CgpaSimulatorScreen extends StatefulWidget {
  const CgpaSimulatorScreen({super.key});
  @override
  State<CgpaSimulatorScreen> createState() => _CgpaSimulatorScreenState();
}

class _CgpaSimulatorScreenState extends State<CgpaSimulatorScreen> {
  final int epoch=AuthApi.sessionGeneration;
  Map<String,dynamic> scenarios={};
  bool scenariosReady=false;
  Set<String>? activeScenarioIds;
  bool savingScenario=false;
  @override void initState(){super.initState();_loadScenarios();}
  Future<void> _loadScenarios()async{
    try{final data=await AcademicM02Storage.read('cgpa_scenarios_m24',epoch);if(mounted&&epoch==AuthApi.sessionGeneration)setState((){scenarios=data;scenariosReady=true;activeScenarioIds=null;});
      if(AuthApi.onlineSessionVerified){
        final ids=data.keys.where((key)=>RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$').hasMatch(key)).toList();
        try{final active=await AuthApi.inspectSavedScenarios(ids);if(mounted&&epoch==AuthApi.sessionGeneration)setState(()=>activeScenarioIds=active);}catch(_){/* Offline history remains readable. */}
      }
    }
    catch(_){if(mounted)setState(()=>scenariosReady=false);}
  }
  Future<void> _saveScenario(double projection)async{
    if(!scenariosReady||savingScenario)return;
    setState(()=>savingScenario=true);
    try{
      AcademicM02Storage.requireAccess(epoch);
      final current=await AcademicM02Storage.read('cgpa_scenarios_m24',epoch);
      // The account-wide server reservation, not the local history count, enforces active slots.
      final pending=await AcademicM02Storage.read('cgpa_pending_slot_m24',epoch);
      final previous=pending['id'];
      final id=previous is String&&previous.length==36&&!current.containsKey(previous)?previous:AcademicQuotaM24.operation();
      await AcademicM02Storage.write('cgpa_pending_slot_m24',{'id':id},epoch);
      await AuthApi.academicActiveSlot('saved_cgpa_scenarios',id);
      AcademicM02Storage.requireAccess(epoch);
      final next={...current,id:{'projection':projection,'five_point':useFivePoint,'previous_cgpa':previousCgpa.text,'previous_units':previousUnits.text,'grades':Map<String,String>.from(selectedGrades)}};
      await AcademicM02Storage.write('cgpa_scenarios_m24',next,epoch);
      await AcademicM02Storage.write('cgpa_pending_slot_m24',{},epoch);
      if(mounted&&epoch==AuthApi.sessionGeneration)setState(()=>scenarios=next);
      await _loadScenarios();
    }catch(e){if(mounted)showAcademicAllowanceNotice(context,e);}
    finally{if(mounted)setState(()=>savingScenario=false);}
  }
  Future<void> _removeScenario(String key)async{
    if(savingScenario)return;setState(()=>savingScenario=true);
    try{final next=await AcademicM02Storage.read('cgpa_scenarios_m24',epoch);if(key.length==36){await AuthApi.academicActiveSlot('saved_cgpa_scenarios',key,release:true);AcademicM02Storage.requireAccess(epoch);}next.remove(key);await AcademicM02Storage.write('cgpa_scenarios_m24',next,epoch);if(mounted&&epoch==AuthApi.sessionGeneration)setState(()=>scenarios=next);}
    catch(e){if(mounted)showAcademicAllowanceNotice(context,e);}
    finally{if(mounted)setState(()=>savingScenario=false);}
  }
  bool useFivePoint = true;
  bool calculating = false;
  String? approvedProjection;
  final selectedGrades = <String, String>{};
  final previousCgpa = TextEditingController(text: '0');
  final previousUnits = TextEditingController(text: '0');

  @override
  void dispose() { previousCgpa.dispose(); previousUnits.dispose(); super.dispose(); }

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'cgpa',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if (!AuthApi.hasAcademicIntelligence) {
      return Scaffold(appBar: AppBar(title: const Text('CGPA Goal Simulator')),
        body: const Center(child: Padding(padding: EdgeInsets.all(20), child: Text('Sign in to access your private academic records.'))));
    }
    final courses = CourseStorage.getCourses();
    final scale = useFivePoint ? GradeCalculator.fivePoint : GradeCalculator.fourPoint;
    final entries = <(int, int)>[];
    var totalCurrentUnits = 0;
    var totalPoints = 0.0;
    for (final course in courses) {
      final grade = selectedGrades[course.id];
      final score = scale[grade];
      if (score == null) continue;
      entries.add((course.units, score));
      totalCurrentUnits += course.units;
      totalPoints += course.units * score;
    }
    final gpa = GradeCalculator.weightedAverage(entries);
    final oldUnits = int.tryParse(previousUnits.text) ?? -1;
    final oldCgpa = double.tryParse(previousCgpa.text) ?? -1;
    final maxGrade = useFivePoint ? 5.0 : 4.0;
    final validPrevious = oldUnits >= 0 && oldCgpa >= 0 && oldCgpa <= maxGrade;
    final cgpa = validPrevious && gpa != null ? GradeCalculator.projectedCgpa(
      previousCgpa: oldCgpa, previousUnits: oldUnits,
      currentUnits: totalCurrentUnits, currentGradePoints: totalPoints) : null;
    final fingerprint = [useFivePoint, oldCgpa, oldUnits, for (final c in courses) '${c.id}:${c.units}:${selectedGrades[c.id]}'].join('|');
    final showProjection = AuthApi.hasUnlimitedAcademicUsage || approvedProjection == fingerprint;
    return Scaffold(
      appBar: AppBar(title: const Text('CGPA Goal Simulator')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        const FeatureHelpM01(feature: 'CGPA Goal Simulator', steps: ['Select your grading scale.', 'Enter previous CGPA and completed units.', 'Select projected grades for your registered courses.', 'Review the projected GPA and CGPA.']),
        const StudyHeroM08(title:'Plan your academic result',subtitle:'Explore different grade outcomes without changing your actual records.',icon:Icons.school_outlined,eyebrow:'CGPA SIMULATOR'),
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
          crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Explore your grade scenarios', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            const Text('These are projections only. Select your school\'s grading scale and expected course grades.'),
            const SizedBox(height: 12),
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: true, label: Text('5-point scale')),
                ButtonSegment(value: false, label: Text('4-point scale')),
              ],
              selected: {useFivePoint},
              onSelectionChanged: (values) => setState(() {
                useFivePoint = values.first;
                selectedGrades.clear();
              }),
            ),
          ],
        ))),
        const SizedBox(height: 14),
        if (courses.isEmpty) const Card(child: Padding(padding: EdgeInsets.all(16),
          child: Text('Add courses and credit units first to simulate your GPA.'))),
        for (final course in courses)
          Card(child: Padding(padding: const EdgeInsets.all(12), child: Row(children: [
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(course.title, style: const TextStyle(fontWeight: FontWeight.w600)),
              Text('${course.code} · ${course.units} units'),
            ])),
            const SizedBox(width: 12),
            DropdownButton<String>(
              value: selectedGrades[course.id],
              hint: const Text('Grade'),
              items: [for (final entry in scale.entries)
                DropdownMenuItem(value: entry.key, child: Text('${entry.key} (${entry.value})'))],
              onChanged: (value) => setState(() {
                if (value != null) selectedGrades[course.id] = value;
              }),
            ),
          ]))),
        const SizedBox(height: 12),
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
          crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Projected semester GPA', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(gpa == null ? 'Choose grades above' : gpa.toStringAsFixed(2),
              style: Theme.of(context).textTheme.headlineMedium),
            Text('Based on $totalCurrentUnits selected credit units'),
          ],
        ))),
        const SizedBox(height: 16),
        Text('Previous academic record (optional)', style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 10),
        Row(children: [
          Expanded(child: TextField(controller: previousCgpa, keyboardType: const TextInputType.numberWithOptions(decimal: true),
            onChanged: (_) => setState(() {}), decoration: const InputDecoration(
              labelText: 'Previous CGPA', border: OutlineInputBorder()))),
          const SizedBox(width: 10),
          Expanded(child: TextField(controller: previousUnits, keyboardType: TextInputType.number,
            onChanged: (_) => setState(() {}), decoration: const InputDecoration(
              labelText: 'Previous total units', border: OutlineInputBorder()))),
        ]),
        const SizedBox(height: 14),
        if (!showProjection) FilledButton.icon(onPressed: calculating || cgpa == null ? null : () async {
          final epoch = AuthApi.sessionGeneration;
          setState(() => calculating = true);
          try {
            await AcademicQuotaM24.use('cgpa_simulator');
            if (mounted && epoch == AuthApi.sessionGeneration) setState(() => approvedProjection = fingerprint);
          } catch (e) {
            if (mounted && context.mounted && epoch == AuthApi.sessionGeneration) showAcademicAllowanceNotice(context,e);
          } finally { if (mounted) setState(() => calculating = false); }
        }, icon: const Icon(Icons.calculate_outlined), label: Text(calculating ? 'Calculating…' : 'Calculate projection')),
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
          crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Projected cumulative CGPA', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(cgpa == null || !showProjection ? '—' : cgpa.toStringAsFixed(2),
              style: Theme.of(context).textTheme.headlineMedium),
            if (!validPrevious) const Text('Enter a valid previous CGPA and credit-unit total.'),
          ],
        ))),
        const SizedBox(height: 10),
        if(cgpa!=null&&showProjection)OutlinedButton.icon(onPressed:!scenariosReady||savingScenario?null:()=>_saveScenario(cgpa),icon:const Icon(Icons.bookmark_add_outlined),label:const Text('Save this scenario')),
        StudyPanelM08(title:'Saved scenarios',icon:Icons.bookmarks_outlined,children:[
          TextButton.icon(onPressed:savingScenario?null:()async{await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicAllowancesM24()));if(mounted&&epoch==AuthApi.sessionGeneration)await _loadScenarios();},icon:const Icon(Icons.manage_accounts_outlined),label:const Text('Manage account-wide saved slots')),
          if(!scenariosReady)TextButton(onPressed:_loadScenarios,child:const Text('Load saved scenarios')),
          if(scenariosReady&&scenarios.isEmpty)const Text('No saved scenarios yet.'),
          for(final entry in scenarios.entries)if(entry.value is Map)ListTile(title:Text('Projected CGPA: ${(entry.value['projection'] as num).toStringAsFixed(2)}'),subtitle:Text("${entry.value['five_point']==true?'5-point scale':'4-point scale'} · ${activeScenarioIds==null?'Slot status not verified':activeScenarioIds!.contains(entry.key)?'Active saved slot':'Historical copy'}"),trailing:IconButton(tooltip:'Remove saved scenario',onPressed:savingScenario?null:()=>_removeScenario(entry.key),icon:const Icon(Icons.delete_outline))),
        ]),
        const Text('No grade is assumed. Your institution may use a different grading table; verify it before relying on a projection.'),
      ]),
    );
  }
}
