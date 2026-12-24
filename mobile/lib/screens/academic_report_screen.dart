import 'academic_assistant_r90.dart';
import '../services/lesson_notes_storage.dart';
import '../services/academic_brain_r89.dart';
import '../services/academic_assistant_r90.dart';
import '../services/academic_m02_rules.dart';
import '../services/academic_insights_r88.dart';
import '../services/course_storage.dart';
import '../widgets/sponsor_placement_r70.dart';
import 'academic_allowances_m24.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../services/revision_m02.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/academic_quota_m24.dart';
import '../widgets/study_visual_m08.dart';
import '../services/academic_task_storage.dart';
import '../services/recall_storage.dart';
import '../services/study_mission_storage.dart';
import '../services/study_session_storage.dart';
import '../services/auth_api.dart';
import '../services/academic_autopilot_m02.dart';
import '../services/activity_forecast_r101.dart';
import '../services/academic_m02_storage.dart';
import 'academic_coach_m02.dart';
import '../widgets/campus_feedback056.dart';

class AcademicReportScreen extends StatefulWidget {
  const AcademicReportScreen({super.key});
  @override
  State<AcademicReportScreen> createState() => _AcademicReportScreenState();
}

class _AcademicReportScreenState extends State<AcademicReportScreen> {
  final account = AuthApi.account?['id'];
  final generation = AuthApi.sessionGeneration;
  bool get permitted => account != null && account == AuthApi.account?['id'] && generation == AuthApi.sessionGeneration && AuthApi.hasAcademicIntelligence;
  bool loading = true;
  bool exporting=false;
  Future<void> _exportReport(String text) async {
    if(exporting||!permitted)return;setState(()=>exporting=true);
    try{await AcademicQuotaM24.use('report_export');if(!mounted||!permitted)return;await Clipboard.setData(ClipboardData(text:text));if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Academic report copied. Choose where to share it.')));}
    catch(e){if(mounted)showAcademicAllowanceNotice(context,e);}
    finally{if(mounted)setState(()=>exporting=false);}
  }
  List<Map<String, dynamic>> sessions = [];
  List<Map<String, dynamic>> reviews = [];
  List<Map<String, dynamic>> tasks = [];
  List<Map<String,dynamic>> mockAttempts=[], courseRecords=[], noteRecords=[], privateQuestions=[];
  Map<String,dynamic> reviewBank={},graphSettings={},interventions={};

  @override
  void initState() { super.initState(); _refresh(); }

  Future<void> _refresh() async {
    await StudySessionStorage.initialize();
    await RecallStorage.initialize();
    await AcademicTaskStorage.initialize();
    await CourseStorage.initialize();
    await StudyMissionStorage.initialize();await LessonNotesStorage.initialize();
    if (!mounted || !permitted) return;
    Map<String,dynamic> practice={};
    Map<String,dynamic> bank={},graph={},feedback={};
    try {practice=await AcademicM02Storage.read('practice',generation);bank=await AcademicM02Storage.read('bank',generation);graph=await AcademicM02Storage.read('brain_links',generation);feedback=await AcademicM02Storage.read('brain_interventions_r90',generation);} catch (_) { /* Existing report remains available. */ }
    if (!mounted || !permitted) return;
    setState(() {
      sessions = StudySessionStorage.all();
      reviews = RecallStorage.all();
      tasks = AcademicTaskStorage.all();
      mockAttempts=RevisionM02.attempts(practice);noteRecords=LessonNotesStorage.all();privateQuestions=AcademicM02Rules.maps(practice['questions']);
      reviewBank=bank;graphSettings=graph;interventions=feedback;courseRecords=CourseStorage.getCourses().map((c)=>c.toMap()).toList();
      loading = false;
    });
  }

  Widget _metric(String title, String value, String description) => Card(
    child: Padding(padding: const EdgeInsets.all(14), child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [Text(value, style: Theme.of(context).textTheme.headlineSmall),
        const SizedBox(height: 3), Text(title, style: const TextStyle(fontWeight: FontWeight.bold)),
        const SizedBox(height: 4), Text(description, style: Theme.of(context).textTheme.bodySmall)],
    )),
  );

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'academic_report',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if (!permitted) return Scaffold(appBar:AppBar(title:const Text('Weekly Academic Report'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Weekly Academic Report", steps: ["Open the report with verified academic access.", "Review your local study activity and topics.", "Review revisions due and the suggested next priorities."])))),body:const Center(child:Text('Verify academic access.')));
    final forecastNow=DateTime.now();
    final activeCourses=AcademicBrainR89.activeCourseIds(courseRecords);
    final forecast=AcademicAutopilotM02.studyForecast(sessions,forecastNow,historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),activeCourseIds:activeCourses);
    final now=DateTime.now(),local=now.toLocal();
    final days=AuthApi.hasUnlimitedAcademicUsage?7:AcademicQuotaM24.allowance('insight_history_days',14).clamp(0,7).toInt();
    final cutoff=DateTime(local.year,local.month,local.day-days+1);
    bool known(Map<String,dynamic> r)=>AcademicBrainR89.live(r)&&(activeCourses.contains(AcademicBrainR89.text(r['course_id']))||AcademicBrainR89.text(r['course_id']).isEmpty);
    final report=AcademicInsightsR88.weeklyEvidence(sessions:sessions,recall:AuthApi.remoteFeatureEnabled('recall')?reviews:[],attempts:AuthApi.remoteFeatureEnabled('questions')?mockAttempts:[],tasks:AuthApi.remoteFeatureEnabled('planner')?tasks:[],active:activeCourses,now:now,historyDays:days);
    final currentSessions=days==0?<Map<String,dynamic>>[]:AcademicInsightsR88.timed(sessions,now,cutoff).where((r)=>known(r)&&(r['timed_minutes'] as int)>0).toList();
    final brain=AuthApi.hasUnlimitedAcademicUsage&&AuthApi.remoteFeatureEnabled('academic_coach')?AcademicAssistantR90.withFeedback(AcademicBrainR89.memory(courses:courseRecords,tasks:AuthApi.remoteFeatureEnabled('planner')?tasks:[],sessions:sessions,recall:AuthApi.remoteFeatureEnabled('recall')?reviews:[],attempts:AuthApi.remoteFeatureEnabled('questions')?mockAttempts:[],bank:AuthApi.remoteFeatureEnabled('recall')?reviewBank:{},now:now,historyDays:null,notes:AuthApi.remoteFeatureEnabled('smart_notes')?noteRecords:[],questions:AuthApi.remoteFeatureEnabled('questions')?privateQuestions:[],links:AuthApi.remoteFeatureEnabled('smart_notes')&&AuthApi.remoteFeatureEnabled('planner')?AcademicM02Rules.maps(graphSettings['links']):[]),interventions,now,null):<String,dynamic>{};
    final courseInsights=AcademicM02Rules.maps(brain['courses']);
    final weeklyMocks=days==0||!AuthApi.remoteFeatureEnabled('questions')?<Map<String,dynamic>>[]:AcademicInsightsR88.distinct(mockAttempts,'created_at',now,cutoff,strictIdentity:true).where((a)=>AcademicBrainR89.live(a)&&AcademicM02Rules.maps(a['results']).any(known)).toList();
    final mastery=AcademicM02Rules.maps(brain['mastery']);
    final weak=mastery.where((r)=>r['needs_review']==true).toList();
    final circleSessions = currentSessions.where((s) => (s['id']??'').toString().startsWith('circle-session-')).toList();
    final circleMinutes=AcademicInsightsR88.minutes(circleSessions);
    final topics = currentSessions.map((session) => session['topic']?.toString() ?? '')
      .where((topic) => topic.trim().isNotEmpty).toSet();
    final due=RevisionM02.dueItems(AuthApi.remoteFeatureEnabled('recall')?reviews.where(AcademicBrainR89.live).toList():[],AuthApi.hasUnlimitedAcademicUsage&&AuthApi.remoteFeatureEnabled('academic_coach')&&AuthApi.remoteFeatureEnabled('questions')?mockAttempts.where(AcademicBrainR89.live).toList():[],AuthApi.remoteFeatureEnabled('recall')?reviewBank:{},now,includeMaintenance:true).where((r)=>AcademicBrainR89.live(r)&&(AcademicBrainR89.text(r['course_id']).isEmpty||activeCourses.contains(AcademicBrainR89.text(r['course_id'])))).length;
    return Scaffold(
      appBar: AppBar(title: const Text('Weekly Academic Report'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Weekly Academic Report", steps: ["Open the report with verified academic access.", "Review your local study activity and topics.", "Review revisions due and the suggested next priorities."])))),
      body: loading ? const CampusLoading056(label: 'Loading your local report…') :
        RefreshIndicator(onRefresh: _refresh, child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32), children: [
            const StudyHeroM08(title:'Your week in review',subtitle:'See your actual learning progress and choose your next priorities.',icon:Icons.insights_outlined,eyebrow:'ACADEMIC REPORT'),
            const SponsorPlacementR70(placement:'weekly_report'),
            if(AuthApi.remoteFeatureEnabled('academic_coach')) OutlinedButton.icon(onPressed:()async{if(!permitted)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicAssistantScreenR90()));if(mounted&&permitted)await _refresh();},icon:const Icon(Icons.psychology_outlined),label:const Text('Discuss your progress with the academic coach')),
            OutlinedButton.icon(onPressed:exporting?null:()=>_exportReport('Campus Walk — weekly academic report\n${AcademicInsightsR88.weeklyEvidenceText(report)}\nRevisions due: $due'),icon:const Icon(Icons.copy_outlined),label:const Text('Copy report for sharing')),
            const SizedBox(height: 6),
            const Text('Activity and self-assessments, never invented mastery scores.'),
            const SizedBox(height: 14),
            _metric('Timed study sessions', '${report['sessions']}', 'Recorded timed learning activities only'),
            _metric('Recorded study time', '${report['minutes']} minutes', 'Only time actually tracked with the optional timer'),
            _metric('Study Circle participation', '${circleSessions.length} sessions · $circleMinutes min', 'Included in total study time; only locally recorded confirmed sessions'),
            _metric('Recall records', '${report['recalls']}', 'Self-rated answers, not verified scores'),
            _metric('Completed academic tasks', '${report['completed_tasks']}', 'Tasks marked complete, not proof of a grade'),
            _metric('Scored practice', report['scored']==0?'Unknown':'${report['correct']}/${report['scored']}', 'Recorded practice answers only; not official grades'),
            _metric('Timed-study streak', '${report['streak']} days', 'Consecutive recorded timed-study days within this report window'),
            const Text('Official grades are not available in this report. Generated explanations and saved CGPA scenarios are not grades or achievements.'),
            StudyPanelM08(title:'Recorded achievements this week',icon:Icons.emoji_events_outlined,children:[if((report['achievements'] as List).isEmpty)const Text('No activity milestone supported by the available records yet.'),for(final a in report['achievements'] as List)Text(a.toString()),const Text('Local activity milestones, not university awards or certificates.')]),
            _metric('Revisions due', '$due', 'Available when you are ready — no penalty for delays'),
            if(!AuthApi.hasUnlimitedAcademicUsage && forecast!=null) StudyPanelM08(title:'Study outlook',icon:Icons.trending_up_rounded,children:[Text('Last completed week: ${forecast['recent_minutes']} recorded minutes.'),const Text('Based on completed timed sessions, not a grade prediction.')]),
            if(AuthApi.hasUnlimitedAcademicUsage) ...[
            if(forecast!=null)StudyPanelM08(title:'Your study momentum',icon:Icons.trending_up_rounded,children:[Text('Last 7 completed days: ${forecast['recent_minutes']} min · previous 7: ${forecast['prior_minutes']} min'),Text(ActivityForecastR101.explanation(forecast)),Text('Descriptive recent-weighted pace: ${forecast['recent_weighted_minutes']} min/week · recorded weekly totals: ${forecast['observed_week_low']}–${forecast['observed_week_high']} min.'),Text('Active days last week: ${forecast['recent_active_days']}/7. ${forecast['recent_minutes']! < forecast['prior_minutes']! ? 'Try smaller, consistent blocks and review unfinished tasks.' : 'Maintain a sustainable routine and prioritize weak topics.'}'),const Text('Recorded activity only, not a grade prediction or guaranteed result.')])else const StudyNoticeM08(message:'Record timed learning on at least three days to see your study trend. A validated forecast needs at least 10 complete weeks of evidence.',icon:Icons.trending_up),
            if(AuthApi.remoteFeatureEnabled('academic_coach')) StudyPanelM08(title:'Course-by-course intelligence',icon:Icons.school_outlined,children:[
              const Text('Priorities are based on actual deadlines, reviews and recorded activity — not predicted grades.'),
              if(courseInsights.isEmpty)const Text('Add courses to receive course-specific coaching.'),
              for(final c in courseInsights.take(20)) ListTile(title:Text('${c['course_code']} — ${c['status']}'),subtitle:Text('${c['weekly_minutes']} min this week · ${c['weak_topics']} weak topics · ${c['due_items']} reviews due\n${(c['reasons'] as List).join(' · ')}\n${c['next_action']}\n${(c['outlook_signals'] as List).join(' · ')}\n${c['activity_forecast_explanation']}${c['feedback_preferred_minutes']==null?'':'\nRecorded preference: ${c['feedback_preferred_minutes']} min'}${c['feedback_preferred_routine'] is String?'\nCompleted trials: ${AcademicAssistantR90.routineLabel(c['feedback_preferred_routine'] as String)} (advisory)':''}'),onTap:()async{if(!permitted||!AuthApi.remoteFeatureEnabled('academic_coach'))return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>AcademicAssistantScreenR90(initialCourseId:c['course_id'].toString())));if(mounted&&permitted)await _refresh();}),
              if(courseInsights.length>20)const Text('See further course priorities in Academic Autopilot.'),
            ]),
            _metric('Private mock attempts','${weeklyMocks.length}','Based on your saved answer keys; not university grades.'),
            if(AuthApi.remoteFeatureEnabled('academic_coach')) ...[
            _metric('Topics recommended for revision','${weak.length}','Available historical evidence, not inferred from study time.'),
            for(final r in weak.take(5))ListTile(dense:true,title:Text(r['topic'].toString()),subtitle:Text('${r['correct_count']}/${r['scored_count']} scored correct · ${r['hard_count']} difficult recall ratings')),
            OutlinedButton(onPressed:()async{if(!permitted)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicCoachM02()));if(mounted&&permitted)await _refresh();},child:const Text('Open Academic Autopilot')),
            ],
            ] else const Padding(padding:EdgeInsets.all(12),child:Text('Plus adds personalized weak-topic analysis. Your practice history is always available.')),
            const SizedBox(height: 18),
            Text('Topics you studied', style: Theme.of(context).textTheme.titleMedium),
            if (topics.isEmpty) const Padding(padding: EdgeInsets.all(12), child: Text('No finished topics recorded this week.')),
            for (final topic in topics) ListTile(dense: true, leading: const Icon(Icons.menu_book_outlined), title: Text(topic)),
            const SizedBox(height: 12),
            Text('Next gentle priorities', style: Theme.of(context).textTheme.titleMedium),
            for (final mission in StudyMissionStorage.today())
              ListTile(dense: true, leading: const Icon(Icons.checklist_outlined), title: Text(mission['title']?.toString() ?? '')),
            const SizedBox(height: 16),
            const Text('Consistency, confidence and retention are distinct. A Good rating is self-reported understanding, not a university grade.'),
          ],
        )),
    );
  }
}
