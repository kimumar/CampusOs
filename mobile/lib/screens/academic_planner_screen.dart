import 'academic_allowances_m24.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import 'academic_intelligence_m02.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/campus_route056y.dart';
import 'package:flutter/material.dart';
import '../services/academic_task_storage.dart';
import '../services/course_storage.dart';
import '../services/study_mission_storage.dart';
import '../services/academic_change056.dart';
import '../services/auth_api.dart';
import '../services/academic_quota_m24.dart';

/// Assignments, examinations and gentle next-day planning, all saved locally.
class AcademicPlannerScreen extends StatefulWidget {
  const AcademicPlannerScreen({super.key,this.initialCourseId});
  final String? initialCourseId;
  @override
  State<AcademicPlannerScreen> createState() => _AcademicPlannerScreenState();
}

class _AcademicPlannerScreenState extends State<AcademicPlannerScreen> {
  List<Map<String, dynamic>> tasks = [];
  bool loading = true;
  final epoch=AuthApi.sessionGeneration;
  bool get current=>epoch==AuthApi.sessionGeneration&&AuthApi.account!=null&&AuthApi.hasAcademicIntelligence;
  String? courseFilter;

  @override
  void initState() {
    super.initState();
    courseFilter=widget.initialCourseId;_refresh();
  }

  Future<void> _refresh() async {
    await AcademicTaskStorage.initialize();await CourseStorage.initialize();
    if (!mounted||!current) return;
    setState(() { tasks = AcademicTaskStorage.all(); loading = false; });
  }

