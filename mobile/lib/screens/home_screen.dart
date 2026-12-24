import '../widgets/retention_home_m03.dart';
import '../services/academic_horizon_r103.dart';
import 'academic_assistant_r90.dart';
import '../widgets/sponsor_placement_r70.dart';
import 'academic_allowances_m24.dart';
import '../services/academic_m02_storage.dart';
import 'growth_m03_screen.dart';
import '../widgets/campus_feedback056.dart';
import 'subscription055i_screen.dart';
import '../services/academic_motivation046.dart';
import 'package:flutter/material.dart';

import '../main.dart';
import '../services/course_storage.dart';
import '../services/lecture_storage.dart';
import '../services/study_mission_storage.dart';
import '../services/lesson_notes_storage.dart';
import '../services/check_in_storage.dart';
import '../services/academic_task_storage.dart';
import '../services/profile_storage.dart';
import '../services/academic_notifications.dart';
import '../services/auth_api.dart';
import '../services/cloud_sync.dart';
import '../services/progress_delta_r96.dart';
import 'dart:async';
import 'focus_study_screen.dart';
import '../services/academic_quota_m24.dart';
import 'courses_screen.dart';
import 'lecture_timetable_screen.dart';
import 'profile_screen.dart';
import 'recall_history_screen.dart';
import 'academic_planner_screen.dart';
import 'academic_report_screen.dart';
import 'academic_coach_m02.dart';
import 'academic_intelligence_m02.dart';
import 'cgpa_simulator_screen.dart';
import 'smart_notes_screen.dart';
import 'academic_directory_r84.dart';
import 'institutional_questions_m02.dart';
import 'shared_materials034e.dart';
import 'restricted_campus_home.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({
    super.key,
    required this.appearance,
    required this.onAppearanceChanged,
    required this.onLogout,
    this.active = true,
  });

  final bool active;
  final CampusAppearance appearance;
  final ValueChanged<CampusAppearance> onAppearanceChanged;
  final Future<void> Function() onLogout;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  static const Color mint = Color(0xFFA8F0D0);

  List<Map<String, dynamic>> missions = [];
  int studyStreak = 0;
  bool _missionFirst=false;
  static const _defaultQuickTools = [AcademicToolR84.timetable,AcademicToolR84.notes,AcademicToolR84.planner,
    AcademicToolR84.courses,AcademicToolR84.quick,AcademicToolR84.cgpa];
  List<AcademicToolR84> _pinnedTools = [..._defaultQuickTools];
  bool _layoutBusyR86=false;
  void _applyLayoutR86(Map prefs,int epoch) {
    final pins=<AcademicToolR84>[];
    final raw=prefs['pinned_tools'];
    if(raw is List) for(final name in raw) {
      for(final tool in AcademicToolR84.values) {
        if(tool.name==name && tool!=AcademicToolR84.start && !pins.contains(tool) && pins.length<6) pins.add(tool);
      }
    }
    if(mounted&&epoch==AuthApi.sessionGeneration&&AuthApi.hasUnlimitedAcademicUsage) {
      setState((){
      _missionFirst=prefs['missions_first']==true;
      _pinnedTools=pins.isEmpty?[..._defaultQuickTools]:pins;
    });
    }
  }
  Future<void> _loadDashboardPreference()async{
    if(_layoutBusyR86)return;
    _layoutBusyR86=true;
    final epoch=AuthApi.sessionGeneration;
    try {
      final prefs=await AcademicM02Storage.read('dashboard_layout_m24',epoch);
      _applyLayoutR86(prefs,epoch);
      if(!AuthApi.onlineSessionVerified||!AuthApi.hasUnlimitedAcademicUsage||epoch!=AuthApi.sessionGeneration)return;
      var remote=await AuthApi.dashboardLayoutR86();
      // First connected device may adopt an existing valid local layout, but
      // never replace an already saved account layout without an explicit edit.
      if(remote['revision']==0 && prefs['pinned_tools'] is List && (prefs['pinned_tools'] as List).isNotEmpty){
        final candidate={'missions_first':prefs['missions_first']==true,'pinned_tools':prefs['pinned_tools']};
        remote=await AuthApi.dashboardLayoutR86(layout:candidate,expectedRevision:0);
      }
      final layout=remote['layout'];
      if(layout is! Map || epoch!=AuthApi.sessionGeneration||!mounted)return;
      final updated=Map<String,dynamic>.from(layout);
      await AcademicM02Storage.write('dashboard_layout_m24',updated,epoch);
      _applyLayoutR86(updated,epoch);
    }catch(_){/* Keep the account-scoped cached layout if offline or refresh fails. */}
    finally{_layoutBusyR86=false;}
  }
  Future<void> _saveDashboardR84(bool missionFirst,List<AcademicToolR84> pins)async{
    final epoch=AuthApi.sessionGeneration;if(!AuthApi.hasUnlimitedAcademicUsage||_layoutBusyR86)return;
    if(pins.isEmpty){if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Choose at least one quick tool.')));return;}
    _layoutBusyR86=true;
    try {
      final current=await AcademicM02Storage.read('dashboard_layout_m24',epoch);
      final layout=<String,dynamic>{'missions_first':missionFirst,'pinned_tools':pins.map((t)=>t.name).toList()};
      // Do not silently override a second device. Explicit connected edit only.
      if(!AuthApi.onlineSessionVerified)throw StateError('Reconnect to synchronize your layout.');
      final remote=await AuthApi.dashboardLayoutR86();
      if(remote['revision'] is! int||epoch!=AuthApi.sessionGeneration)throw StateError('Layout unavailable.');
      if(remote['revision']!=0 && remote['layout'] is Map){
        final latest=Map<String,dynamic>.from(remote['layout'] as Map);
        final previous=Map<String,dynamic>.from(current);
        if(latest['missions_first']!=previous['missions_first'] || (latest['pinned_tools'] as List).join('|')!=(previous['pinned_tools'] as List? ?? []).join('|')){
          await AcademicM02Storage.write('dashboard_layout_m24',latest,epoch);_applyLayoutR86(latest,epoch);
          throw StateError('Layout changed on another device. Review and try again.');
        }
      }
      final saved=await AuthApi.dashboardLayoutR86(layout:layout,expectedRevision:remote['revision'] as int);
      if(saved['layout'] is! Map||epoch!=AuthApi.sessionGeneration)throw StateError('Layout response unavailable.');
      final updated=Map<String,dynamic>.from(saved['layout'] as Map);
      await AcademicM02Storage.write('dashboard_layout_m24',updated,epoch);_applyLayoutR86(updated,epoch);
    }catch(e){if(mounted&&epoch==AuthApi.sessionGeneration)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(e is StateError?e.message.toString():AuthApi.verificationMessage(e))));}
    finally{_layoutBusyR86=false;}
  }
  Future<void> _setDashboardPreference(bool value)=>_saveDashboardR84(value,_pinnedTools);
  Future<void> _choosePinnedToolsR84()async{
    if(!AuthApi.hasUnlimitedAcademicUsage)return;
    final epoch=AuthApi.sessionGeneration;
    final chosen=await showModalBottomSheet<List<AcademicToolR84>>(context:context,isScrollControlled:true,showDragHandle:true,useSafeArea:true,
      builder:(_)=>PinnedAcademicToolsR84(initial:_pinnedTools));
    if(mounted && epoch==AuthApi.sessionGeneration && chosen!=null) await _saveDashboardR84(_missionFirst,chosen);
  }
  Timer? _dayRefresh;
  Timer? _midnightRefresh;
  Future<void> _reviewProgressR96() async {
    final owner=AuthApi.account?['id']?.toString();
    final epoch=AuthApi.sessionGeneration;
    if(owner==null)return;
    try {
      final snapshot=await ProgressDeltaR96.review(owner,epoch);
      if(!mounted||epoch!=AuthApi.sessionGeneration)return;
      final local=ProgressDeltaR96.local();
      final remote=(snapshot['remote'] as Map).map((key,value)=>MapEntry(key.toString(),Map<String,dynamic>.from(value as Map)));
      final first=snapshot['first'] as String,last=snapshot['last'] as String;
      final dates=<String>{...local.keys,...remote.keys}.where((date)=>date.compareTo(first)>=0&&date.compareTo(last)<=0).toList()..sort((a,b)=>b.compareTo(a));
      String describe(Map<String,dynamic>? value) => value==null?'No counts':value['deleted']==true?'Removed from synced counts':'${value['completed']} of ${value['assigned']} goals';
      final date=await showDialog<String>(context:context,builder:(dialogContext)=>SimpleDialog(
        title:const Text('Review synced progress'),children:[
          if(dates.isEmpty)const Padding(padding:EdgeInsets.all(16),child:Text('No saved synced progress in this window.')),
          for(final day in dates)SimpleDialogOption(onPressed:()=>Navigator.pop(dialogContext,day),child:Padding(padding:const EdgeInsets.symmetric(vertical:7),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text(day,style:const TextStyle(fontWeight:FontWeight.w600)),Text('Device: ${describe(local[day])}'),Text('Server: ${describe(remote[day])}'),
          ]))),
        ]));
      if(date==null||!mounted||epoch!=AuthApi.sessionGeneration)return;
      final choice=await showDialog<String>(context:context,builder:(dialogContext)=>SimpleDialog(title:Text('Synced counts · $date'),children:[
        const Padding(padding:EdgeInsets.all(16),child:Text('Only synced progress counts change. Your actual study records and completions remain on this device. Removed counts stay removed until you explicitly publish again.')),
        if(local[date]!=null)SimpleDialogOption(onPressed:()=>Navigator.pop(dialogContext,'publish'),child:const Text('Publish this device’s counts')),
        SimpleDialogOption(onPressed:()=>Navigator.pop(dialogContext,'keep_server'),child:const Text('Keep server counts')),
        SimpleDialogOption(onPressed:()=>Navigator.pop(dialogContext,'delete'),child:const Text('Remove shared counts')),
        SimpleDialogOption(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Cancel')),
      ]));
      if(choice==null||!mounted||epoch!=AuthApi.sessionGeneration)return;
      await CloudSync.resolveProgressR96(owner,epoch,date,remote[date],local[date],choice);
      if(mounted&&epoch==AuthApi.sessionGeneration){refreshSummary();}
    } catch (_) {
      if(mounted&&epoch==AuthApi.sessionGeneration)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Progress could not be confirmed. Review current counts and retry.')));
    }
  }



  Future<void> refreshMissions() async {
    final generation = AuthApi.sessionGeneration;
    await CheckInStorage.recordCheckIn();
    if(!mounted || generation!=AuthApi.sessionGeneration)return;
    final records = AuthApi.hasAcademicIntelligence
        ? await StudyMissionStorage.ensureToday() : <Map<String, dynamic>>[];
    if (!mounted || generation != AuthApi.sessionGeneration) return;
    setState(() {
      missions = AuthApi.hasAcademicIntelligence ? records : [];
      studyStreak = CheckInStorage.streak();
      deadlinesThisWeek = _countDeadlines();
    });
    try {await AcademicHorizonR103.request(generation);} catch (_) {/* Saved outlook remains available for review. */}
    if(!mounted||generation!=AuthApi.sessionGeneration)return;
    CloudSync.queueSync();
    AcademicNotifications.reschedule();
  }

  int _countDeadlines() {
    final now = DateTime.now();
    final start = DateTime(now.year, now.month, now.day);
    // Include the seventh calendar day (e.g., Nov 18 when today is Nov 11).
    final end = start.add(const Duration(days: 8));
    return AcademicTaskStorage.all(includeDone: false).where((task) {
      final due = DateTime.tryParse((task['due_at'] ?? '').toString())?.toLocal();
      return due != null && !due.isBefore(start) && due.isBefore(end);
    }).length;
  }

  void showTodayProgress() {
    if (!AuthApi.hasAcademicIntelligence) return;
    final finished = missions.where((mission) => mission['done'] == true).length;
    final now = DateTime.now();
    final tomorrow = DateTime(now.year, now.month, now.day + 1);
    final tomorrowPriorities = StudyMissionStorage.suggestionsFor(tomorrow);
    showModalBottomSheet<void>(context: context, showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheetContext).height * 0.8),
        child: ListView(shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24), children: [
            Text('Today’s progress', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox.shrink(),
            const SizedBox(height: 8),
            Text('$finished of ${missions.length} missions completed'),
            const SizedBox(height: 12),
            for (final mission in missions)
              ListTile(
                leading: Icon(mission['done'] == true ? Icons.check_circle : Icons.radio_button_unchecked),
                title: Text((mission['title'] ?? '').toString()),
                subtitle: Text(mission['done'] == true ? 'Completed' : 'Available whenever you are ready'),
              ),
            const SizedBox(height: 12),
            Text('Tomorrow preview', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 5),
            const Text('A provisional preview; the actual plan refreshes at the next local midnight.'),
            if (tomorrowPriorities.isEmpty)
              const ListTile(title: Text('No urgent academic priorities recorded for tomorrow.')),
            for (final mission in tomorrowPriorities.take(3))
              ListTile(dense: true, leading: const Icon(Icons.arrow_forward_rounded),
                title: Text((mission['title'] ?? '').toString())),
            const SizedBox(height: 14),
            FilledButton(onPressed: () => Navigator.of(sheetContext).pop(), child: const Text('Done')),
          ],
        ),
      )),
    );
  }

  void showStreakDetails() {
    final today = DateTime.now();
    final days = CheckInStorage.days();
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheetContext).height * 0.8),
          child: ListView(shrinkWrap: true,
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24), children: [
              const Text('Your check-in streak', style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold)),
              const SizedBox.shrink(),
              const SizedBox(height: 8),
              Text('$studyStreak check-in ${studyStreak == 1 ? 'day' : 'days'} in your current run'),
              const SizedBox(height: 6),
              Text(CheckInStorage.checkedInToday() ? 'You checked in today.' : 'Open Campus Walk to check in. No study session required.'),
              const SizedBox(height: 14),
              const Text('Last 7 days · a tick means a check-in, not mastery'),
              const SizedBox(height: 8),
              Wrap(spacing: 8, runSpacing: 8, children: [
                for (var offset = 6; offset >= 0; offset--)
                  Builder(builder: (context) {
                    final day = DateTime(today.year, today.month, today.day - offset);
                    final earned = days.contains(CheckInStorage.dayKey(day));
                    return Chip(
                      avatar: Icon(earned ? Icons.check_circle : Icons.circle_outlined,
                        size: 17, color: earned ? const Color(0xFF5CC9A8) : null),
                      label: Text('${day.day}/${day.month}'),
                    );
                  }),
              ]),
              const SizedBox(height: 12),
              const Text('Checking in keeps your consistency streak. Academic learning and mastery are measured separately. One grace day can bridge a missed check-in without adding a fictional day.'),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: () {
                  Navigator.of(sheetContext).pop();
                  openStudy();
                },
                icon: const Icon(Icons.play_arrow_rounded),
                label: const Text('Study if you want'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> toggleMission(int index, bool value) async {
    if (!AuthApi.hasAcademicIntelligence || index < 0 || index >= missions.length) return;
    await StudyMissionStorage.setCompleted(missions[index]['id'] as String, value);
    await refreshMissions();
  }

  bool _openingQuickStudy=false;
  Future<void> _quickStudy() async {
    if(_openingQuickStudy||!AuthApi.hasAcademicIntelligence)return;
    _openingQuickStudy=true; final epoch=AuthApi.sessionGeneration;
    try{await AcademicQuotaM24.use('quick_study');
      if(!mounted||epoch!=AuthApi.sessionGeneration)return;
      await openScreen(FocusStudyScreen(missionId:'quick::${DateTime.now().microsecondsSinceEpoch}',title:'Quick Study',quickStart:true));
    }catch(e){if(mounted)showAcademicAllowanceNotice(context,e);}
    finally{_openingQuickStudy=false;}
  }
  Future<void> openStudy() async {
    if(!AuthApi.hasUsableAccess)return;
    await refreshMissions();
    if (!mounted || !AuthApi.hasUsableAccess) return;
    final courses = CourseStorage.getCourses();
    final studyTasks = AuthApi.hasAcademicIntelligence ? missions.where((m) => m['kind'] == 'study' && m['done'] != true).toList() : <Map<String, dynamic>>[];
    final courseId = studyTasks.isNotEmpty ? (studyTasks.first['course_id'] ?? '').toString()
        : (courses.isNotEmpty ? courses.first.id : '');
    final chosen = courses.where((course) => course.id == courseId);
    final course = chosen.isNotEmpty ? chosen.first : null;
    final task = studyTasks.isNotEmpty ? studyTasks.first : null;
    await Navigator.of(context).push<void>(MaterialPageRoute<void>(
      builder: (_) => FocusStudyScreen(
        missionId: task?['id']?.toString() ?? 'independent::${StudyMissionStorage.dayKey()}',
        title: course?.title ?? 'Independent study',
        courseId: courseId,
      ),
    ));
    if (mounted) await refreshMissions();
  }

  Future<void> openMission(Map<String, dynamic> mission) async {
    if(!AuthApi.hasAcademicIntelligence)return;
    final courseId=mission['course_id']?.toString()??'';
    if(courseId.isNotEmpty&&!CourseStorage.getCourses().any((c)=>c.id==courseId)){await refreshMissions();return;}
    final target=courseId.isEmpty?null:courseId;
    final kind = (mission['kind'] ?? 'study').toString();
    final feature=switch(kind){'note'=>'smart_notes','recall'||'due'=>'recall','task'=>'planner','m02_review'=>'academic_coach','m02_rescue'||'m02_comeback'=>'exam_rescue',_=>'study'};
    final epoch=AuthApi.sessionGeneration;
    if(!AuthApi.remoteFeatureEnabled(feature))return;
    try{await AuthApi.requireProtectedStudyAccess();}catch(_){return;}
    if(!mounted||epoch!=AuthApi.sessionGeneration||!AuthApi.remoteFeatureEnabled(feature)||AuthApi.protectedStudyBlocked)return;
    if(courseId.isNotEmpty&&!CourseStorage.getCourses().any((c)=>c.id==courseId))return;
    if(kind=='m02_review'){await openScreen(AcademicCoachM02(initialTab:1,initialCourseId:target));}
    else if(kind=='m02_comeback'){await openScreen(const AcademicIntelligenceM02(initialSection:2));}
    else if(kind=='m02_rescue'){await openScreen(const AcademicIntelligenceM02());}
    else if (kind == 'recall' || kind == 'due') {
      await openScreen(RecallHistoryScreen(initialCourseId:target));
    } else if (kind == 'task') {
      await openScreen(AcademicPlannerScreen(initialCourseId:target));
    } else {
      Map<String,dynamic>? note;
      if (kind == 'note') {
        final matches = LessonNotesStorage.all().where((n) => n['id'] == mission['ref_id']&&(n['course_id']??'')==courseId);
        if (matches.isEmpty) { await refreshMissions(); return; }
        note = matches.first;
      }
      await Navigator.of(context).push<void>(MaterialPageRoute<void>(
        builder: (_) => FocusStudyScreen(
          initialNotes: (note?['text'] ?? '').toString(),
          initialTopic: (note?['title'] ?? '').toString(),
          missionId: (mission['id'] ?? '').toString(),
          title: (mission['course_name'] ?? '').toString(),
          courseId: (mission['course_id'] ?? '').toString(),
        ),
      ));
      if (mounted) await refreshMissions();
    }
  }

  void _scheduleMidnight() {
    _midnightRefresh?.cancel();
    final now = DateTime.now();
    final midnight = DateTime(now.year, now.month, now.day + 1);
    _midnightRefresh = Timer(midnight.difference(now) + const Duration(milliseconds: 150), () async {
      if (!mounted) return;
      await refreshMissions();
      _scheduleMidnight();
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      refreshMissions();
      if(widget.active)_loadDashboardPreference();
      _scheduleMidnight();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _dayRefresh?.cancel();
    _midnightRefresh?.cancel();
    super.dispose();
  }

  int courseCount = 0;
  int totalUnits = 0;
  int lectureCount = 0;
  int deadlinesThisWeek = 0;

  bool get isDark => Theme.of(context).brightness == Brightness.dark;

  Color get foreground => Theme.of(context).colorScheme.onSurface;

  Color get muted => Theme.of(context).colorScheme.onSurfaceVariant;

  Color get accent => Theme.of(context).colorScheme.primary;

  Color get panel => isDark ? const Color(0xFF242239) : Colors.white;

  Color get subtle =>
      isDark ? const Color(0xFF34304A) : const Color(0xFFF0EDFA);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    refreshSummary();
    _loadDashboardPreference();
    refreshMissions();
    _scheduleMidnight();
    // Missions are refreshed on actual changes, resume and at midnight.
    // Re-reading all Hive stores every minute wastes battery on offline phones.
  }

  @override
  void didUpdateWidget(covariant HomeScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if(widget.active && !oldWidget.active) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if(mounted && widget.active) { refreshSummary(); refreshMissions(); _loadDashboardPreference(); }
      });
    }
  }

  void refreshSummary() {
    if (!mounted) return;

    setState(() {
      courseCount = CourseStorage.courseCount;
      totalUnits = CourseStorage.totalUnits;
      lectureCount = LectureStorage.getLectures().length;
      deadlinesThisWeek = _countDeadlines();
    });
  }

  Future<void> openScreen(Widget screen) async {
    if(!AuthApi.hasUsableAccess && screen is! ProfileScreen)return;
    if ((screen is CgpaSimulatorScreen || screen is AcademicReportScreen) && !AuthApi.hasAcademicIntelligence) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Academic access is currently unavailable. Check account access.')));
      return;
    }
    // The destination itself performs bounded verification and displays retry.
    // Never treat stale online state as an automatic access denial.
    await Navigator.of(context)
        .push<void>(MaterialPageRoute<void>(builder: (_) => screen));

    if (!mounted) return;
    refreshSummary();
    await refreshMissions();
  }

  Future<void> _showNotifications() async {
    if (!AcademicNotifications.enabled) {
      if (!mounted) return;
      final enable = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
        title: const Text('Stay on track 💜'),
        content: const Text('Would you like lecture and deadline reminders, plus educational Daily Insights? You can turn them off anytime in Profile.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Not now')),
          FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Enable reminders')),
        ],
      ));
      if (enable != true) return;
      await AcademicNotifications.setEnabled(true);
      if (!mounted) return;
      if (!await AcademicNotifications.permissionGranted()) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('System notifications are off. Reminders may still appear in local history.')));
      }
    }
    final recent = await AcademicNotifications.recentDelivered();
    if (!mounted) return;
    await showModalBottomSheet<void>(context: context, showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => StatefulBuilder(builder: (sheetContext, refresh) =>
        SafeArea(child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheetContext).height * .84),
          child: ListView(shrinkWrap: true, padding: const EdgeInsets.fromLTRB(18, 12, 18, 26), children: [
            Container(padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(colors: [Color(0xFF342255), Color(0xFF65449B)]),
                borderRadius: BorderRadius.circular(22)),
              child: const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [Icon(Icons.auto_awesome_rounded, color: Color(0xFFFFE4B4)),
                  SizedBox(width: 8), Text('Daily Insights', style: TextStyle(
                    fontSize: 22, fontWeight: FontWeight.w800, color: Colors.white))]),
                SizedBox(height: 10),
                Text('Discover logic, philosophy, science and world knowledge throughout the day.',
                  style: TextStyle(color: Color(0xFFF6EFFF), height: 1.5)),
                SizedBox(height: 6),
                Text('CAMPUS WALK · YOUR WALKWAY TO SUCCESS', style: TextStyle(
                  fontSize: 10, letterSpacing: 1.1, color: Color(0xFFDAC7F6))),
              ])),
            const SizedBox(height: 14),
            Card(child: SwitchListTile.adaptive(
              secondary: const Icon(Icons.spa_outlined),
              title: const Text('Daily Insights'),
              subtitle: const Text('Every three hours during waking hours. Respects quiet hours.'),
              value: AcademicNotifications.gentleEnabled,
              onChanged: (value) async {
                await AcademicNotifications.setGentleEnabled(value);
                refresh(() {});
              },
            )),
            const SizedBox(height: 10),
            Text('Recent notifications', style: Theme.of(sheetContext).textTheme.titleLarge),
            const SizedBox.shrink(),
            const SizedBox(height: 4),
            const Text('Your last three local reminder records. Open Campus notifications for more history.'),
            const SizedBox(height: 10),
            if (recent.isEmpty) Card(child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(children: [
                Icon(Icons.nights_stay_rounded, size: 36,
                  color: Theme.of(sheetContext).colorScheme.primary),
                const SizedBox(height: 10),
                const Text('Your notification space is quiet for now.'),
                const Text('Your next scheduled reminder or insight will appear here.'),
              ]))),
            for (final item in recent.take(3)) Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: Padding(padding: const EdgeInsets.all(12), child: Row(
                crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Container(padding: const EdgeInsets.all(9),
                    decoration: BoxDecoration(
                      color: Theme.of(sheetContext).colorScheme.primaryContainer,
                      borderRadius: BorderRadius.circular(12)),
                    child: Icon(Icons.favorite_border_rounded,
                      color: Theme.of(sheetContext).colorScheme.onPrimaryContainer)),
                  const SizedBox(width: 12),
                  Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start,
                    children: [Text((item['title'] ?? 'Campus Walk reminder').toString(),
                      style: Theme.of(sheetContext).textTheme.titleMedium),
                      const SizedBox(height: 4),
                      Text((item['body'] ?? '').toString()),
                      if(item['delivered']!=true)const Text('System delivery not confirmed; saved in local history.'),
                      if ((item['source'] ?? '').toString().isNotEmpty)
                        TextButton(onPressed: () => showDialog<void>(context: sheetContext, builder: (ctx) => AlertDialog(
                          title: const Text('Original source'),
                          content: SingleChildScrollView(child: SelectableText(item['source'].toString())),
                          actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close'))],
                        )), child: const Text('View source reference')),
                      if (motivationSource046((item['title'] ?? '').toString()) != null)
                        TextButton(onPressed: () => showDialog<void>(context: sheetContext, builder: (ctx) => AlertDialog(
                          title: Text((item['title'] ?? '').toString()),
                          content: SingleChildScrollView(child: SelectableText(motivationSource046((item['title'] ?? '').toString())!)),
                          actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close'))],
                        )), child: const Text('Read quotation and source')),
                    ])),
                ]))),
            Align(alignment: Alignment.centerRight, child: TextButton(
              onPressed: () => Navigator.pop(sheetContext), child: const Text('Done'))),
          ]),
        ))),
    );
  }

  void showAppearance() {
    final options = <(CampusAppearance, IconData, String)>[
      (CampusAppearance.system, Icons.brightness_auto_rounded, 'Follow device'),
      (CampusAppearance.light, Icons.light_mode_rounded, 'Light'),
      (CampusAppearance.dark, Icons.dark_mode_rounded, 'Dark'),
      (
        CampusAppearance.nightComfort,
        Icons.nights_stay_rounded,
        'Night Comfort',
      ),
    ];

    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) {
        return SafeArea(
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.sizeOf(sheetContext).height * 0.8,
            ),
            child: ListView(
              shrinkWrap: true,
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
              children: [
                Text(
                  'Appearance',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox.shrink(),
                const SizedBox(height: 12),
                ...options.map(
                  (option) => ListTile(
                    leading: Icon(option.$2, color: accent),
                    title: Text(option.$3),
                    trailing: widget.appearance == option.$1
                        ? Icon(Icons.check_circle_rounded, color: accent)
                        : null,
                    onTap: () {
                      Navigator.of(sheetContext).pop();
                      widget.onAppearanceChanged(option.$1);
                    },
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final wide = width >= 760;

    final pagePadding = width < 360
        ? 14.0
        : wide
        ? 28.0
        : 18.0;

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1080),
            child: RefreshIndicator(
              onRefresh: () async {
                refreshSummary();
                await refreshMissions();
              },
              child: ListView(
                padding: EdgeInsets.fromLTRB(pagePadding, 18, pagePadding, 32),
                children: [
                  buildHeader(),
                  if (!AuthApi.onlineSessionVerified) Card(child: ListTile(
                    leading: const Icon(Icons.cloud_off_outlined),
                    title: Text(AuthApi.onlineAvailabilityMessage),
                    subtitle: const Text('Your saved academic work is available. Online services require successful verification.'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => openScreen(const Subscription055iScreen()),
                  )),
                  const SizedBox(height: 12),
                  buildAcademicAssistant(),
                  if(widget.active)const SponsorPlacementR70(placement:'home'),
                  const SizedBox(height: 12),
                  Column(children:[buildMissions(),RetentionHomeM03(active:widget.active)]),
                  const SizedBox(height: 18),
                  buildHero(),
                  const SizedBox(height: 18),
                  buildStats(),
                  const SizedBox(height: 18),
                  buildQuickToolsR84(wide),
                  ValueListenableBuilder<bool>(valueListenable:ProgressDeltaR96.conflictChanges,builder:(context,value,child)=>TextButton.icon(onPressed:_reviewProgressR96,icon:const Icon(Icons.sync_outlined),label:Text(CloudSync.progressConflict?'Review progress sync conflict':'Review synced progress'))),
                  const SizedBox(height: 18),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget buildHeader() {
    final brand = Row(children: [
      SizedBox(height: 53, width: 53, child: Image.asset(
        'assets/branding/campus_walk_mark.png', cacheWidth: 192, fit: BoxFit.contain)),
      const SizedBox(width: 12),
      Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Campus Walk', style: TextStyle(color: foreground, fontSize: 22, fontWeight: FontWeight.w900)),
        Text('Your Walkway to Success', style: TextStyle(color: muted, fontSize: 12)),
      ])),
    ]);
    final actions = Wrap(spacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
      Tooltip(message: 'Your check-in streak — tap for the last 7 days', child: TextButton.icon(
        onPressed: showStreakDetails,
        icon: const Icon(Icons.local_fire_department_rounded, color: Color(0xFFFFB74D), size: 23),
        label: Text('$studyStreak', style: TextStyle(color: foreground, fontWeight: FontWeight.w900)))),
      IconButton.filledTonal(tooltip: 'Appearance', onPressed: showAppearance, icon: const Icon(Icons.palette_outlined)),
      IconButton(tooltip: 'Notifications', onPressed: _showNotifications, icon: const Icon(Icons.notifications_none_rounded)),
    ]);
    return LayoutBuilder(builder: (context, constraints) {
      final compact = constraints.maxWidth < 420 || MediaQuery.textScalerOf(context).scale(16) > 20;
      if (compact) {
        return Column(crossAxisAlignment: CrossAxisAlignment.start,
          children: [brand, const SizedBox(height: 4), Align(alignment: Alignment.centerRight, child: actions)]);
      }
      return Row(children: [Expanded(child: brand), actions]);
    });
  }

  Widget buildAcademicAssistant() {
    final now = DateTime.now();
    final hour = now.hour;
    final greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
    final profile = ProfileStorage.load();
    final name = profile.name.trim().isEmpty ? 'scholar' : profile.name.trim().split(' ').first;
    final todaysLectures = LectureStorage.getLectures().where((lecture) => lecture.day == now.weekday).length;
    final today = DateTime(now.year, now.month, now.day);
    final pending = AcademicTaskStorage.all(includeDone: false);
    final tomorrow = DateTime(today.year,today.month,today.day+1);
    final dueToday=pending.where((task){final due=DateTime.tryParse((task['due_at']??'').toString())?.toLocal();return due!=null&&!due.isBefore(today)&&due.isBefore(tomorrow);}).length;
    final unfinished = missions.where((mission) => mission['done'] != true).length;
    // The app never claims to have rescheduled a missed mission unless that
    // rescheduling has actually been persisted by the mission engine.
    return Container(
      padding: const EdgeInsets.all(21),
      decoration: BoxDecoration(
        gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight,
          colors: Theme.of(context).brightness==Brightness.dark ? const [Color(0xFF402A57), Color(0xFF30223F)] : const [Color(0xFFFFFCF7), Color(0xFFF0E4F3)]),
        borderRadius: BorderRadius.circular(25),
        border: Border.all(color: accent.withValues(alpha: 0.40)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [Icon(Icons.auto_awesome_rounded, color: accent), const SizedBox(width: 8),
          Expanded(child: Text('$greeting, $name! 💜',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)))]),
        const SizedBox(height: 8),
        Text('Here is your academic day at a glance.', style: TextStyle(color: muted)),
        const SizedBox(height: 14),
        _assistantLine(Icons.school_outlined, '$todaysLectures ${todaysLectures == 1 ? 'lecture' : 'lectures'} scheduled today'),
        _assistantLine(Icons.event_note_outlined, '$dueToday academic deadlines recorded for today'),
        if (AuthApi.hasAcademicIntelligence) ...[
          _assistantLine(Icons.track_changes_outlined, '$unfinished study mission${unfinished == 1 ? '' : 's'} remaining today'),
          const SizedBox(height: 6),
          Text('Missed a study session? Your next Daily Mission helps you pick up gently. No streak punishment.',
            style: TextStyle(color: muted, fontSize: 12)),
          if(AuthApi.remoteFeatureEnabled('academic_coach')) OutlinedButton.icon(onPressed:()=>_openToolR84(AcademicToolR84.assistant),icon:const Icon(Icons.psychology_outlined),label:const Text('Ask your academic coach')),
          if(AuthApi.remoteFeatureEnabled('academic_coach')) TextButton.icon(onPressed:()=>_openToolR84(AcademicToolR84.catchup),icon:const Icon(Icons.history),label:const Text('Review missed study activities')),
        ],
      ]),
    );
  }

  Widget _assistantLine(IconData icon, String message) => Padding(
    padding: const EdgeInsets.only(bottom: 9),
    child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Icon(icon, size: 19, color: accent), const SizedBox(width: 10),
      Expanded(child: Text(message, style: TextStyle(color: foreground))),
    ]),
  );

  Widget buildHero() {
    if (!AuthApi.hasAcademicIntelligence) {
      return panelBox(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Study at your own pace', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        FilledButton.icon(onPressed: openStudy, icon: const Icon(Icons.play_arrow_rounded), label: const Text('Start studying')),
      ]));
    }
    final progress = missions.isEmpty ? 0.0 : missions.where((m) => m['done'] == true).length / missions.length;
    final completed = missions.isNotEmpty && progress >= 1.0;
    final inProgress = progress > 0 && !completed;

    return Container(
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(25),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF75469A), Color(0xFF482568), Color(0xFF251044)],
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            right: -55,
            top: -75,
            child: Container(
              width: 195,
              height: 195,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Colors.white.withValues(alpha: 0.09),
              ),
            ),
          ),
          Positioned(
            left: -35,
            bottom: -95,
            child: Container(
              width: 180,
              height: 180,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Colors.white.withValues(alpha: 0.06),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(21),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  children: [
                    Icon(
                      Icons.auto_awesome_rounded,
                      size: 17,
                      color: Colors.white,
                    ),
                    SizedBox(width: 7),
                    Text(
                      'MY STUDY PLAN',
                      style: TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w800,
                        fontSize: 12,
                        letterSpacing: 1.1,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 21),
                Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            completed ? 'Today’s goals\nachieved!' : inProgress ? 'Keep the\nmomentum.' : 'Ready for\ntoday?',
                            style: TextStyle(
                              color: Colors.white,
                              fontSize: MediaQuery.sizeOf(context).width < 360 ? 25 : 31,
                              height: 1.13,
                              fontWeight: FontWeight.w900,
                            ),
                          ),
                          const SizedBox(height: 10),
                          Text(
                            '${missions.where((m) => m['done'] == true).length} of ${missions.length} missions completed',
                            style: const TextStyle(
                              color: Color(0xFFF0E8FF),
                              fontSize: 12,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 10),
                    SizedBox(
                      width: MediaQuery.sizeOf(context).width < 360 ? 76 : 98,
                      height: MediaQuery.sizeOf(context).width < 360 ? 76 : 98,
                      child: CampusProgress056(value: progress, color: Colors.white),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton.icon(
                    onPressed: openStudy,
                    style: FilledButton.styleFrom(
                      backgroundColor: mint,
                      foregroundColor: const Color(0xFF202037),
                    ),
                    icon: const Icon(Icons.play_arrow_rounded),
                    label: Text(completed ? 'Study something else' : inProgress ? 'Continue studying' : 'Start studying'),
                  ),
                ),
                if (completed) ...[
                  const SizedBox(height: 8),
                  SizedBox(width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: showTodayProgress,
                      icon: const Icon(Icons.assessment_outlined),
                      label: const Text('View today’s progress'),
                      style: OutlinedButton.styleFrom(foregroundColor: Colors.white,
                        side: const BorderSide(color: Colors.white70)),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget buildStats() {
    return LayoutBuilder(
      builder: (context, constraints) {
        const gap = 12.0;

        final columns = constraints.maxWidth < 300 || MediaQuery.textScalerOf(context).scale(16) > 20 ? 1 : 2;
        final tileWidth = (constraints.maxWidth - gap * (columns - 1)) / columns;

        return Wrap(
          spacing: gap,
          runSpacing: gap,
          children: [
            SizedBox(
              width: tileWidth,
              child: buildStat(
                Icons.menu_book_rounded,
                'Courses',
                '$courseCount',
                'Registered',
                const Color(0xFFAF8BFF),
              ),
            ),
            SizedBox(
              width: tileWidth,
              child: buildStat(
                Icons.school_rounded,
                'Credit units',
                '$totalUnits',
                'This semester',
                const Color(0xFFFFD27B),
              ),
            ),
            SizedBox(
              width: tileWidth,
              child: buildStat(
                Icons.calendar_month_rounded,
                'Lectures',
                '$lectureCount',
                'Weekly schedule',
                const Color(0xFFA8F0D0),
              ),
            ),
            SizedBox(
              width: tileWidth,
              child: buildStat(
                Icons.event_note_rounded,
                'Deadlines',
                '$deadlinesThisWeek',
                'Due this week',
                const Color(0xFFFF9EAC),
              ),
            ),
          ],
        );
      },
    );
  }

  Widget buildStat(
    IconData icon,
    String label,
    String value,
    String caption,
    Color highlight,
  ) {
    return InkWell(
      onTap: () {
        if (label == 'Courses' || label == 'Credit units') {
          openScreen(const CoursesScreen());
        } else if (label == 'Lectures') {
          openScreen(const LectureTimetableScreen());
        } else if (label == 'Deadlines') {
          openScreen(const AcademicPlannerScreen());
        }
      },
      borderRadius: BorderRadius.circular(21),
      child: Container(
      constraints: const BoxConstraints(minHeight: 146),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: panel,
        borderRadius: BorderRadius.circular(21),
        border: Border.all(color: accent.withValues(alpha: 0.09)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: highlight.withValues(alpha: isDark ? 0.16 : 0.20),
              borderRadius: BorderRadius.circular(11),
            ),
            child: Icon(icon, color: isDark ? highlight : accent, size: 20),
          ),
          const SizedBox(height: 12),
          Text(
            value,
            style: TextStyle(
              color: foreground,
              fontSize: 27,
              fontWeight: FontWeight.w900,
              height: 1,
            ),
          ),
          const SizedBox(height: 5),
          Text(
            label,
            style: TextStyle(
              color: foreground,
              fontSize: 13,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 3),
          Text(
            caption,
            style: TextStyle(color: muted, fontSize: 11),
          ),
        ],
      ),
    ));
  }

  Future<void> _openToolR84(AcademicToolR84 tool) async {
    if(!AuthApi.hasUsableAccess || !widget.active) return;
    if(tool == AcademicToolR84.start) { await openStudy(); return; }
    if(tool == AcademicToolR84.quick) {
      if(!AuthApi.hasAcademicIntelligence) { await openScreen(const Subscription055iScreen()); return; }
      await _quickStudy(); return;
    }
    if(tool == AcademicToolR84.gpa) {
      await showModalBottomSheet<void>(context: context, isScrollControlled: true, showDragHandle: true,
        builder: (_) => const BasicCgpaCalculator()); return;
    }
    final Widget screen = switch(tool) {
      AcademicToolR84.courses => const CoursesScreen(),
      AcademicToolR84.timetable => const LectureTimetableScreen(),
      AcademicToolR84.planner => const AcademicPlannerScreen(),
      AcademicToolR84.notes => const SmartNotesScreen(),
      AcademicToolR84.recall => const RecallHistoryScreen(),
      AcademicToolR84.cgpa => const CgpaSimulatorScreen(),
      AcademicToolR84.report => const AcademicReportScreen(),
      AcademicToolR84.assistant => const AcademicAssistantScreenR90(),
      AcademicToolR84.autopilot => const AcademicCoachM02(),
      AcademicToolR84.tomorrow => const AcademicCoachM02(initialTomorrow:true),
      AcademicToolR84.catchup => const AcademicIntelligenceM02(initialSection:0,openRecovery:true),
      AcademicToolR84.mastery => const AcademicCoachM02(initialTab:1),
      AcademicToolR84.practice => const AcademicCoachM02(initialTab:2),
      AcademicToolR84.rescue => const AcademicIntelligenceM02(initialSection:0),
      AcademicToolR84.mistakes => const AcademicIntelligenceM02(initialSection:1),
      AcademicToolR84.comeback => const AcademicIntelligenceM02(initialSection:2),
      AcademicToolR84.materials => const SharedMaterials034e(),
      AcademicToolR84.questions => const InstitutionalQuestionsM02(),
      AcademicToolR84.growth => const GrowthM03Screen(),
      AcademicToolR84.allowances => const AcademicAllowancesM24(),
      _ => throw StateError('Unexpected academic route'),
    };
    await openScreen(screen);
  }
  Future<void> _allToolsR84() async {
    final epoch = AuthApi.sessionGeneration;
    final selected = await Navigator.of(context).push<AcademicToolR84>(MaterialPageRoute<AcademicToolR84>(
      builder: (_) => const AcademicDirectoryR84()));
    if (mounted && widget.active && epoch == AuthApi.sessionGeneration && selected != null) {
      await _openToolR84(selected);
    }
  }
  Widget buildQuickToolsR84(bool wide) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Row(children:[Expanded(child:Text('Academic tools',style:Theme.of(context).textTheme.titleLarge)),TextButton(onPressed:_allToolsR84,child:const Text('More tools'))]),
    const SizedBox(height:8),
    LayoutBuilder(builder: (context, constraints) {
      final columns = constraints.maxWidth < 300 || MediaQuery.textScalerOf(context).scale(16)>20 ? 1 : wide ? 3 : 2;
      final width = (constraints.maxWidth - (columns-1)*8)/columns;
      return Wrap(spacing:8, runSpacing:8, children: [
        for(final tool in (AuthApi.hasUnlimitedAcademicUsage?_pinnedTools:_defaultQuickTools))
          SizedBox(width:width, child: Card(margin:EdgeInsets.zero, clipBehavior:Clip.antiAlias,
            child: InkWell(onTap:()=>_openToolR84(tool),child:Padding(padding:const EdgeInsets.all(14),
              child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Icon(tool.icon,color:Theme.of(context).colorScheme.primary),
                const SizedBox(height:8),Text(tool.label,style:Theme.of(context).textTheme.titleSmall)]))))),
      ]);
    }),
    if(AuthApi.hasUnlimitedAcademicUsage) Align(alignment:Alignment.centerRight,child:TextButton.icon(onPressed:_choosePinnedToolsR84,icon:const Icon(Icons.push_pin_outlined),label:const Text('Customize quick tools'))),
    const SizedBox(height:8),
  ]);

  Widget buildMissions() {
    if (!AuthApi.hasAcademicIntelligence) {
      return panelBox(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Daily missions', style: Theme.of(context).textTheme.titleLarge),
        const Text('Daily planning is currently unavailable. Your basic study tools and saved records remain available.'),
        OutlinedButton(onPressed: () => openScreen(const Subscription055iScreen()), child: const Text('View Plus access')),
        OutlinedButton(onPressed:()=>openScreen(const GrowthM03Screen()),child:const Text('Personal study challenges')),
      ]));
    }
    final progress = missions.isEmpty ? 0.0 : missions.where((m) => m['done'] == true).length / missions.length;

    return panelBox(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Daily missions',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              Semantics(label:'Daily mission completion ${(progress * 100).round()} percent',child:SizedBox(width:60,height:60,child:Stack(alignment:Alignment.center,children:[SizedBox.expand(child:CircularProgressIndicator(value:progress,strokeWidth:5,color:accent,backgroundColor:subtle)),Text('${(progress*100).round()}%',style:TextStyle(color:foreground,fontWeight:FontWeight.w800,fontSize:13))]))),
            ],
          ),
          const SizedBox(height: 5),
          Text(
            'Small actions based on your courses, deadlines, weak topics and unfinished work.',
            style: TextStyle(color: muted, fontSize: 12),
          ),
          const SizedBox(height:12),
          FilledButton.icon(onPressed:()=>openScreen(const AcademicCoachM02()),icon:const Icon(Icons.auto_awesome),label:const Text('Plan my day')),
          TextButton.icon(onPressed:()=>openScreen(const GrowthM03Screen()),icon:const Icon(Icons.flag_outlined),label:const Text('Personal study challenges')),
          const SizedBox(height: 13),
          ...List.generate(
            missions.length,
            (index) => CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              dense: true,
              value: missions[index]['done'] == true,
              title: Text(
                missions[index]['title'] as String,
                style: TextStyle(color: foreground, fontSize: 13),
              ),
              secondary: IconButton(
                tooltip: 'Open mission',
                icon: const Icon(Icons.chevron_right),
                onPressed: () => openMission(missions[index]),
              ),
              onChanged: (checked) => toggleMission(index, checked == true),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            missions.isEmpty ? 'Add a course or deadline to see personal priorities.' : 'Saved on this device · No forced timer or penalty for missed work',
            style: TextStyle(color: muted, fontSize: 11),
          ),
        ],
      ),
    );
  }



  Widget panelBox({required Widget child}) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: panel,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: accent.withValues(alpha: 0.08)),
      ),
      child: child,
    );
  }
}