  Future<void> _edit([Map<String, dynamic>? existing]) async {
    if(!current)return;final generation = epoch;
    final courses = CourseStorage.getCourses();
    final title = TextEditingController(text: (existing?['title'] ?? '').toString());
    final details = TextEditingController(text: (existing?['details'] ?? '').toString());
    var selectedCourse = (existing?['course_id'] ?? (courses.any((c)=>c.id==courseFilter)?courseFilter:null) ?? '').toString();
    if (!courses.any((course) => course.id == selectedCourse)) selectedCourse = '';
    var selectedKind = (existing?['kind'] ?? 'assignment').toString();
    var dueDate = DateTime.tryParse((existing?['due_at'] ?? '').toString())?.toLocal() ??
        DateTime.now().add(const Duration(days: 1));
    Map<String, dynamic>? result;
    try {
      if (!mounted) return;
      result = await retainedCampusSheet<Map<String, dynamic>>(
        context: context,
        isScrollControlled: true,
        showDragHandle: true,
        builder: (sheetContext) => StatefulBuilder(
          builder: (sheetContext, updateSheet) => SafeArea(
            child: ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheetContext).height * 0.9),
              child: ListView(
                shrinkWrap: true,
                padding: EdgeInsets.fromLTRB(20, 8, 20, MediaQuery.viewInsetsOf(sheetContext).bottom + 24),
                children: [
                  Text(existing == null ? 'Add academic deadline' : 'Edit academic deadline',
                      style: Theme.of(sheetContext).textTheme.titleLarge),
                  const Text('Choose the deadline type, course and due date before saving.'),
                  const SizedBox(height: 18),
                  TextField(controller: title, maxLength: 140, decoration: const InputDecoration(
                    labelText: 'What needs to be done?', border: OutlineInputBorder())),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: selectedKind,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Type', border: OutlineInputBorder()),
                    items: const [
                      DropdownMenuItem(value: 'assignment', child: Text('Assignment')),
                      DropdownMenuItem(value: 'test', child: Text('Test')),
                      DropdownMenuItem(value: 'exam', child: Text('Exam')),
                    ],
                    onChanged: (value) { if (value != null) updateSheet(() => selectedKind = value); },
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: selectedCourse,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Course (optional)', border: OutlineInputBorder()),
                    items: [
                      const DropdownMenuItem(value: '', child: Text('General / independent')),
                      for (final course in courses)
                        DropdownMenuItem(value: course.id, child: Text('${course.code} · ${course.title}', overflow: TextOverflow.ellipsis)),
                    ],
                    onChanged: (value) { if (value != null) updateSheet(() => selectedCourse = value); },
                  ),
                  const SizedBox(height: 12),
                  OutlinedButton.icon(
                    onPressed: () async {
                      final day = await showDatePicker(
                        context: sheetContext, initialDate: dueDate,
                        firstDate: DateTime(2020), lastDate: DateTime(2100),
                      );
                      if (day != null) updateSheet(() => dueDate = day);
                    },
                    icon: const Icon(Icons.event_outlined),
                    label: Text('Due: ${dueDate.day}/${dueDate.month}/${dueDate.year}'),
                  ),
                  const SizedBox(height: 12),
                  TextField(controller: details, maxLines: 3,
                    decoration: const InputDecoration(labelText: 'Details (optional)', border: OutlineInputBorder())),
                  const SizedBox(height: 20),
                  FilledButton.icon(
                    onPressed: () {
                      if (title.text.trim().isEmpty) {
                        ScaffoldMessenger.of(sheetContext).showSnackBar(
                          const SnackBar(content: Text('Enter an academic task title.')));
                        return;
                      }
                      Navigator.of(sheetContext).pop(<String, dynamic>{
                        'title': title.text.trim(), 'kind': selectedKind,
                        'course_id': selectedCourse, 'due_at': dueDate,
                        'details': details.text.trim(),
                      });
                    },
                    icon: const Icon(Icons.save_outlined), label: const Text('Save deadline'),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    } finally {
      // retainedCampusSheet awaits route removal before disposing controllers.
      title.dispose();
      details.dispose();
    }
    final data = result;
    if (data == null || generation != AuthApi.sessionGeneration) return;
    final selected = courses.where((course) => course.id == data['course_id']);
    final course = selected.isNotEmpty ? selected.first : null;
    await AcademicTaskStorage.save(
      id: existing?['id']?.toString(),
      title: data['title'] as String,
      kind: data['kind'] as String,
      dueAt: data['due_at'] as DateTime,
      courseId: data['course_id'] as String,
      courseName: course?.title ?? '',
      courseCode: course?.code ?? '',
      details: data['details'] as String,
    );
    await AcademicChange056.refresh(generation: generation);
    if (mounted) await _refresh();
  }

  Future<void> _tomorrowPlan() async {
    if (!AuthApi.hasAcademicIntelligence) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Sign in to use tomorrow planning.')));
      return;
    }
    final generation = AuthApi.sessionGeneration;
    final now = DateTime.now();
    final tomorrow = DateTime(now.year, now.month, now.day + 1);
    final suggestions = StudyMissionStorage.suggestionsFor(tomorrow);
    if (!mounted) return;
    final accepted = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text('Tomorrow at a glance'), SizedBox.shrink()]),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start,
            children: suggestions.isEmpty
              ? [const Text('No recorded priorities yet. Add courses or deadlines to personalise your plan.')]
              : [for (final mission in suggestions)
                  Padding(padding: const EdgeInsets.only(bottom: 12), child: Text('• ${mission['title']}'))],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Close')),
          if (suggestions.isNotEmpty)
            FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Save tomorrow plan')),
        ],
      ),
    );
    if (accepted == true && generation == AuthApi.sessionGeneration && AuthApi.hasAcademicIntelligence) {
      try {
        await AcademicQuotaM24.use('tomorrow_plan');
        if (!mounted || generation != AuthApi.sessionGeneration) return;
        await StudyMissionStorage.ensureForDate(tomorrow);
      } catch (e) {
        if (mounted) showAcademicAllowanceNotice(context,e);
        return;
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Tomorrow plan saved on this device. You can adjust it later.')));
      }
    }
  }

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'planner',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if(!current)return const Scaffold(body:Center(child:Text('Academic access changed. Reopen this feature.')));
    final generation = epoch;
    final scoped=tasks.where((t)=>courseFilter==null||t['course_id']==courseFilter);
    final pending = scoped.where((task) => task['done'] != true).toList();
    final completed = scoped.where((task) => task['done'] == true).toList();
    return Scaffold(
      appBar: AppBar(title: const Text('Academic Planner'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: 'Academic Planner', steps: ['Tap Add task.', 'Enter its type, course and actual deadline.', 'Mark the task completed or archive it when appropriate.']))),),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _edit(), icon: const Icon(Icons.add), label: const Text('Add task')),
      body: loading ? const Center(child: CircularProgressIndicator()) :
        ListView(padding: const EdgeInsets.fromLTRB(16, 12, 16, 100), children: [
const StudyHeroM08(title:'Make deadlines manageable',subtitle:'See upcoming work and plan the next practical step.',icon:Icons.event_note,eyebrow:'ACADEMIC PLANNER'),const SizedBox(height:12),
          Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Plan gently, act confidently', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 8),
              const Text('Add real deadlines. Campus Walk will suggest meaningful, manageable daily missions.'),
              const SizedBox(height: 10),
              OutlinedButton.icon(onPressed: _tomorrowPlan,
                icon: const Icon(Icons.event_available_outlined), label: const Text('One-tap tomorrow plan')),
            ],
          ))),
          const SizedBox(height: 16),
          Card(child: ListTile(
            title: const Text('Academic Intelligence'),
            subtitle: const Text('Exam Rescue · Mistake Bank · 30-Day Comeback'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () {
              if (!AuthApi.hasAcademicIntelligence) {
                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Sign in to use Academic Intelligence.')));
                return;
              }
              Navigator.of(context).push(MaterialPageRoute(builder: (_) => const AcademicIntelligenceM02()));
            },
          )),
          Text('Upcoming tasks', style: Theme.of(context).textTheme.titleLarge),
          if(courseFilter!=null)TextButton(onPressed:()=>setState(()=>courseFilter=null),child:const Text('Showing selected course · Show all tasks')),
          if (pending.isEmpty) const Padding(padding: EdgeInsets.all(20),
            child: Text('No pending deadlines recorded. Add one whenever you are ready.')),
          for (final task in [...pending, ...completed])
            Card(child: ListTile(
              leading: Checkbox(value: task['done'] == true, onChanged: (checked) async {
                if (generation != AuthApi.sessionGeneration) return;
                await AcademicTaskStorage.setCompleted(task['id'].toString(), checked == true);
                await AcademicChange056.refresh(generation: generation);
                if (mounted) await _refresh();
              }),
              title: Text(task['title']?.toString() ?? '',
                style: TextStyle(decoration: task['done'] == true ? TextDecoration.lineThrough : null)),
              subtitle: Text('${(task['kind'] ?? '').toString().toUpperCase()}  ·  '
                  '${(task['course_name'] ?? '').toString().isEmpty ? 'General' : task['course_name']}\n'
                  'Due ${(task['due_at'] ?? '').toString().split('T').first}'),
              isThreeLine: true,
              trailing: PopupMenuButton<String>(
                onSelected: (value) async {
                  if (value == 'edit') { await _edit(task); return; }
                  if (value == 'archive' && generation == AuthApi.sessionGeneration) { await AcademicTaskStorage.archive(task['id'].toString()); await AcademicChange056.refresh(generation: generation); if (mounted) await _refresh(); }
                },
                itemBuilder: (_) => const [
                  PopupMenuItem(value: 'edit', child: Text('Edit')),
                  PopupMenuItem(value: 'archive', child: Text('Archive')),
                ],
              ),
              onTap: () => _edit(task),
            )),
        ]),
    );
  }
}
