import 'dart:convert';
import 'academic_assistant_r90.dart';
import 'academic_brain_r89.dart';
import 'academic_insights_r88.dart';
import 'revision_m02.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'academic_mission_planner.dart';
import 'academic_task_storage.dart';
import 'course_storage.dart';
import 'lecture_storage.dart';
import 'recall_session_storage.dart';
import 'recall_storage.dart';
import 'study_session_storage.dart';
import 'lesson_notes_storage.dart';
import 'campus_pulse_calculator.dart';
import 'academic_progress_engine.dart';
import 'academic_autopilot_m02.dart';
import 'academic_quota_m24.dart';
import 'academic_m02_storage.dart';
import 'academic_m02_rules.dart';
import 'auth_api.dart';

/// M04-C: real-record-based, gentle missions. Old missions stay archived in
/// the existing Hive box. No timer quota, invented tasks, or penalty for skips.
class StudyMissionStorage {
  StudyMissionStorage._();
  static const boxName = 'campus_study_missions_v1';
  static Box<dynamic>? _box;

  static Future<void> initialize() async {
    if (_box == null || !_box!.isOpen) _box = await Hive.openBox<dynamic>(boxName);
    await CourseStorage.initialize();await LectureStorage.initialize();
    await AcademicTaskStorage.initialize();
    await StudySessionStorage.initialize();
    try{await LessonNotesStorage.initialize();}catch(_){/* Private notes remain unavailable until secure recovery; other local tools stay usable. */}
    await RecallStorage.initialize();
    await RecallSessionStorage.initialize();
    try {await AcademicM02Storage.initialize();} catch (_) { /* Optional local intelligence storage can be reopened later. */ }
  }

  static Box<dynamic> get _db {
    final box = _box;
    if (box == null || !box.isOpen) throw StateError('Study missions storage not initialized');
    return box;
  }

  static String dayKey([DateTime? now]) {
    final day = now ?? DateTime.now();
    return '${day.year.toString().padLeft(4, '0')}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}';
  }

  static String _key(String date) => AccountScope.key('missions::$date');

  static List<Map<String, dynamic>> _read(String date) {
    final raw = _db.get(_key(date));
    if (raw is! List) return [];
    return raw.whereType<Map>().map((record) => Map<String, dynamic>.from(record)).toList();
  }

  // Keep historical records but never project a revoked source into a live plan.
  static bool _visibleMission(Map<String,dynamic> row) {
    final kind=row['kind'];
    final courseId=row['course_id']?.toString()??'';
    if(courseId.isNotEmpty&&(!AuthApi.remoteFeatureEnabled('courses')||!CourseStorage.getCourses().any((c)=>c.id==courseId)))return false;
    final feature=switch(kind){'note'=>'smart_notes','recall'||'due'=>'recall','task'=>'planner','m02_review'=>'academic_coach','m02_rescue'||'m02_comeback'=>'exam_rescue',_=>'study'};
    return AuthApi.remoteFeatureEnabled(feature);
  }

  /// Only actual saved mission records, never generated suggestions or a write.
  static List<Map<String,dynamic>> planningHistory(DateTime now) => [
    for(var offset=0;offset<14;offset++)
      ..._read(dayKey(DateTime(now.year,now.month,now.day-offset))).where((m)=>_visibleMission(m)&&m['id'] is String&&(m['id'] as String).startsWith('${dayKey(DateTime(now.year,now.month,now.day-offset))}::'))
  ];

  static List<Map<String, dynamic>> today() {
    if (!AuthApi.hasAcademicIntelligence) return [];
    final saved = _read(dayKey());
    if (saved.isNotEmpty && saved.every((record) => record['version'] == 2)) return saved.where(_visibleMission).toList();
    return suggestionsFor(DateTime.now());
  }

  static List<Map<String, dynamic>> suggestionsFor(DateTime day, {bool advancedPlan=false, int max=3, DateTime? observedAt, String? selectedCourseId}) {
    if (!AuthApi.hasAcademicIntelligence) return [];
    final date = dayKey(day);
    final candidates = <Map<String, dynamic>>[];
    // A single account-local course snapshot per calculation; do not cache across writes.
    final courses = CourseStorage.getCourses();
    final observationNow=observedAt??DateTime.now();
    final recallHistory=AuthApi.remoteFeatureEnabled('recall')?RecallStorage.all().where(AcademicBrainR89.live).toList():<Map<String,dynamic>>[];
    final sessionHistory=StudySessionStorage.all();
    final noteHistory=AuthApi.remoteFeatureEnabled('smart_notes')&&LessonNotesStorage.available?LessonNotesStorage.all():<Map<String,dynamic>>[];
    final courseById = {for (final course in courses) course.id: course};
    void add(String id, String title, String kind, int priority, {
      String courseId = '', String courseName = '', String courseCode = '', String refId = '', String? deadlineAt, String? taskKind}) {
      candidates.add(<String, dynamic>{
        'id': '$date::$id', 'title': title, 'kind': kind, 'priority': priority,
        'course_id': courseId, 'course_name': courseName, 'course_code': courseCode,
        'ref_id': refId, 'deadline_at':?deadlineAt, 'task_kind':?taskKind, 'done': false, 'minutes': 0, 'version': 2,
      });
    }

    for (final task in AcademicTaskStorage.all(includeDone: false).where(AcademicBrainR89.live)) {
      final due = DateTime.tryParse((task['due_at'] ?? '').toString())?.toLocal();
      if (due == null) continue;
      final priority = AcademicMissionPlanner.urgency(due, day);
      if (priority <= 0) continue;
      final kind = (task['kind'] ?? 'assignment').toString();
      if ({'exam','test'}.contains(kind) && due.isBefore(DateTime(day.year,day.month,day.day))) continue;
      final action = kind == 'exam' ? 'Prepare for' : 'Work on';
      add('task::${task['id']}', '$action ${task['title']}', 'task', priority,
        refId: (task['id'] ?? '').toString(), deadlineAt:due.toIso8601String(), taskKind:kind,
        courseId: (task['course_id'] ?? '').toString(),
        courseName: (task['course_name'] ?? '').toString(),
        courseCode: (task['course_code'] ?? '').toString());
    }

    for (final session in (AuthApi.remoteFeatureEnabled('recall')?RecallSessionStorage.all():<Map<String,dynamic>>[])) {
      final rawQuestions = session['questions'];
      final rawCompleted = session['completed_indices'];
      final rawSkipped = session['skipped_indices'];
      final total = rawQuestions is List ? rawQuestions.length : 0;
      final completed = rawCompleted is List ? rawCompleted.length : 0;
      final skipped = rawSkipped is List ? rawSkipped.length : 0;
      if (total == 0 || completed + skipped >= total) continue;
      final topic = (session['topic'] ?? '').toString().trim();
      add('recall::${session['session_id']}', 'Continue recall${topic.isEmpty ? '' : ': $topic'}', 'recall', 72,
        refId: (session['session_id'] ?? '').toString(),
        courseId: (session['course_id'] ?? '').toString(),
        courseName: (session['course_name'] ?? '').toString(),
        courseCode: (session['course_code'] ?? '').toString());
    }

    final dueGrouped = <String, Map<String, dynamic>>{};

    final cutoff=dayKey(day)==dayKey(observationNow)?observationNow:DateTime(day.year,day.month,day.day,23,59,59);
    Map<String,dynamic> savedBank={};
    try{savedBank=AcademicM02Storage.cached('bank',AuthApi.sessionGeneration);}catch(_){/* Base recall history remains available. */}
    for (final item in RevisionM02.dueItems(recallHistory,[],savedBank,observationNow,includeMaintenance:true,dueBy:cutoff)) {
      final courseId = (item['course_id'] ?? '').toString();
      final group = courseId.isEmpty ? (item['topic'] ?? '').toString() : courseId;
      dueGrouped.putIfAbsent(group, () => item);
    }
    for (final item in dueGrouped.entries) {
      final record = item.value;
      final courseName = (record['course_name'] ?? '').toString();
      final topic = (record['topic'] ?? '').toString();
      add('due::${item.key}', 'Review due questions: ${courseName.isEmpty ? topic : courseName}', 'due', 86,
        refId: item.key, courseId: (record['course_id'] ?? '').toString(),
        courseName: courseName, courseCode: (record['course_code'] ?? '').toString());
    }

    for (final lecture in LectureStorage.getLectures()) {
      final offset = (lecture.day - day.weekday + 7) % 7;
      if (offset > 2) continue;
      final course = courseById[lecture.courseId];
      final name = course?.title ?? lecture.manualCourseTitle;
      final code = course?.code ?? lecture.manualCourseCode;
      if (name.trim().isEmpty && code.trim().isEmpty) continue;
      add('lecture::${lecture.id}', 'Prepare for ${name.isEmpty ? code : name}', 'study', 40 - offset * 8,
        courseId: lecture.courseId, courseName: name, courseCode: code, refId: lecture.id);
    }

    for (final note in noteHistory.where(AcademicBrainR89.live).take(5)) {
      final id = (note['id'] ?? '').toString();
      final title = (note['title'] ?? '').toString().trim();
      final updated = DateTime.tryParse((note['updated_at'] ?? '').toString())?.toLocal();
      if (id.isEmpty || title.isEmpty || updated == null ||
          updated.isBefore(day.subtract(const Duration(days: 7))) ||
          (note['text'] ?? '').toString().trim().length < 20) {
        continue;
      }
      add('note::$id', 'Review notes: $title', 'note', 34, refId: id,
        courseId: (note['course_id'] ?? '').toString(),
        courseName: (note['course_name'] ?? '').toString(),
        courseCode: (note['course_code'] ?? '').toString());
    }

    for (final record in sessionHistory.where(AcademicBrainR89.live).take(6)) {
      final topic = (record['topic'] ?? '').toString();
      if (topic.isEmpty) continue;
      final dateText = (record['finished_at'] ?? '').toString();
      final finished = DateTime.tryParse(dateText)?.toLocal();
      if (finished == null || finished.isAfter(observationNow) || finished.isBefore(day.subtract(const Duration(days: 7)))) continue;
      add('study::${record['id']}', 'Revisit $topic', 'study', 30,
        courseId: (record['course_id'] ?? '').toString(),
        courseName: (record['course_name'] ?? '').toString(),
        courseCode: (record['course_code'] ?? '').toString());
    }

    for (final course in courses) {
      add('explore::${course.id}', 'Explore ${course.title}', 'study', 10,
        courseId: course.id, courseName: course.title, courseCode: course.code);
    }
    // Free retains basic real-record missions. Plus automatically integrates advanced evidence.
    if (AuthApi.hasUnlimitedAcademicUsage || advancedPlan) {
      var weak=<Map<String,dynamic>>[];
      var coaching=<Map<String,dynamic>>[];
      if (AuthApi.remoteFeatureEnabled('academic_coach')) {
      try {
        final state=AcademicM02Storage.cached('practice',AuthApi.sessionGeneration);
        final evidenceNow=observationNow;
        final bank=AcademicM02Storage.cached('bank',AuthApi.sessionGeneration);
        weak=AcademicInsightsR88.topicEvidence(recallHistory,RevisionM02.adaptiveAttempts(state),bank,evidenceNow,historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14));
        final observed=observationNow;
        final cutoff=dayKey(day)==dayKey(observed)?observed:DateTime(day.year,day.month,day.day,23,59,59);
        final history=AuthApi.hasUnlimitedAcademicUsage?DateTime.utc(1970):observed.subtract(Duration(days:AcademicQuotaM24.allowance('insight_history_days',14)));
        final scopedRecall=AcademicInsightsR88.distinct(recallHistory,'created_at',observed,history);
        final scopedAttempts=AcademicInsightsR88.distinct(RevisionM02.adaptiveAttempts(state),'created_at',observed,history);
        final due=RevisionM02.dueTopics(scopedRecall,scopedAttempts,bank,observed,includeMaintenance:true,dueBy:cutoff);
        coaching=AcademicM02Rules.maps(AcademicBrainR89.memory(courses:courses.map((c)=>c.toMap()).toList(),tasks:AcademicTaskStorage.all(),sessions:sessionHistory,recall:scopedRecall,attempts:scopedAttempts,bank:bank,now:observed,historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),notes:noteHistory,questions:AcademicM02Rules.maps(state['questions']),links:AcademicM02Rules.maps(AcademicM02Storage.cached('brain_links',AuthApi.sessionGeneration)['links']))['courses']);
        final keys=due.where((r)=>r['difficult']==true).map(AcademicAutopilotM02.topicKey).toSet();
        for(final row in weak){row['needs_review']=row['needs_review']==true||keys.contains(AcademicAutopilotM02.topicKey(row));}
        final weakKeys=weak.where((r)=>r['needs_review']==true).map(AcademicAutopilotM02.topicKey).toSet();
        final maintenance=due.where((r)=>r['difficult']!=true&&!weakKeys.contains(AcademicAutopilotM02.topicKey(r)));
        for(final row in maintenance){
          final courseId=row['course_id']?.toString()??'';
          if(courseId.isEmpty||!courseById.containsKey(courseId))continue;
          add('maintenance::${AcademicAutopilotM02.topicKey(row)}','Scheduled review: ${row['topic']}','m02_review',68,courseId:courseId,courseName:row['course_name']?.toString()??'',courseCode:row['course_code']?.toString()??'',refId:AcademicAutopilotM02.topicKey(row));
        }
      } on TypeError { /* Keep unreadable private practice data; skip its recommendations. */ }
      for (final row in weak.where((r)=>r['needs_review']==true)) {
        final courseId=row['course_id'].toString();
        if(courseId.isEmpty||!courseById.containsKey(courseId))continue;
        add('weak::${AcademicAutopilotM02.topicKey(row)}','Revise weak topic: ${row['topic']}','m02_review',83,
          courseId:courseId,courseName:row['course_name'].toString(),courseCode:row['course_code'].toString(),refId:AcademicAutopilotM02.topicKey(row));
      }
      }
      // Surface an existing, still-valid rescue plan without marking its blocks
      // complete or independently moving its deadline. Open Rescue to replan.
      try {
      final rescue=AuthApi.remoteFeatureEnabled('exam_rescue') ? AcademicM02Storage.cached('exam',AuthApi.sessionGeneration) : <String,dynamic>{};
      final rawPlan=rescue['plan'];
      if(rawPlan is Map){
        final plan=Map<String,dynamic>.from(rawPlan);
        final done=(rescue['done'] is List?rescue['done'] as List:[]).map((v)=>v.toString()).toSet();
        done.addAll(AcademicM02Rules.timedRescueBlocks(plan,rescue['plan_key']?.toString()??'',sessionHistory,observationNow));
        final currentExams=AcademicTaskStorage.all(includeDone:false).where((t)=>{'exam','test'}.contains(t['kind'])).toList();
        for(final topic in AcademicM02Rules.remainingTopics(plan,done,timedMinutes:AcademicM02Rules.timedRescueMinutes(plan,rescue['plan_key']?.toString()??'',sessionHistory,observationNow))){
          final exam=DateTime.tryParse(topic['exam_date'].toString());
          if(exam==null||!exam.isAfter(DateTime(day.year,day.month,day.day)))continue;
          final bindings=rescue['exam_bindings'];
          final task=AcademicM02Rules.currentExam(topic,currentExams,bindings is Map?Map<String,dynamic>.from(bindings):{},observationNow);
          if(task==null)continue;
          add('rescue::${topic['id']}::${task['id']}','Exam Rescue: ${topic['topic']}','m02_rescue',89,
            courseId:task['course_id']?.toString()??'',courseName:task['course_name']?.toString()??'',courseCode:task['course_code']?.toString()??'',refId:topic['id'].toString(),deadlineAt:task['due_at']?.toString(),taskKind:task['kind']?.toString());
        }
      }
      } on TypeError { /* Preserve unreadable rescue record; do not use it. */ } on FormatException { /* Invalid record; do not use it. */ }
      try {
        final comeback=AcademicM02Storage.cached('comeback',AuthApi.sessionGeneration);
        final started=DateTime.tryParse('${comeback['started']??''}');
        if(started!=null){
          final dayNo=DateTime.utc(day.year,day.month,day.day).difference(DateTime.utc(started.year,started.month,started.day)).inDays+1;
          final evidence=AcademicM02Rules.dailyEvidence(date,sessionHistory,recallHistory);
          final reflections=(comeback['reflections'] is List?comeback['reflections'] as List:[]);
          final objectives=(evidence['minutes']!>=25?1:0)+(evidence['recall']!>=1?1:0)+(reflections.contains(date)?1:0);
          if(dayNo>=1&&dayNo<=30&&objectives<2)add('comeback::$dayNo','Comeback: ${AcademicM02Rules.focus(dayNo)}','m02_comeback',76);
        }
      } on TypeError { /* Skip unreadable local programme. */ }
      AcademicBrainR89.enrich(candidates,coaching);
      if(AuthApi.remoteFeatureEnabled('academic_coach')) AcademicAssistantR90.enrich(candidates,AcademicM02Storage.cached('brain_interventions_r90',AuthApi.sessionGeneration),observationNow,AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),attempts:RevisionM02.adaptiveAttempts(AcademicM02Storage.cached('practice',AuthApi.sessionGeneration)),sessions:sessionHistory,recall:recallHistory);
      final prior=<Map<String,dynamic>>[];
      for(var i=1;i<=7;i++) {prior.addAll(_read(dayKey(DateTime(day.year,day.month,day.day-i))));}
      AcademicAutopilotM02.carryForward(candidates,prior.where(_visibleMission).toList());
    }
    candidates.removeWhere((row) {
      final kind=row['kind'];
      final courseId=row['course_id']?.toString()??'';
      if(courseId.isNotEmpty&&(!AuthApi.remoteFeatureEnabled('courses')||!courseById.containsKey(courseId)))return true;
      if(kind=='note')return !AuthApi.remoteFeatureEnabled('smart_notes');
      if(kind=='recall'||kind=='due')return !AuthApi.remoteFeatureEnabled('recall');
      if(kind=='task')return !AuthApi.remoteFeatureEnabled('planner');
      if(kind=='m02_review')return !AuthApi.remoteFeatureEnabled('academic_coach');
      if(kind=='m02_rescue'||kind=='m02_comeback')return !AuthApi.remoteFeatureEnabled('exam_rescue');
      return false;
    });
    if(advancedPlan){for(final row in candidates){final units=courseById[row['course_id']]?.units;if(units!=null&&units>0&&units<=100)row['course_units']=units;
      final deadline=DateTime.tryParse((row['deadline_at']??'').toString());if(row['kind']=='task'&&deadline!=null){if({'exam','test'}.contains(row['task_kind'])&&deadline.isBefore(observationNow)){row['done']=true;}else if(!deadline.isAfter(observationNow.add(const Duration(days:3)))){final p=row['priority'] as int;row['priority']=p<90?90:p;}}
    }candidates.removeWhere((r)=>r['done']==true);}
    return AcademicMissionPlanner.select(selectedCourseId==null?candidates:candidates.where((row)=>row['course_id']==selectedCourseId).toList(),max:max);
  }

  static Future<List<Map<String, dynamic>>> ensureToday() => ensureForDate(DateTime.now());

  static Future<List<Map<String, dynamic>>> ensureForDate(DateTime date) async {
    if(!AuthApi.hasAcademicIntelligence)return [];
    final epoch=AuthApi.sessionGeneration;
    final owner = AccountScope.id;
    final key = _key(dayKey(date));
    final old = _read(dayKey(date));
    if (old.isNotEmpty && old.any((item) => item['version'] != 2)) {
      // Archive without deleting original records or their completion evidence.
      final archiveKey = AccountScope.key('legacy_missions::${dayKey(date)}');
      if (!_db.containsKey(archiveKey)) await _db.put(archiveKey, old);
    }
    if (AccountScope.id != owner || epoch!=AuthApi.sessionGeneration || !AuthApi.hasAcademicIntelligence) throw StateError('Academic access changed');
    final latest = suggestionsFor(date);
    final previous = {for (final item in old.where((m) => m['version'] == 2)) item['id'].toString(): item};
    final completed = <Map<String, dynamic>>[];
    for (final item in old.where((m) => m['version'] == 2 && m['done'] == true)) {
      if (!completed.any((m) => m['id'] == item['id'])) completed.add(Map<String, dynamic>.from(item));
    }
    final result = <Map<String, dynamic>>[...completed];
    for (final candidate in latest) {
      if (result.any((item) => item['id'] == candidate['id'])) continue;
      final original = previous[candidate['id']];
      if (original != null) {
        candidate['done'] = original['done'] == true;
        candidate['minutes'] = original['minutes'] ?? 0;
      }
      result.add(candidate);
      if (result.length >= 3) break;
    }
    final selection = result.take(3).toList();
    if(epoch!=AuthApi.sessionGeneration||!AuthApi.hasAcademicIntelligence)throw StateError('Academic access changed');
    if(jsonEncode(old)!=jsonEncode(selection))await _db.put(key, selection);
    return selection.where(_visibleMission).toList();
  }

  static Future<void> setCompleted(String id, bool done) async {
    if(!AuthApi.hasAcademicIntelligence)return;
    final epoch=AuthApi.sessionGeneration;
    final owner = AccountScope.id;
    final date = dayKey();
    await ensureToday();
    final missions = _read(date);
    if (AccountScope.id != owner || dayKey() != date || epoch!=AuthApi.sessionGeneration || !AuthApi.hasAcademicIntelligence) throw StateError('Academic context changed');
    final index = missions.indexWhere((record) => record['id'] == id && _visibleMission(record));
    if (index < 0) return;
    missions[index]['done'] = done;
    missions[index]['updated_at'] = DateTime.now().toUtc().toIso8601String();
    await _db.put('$owner::missions::$date', missions);
  }

  static Future<void> recordFocus(String id, int minutes) async {
    if (minutes <= 0) return;
    if(!AuthApi.hasAcademicIntelligence)return;
    final epoch=AuthApi.sessionGeneration;
    final owner = AccountScope.id;
    final date = dayKey();
    await ensureToday();
    final missions = _read(date);
    if (AccountScope.id != owner || dayKey() != date || epoch!=AuthApi.sessionGeneration || !AuthApi.hasAcademicIntelligence) throw StateError('Academic context changed');
    final index = missions.indexWhere((record) => record['id'] == id && _visibleMission(record));
    if (index < 0) return;
    final previous = (missions[index]['minutes'] as num?)?.toInt() ?? 0;
    missions[index]['minutes'] = previous + minutes;
    // Time alone never means the student has understood or completed a topic.
    await _db.put('$owner::missions::$date', missions);
  }

  /// Only saved academic work qualifies, not logins, page visits, or a checkmark.
  /// Use local calendar dates (not a rolling 24-hour interval).
  static Set<String> learningDays({DateTime? now}) {
    final clock=now??DateTime.now();
    bool live(Map r)=>r['deleted']!=true&&r['is_deleted']!=true&&r['is_deleted']!=1&&r['archived']!=true;
    final days = <String>{};
    void addTimestamp(Object? raw) {
      final date = DateTime.tryParse(raw?.toString() ?? '')?.toLocal();
      if (date != null && !date.isAfter(clock)) {
        days.add(dayKey(date));
      }
    }
    for (final session in StudySessionStorage.all()) {
      if(!live(session))continue;
      final legacyActivity = !session.containsKey('has_learning_work') &&
          (session['topic'] ?? '').toString().trim().isNotEmpty &&
          (session['topic'] ?? '').toString() != 'Untitled topic';
      if (session['has_learning_work'] == true || legacyActivity ||
          (session['timed_minutes'] is int && (session['timed_minutes'] as int)>0 && (session['timed_minutes'] as int)<=1440)) {
        addTimestamp(session['finished_at']);
      }
    }
    for (final answer in RecallStorage.all()) {
      if(live(answer)&&{'Again','Hard','Good','Easy'}.contains(answer['rating']))addTimestamp(answer['created_at']);
    }
    for (final note in (LessonNotesStorage.available?LessonNotesStorage.all():<Map<String,dynamic>>[])) {
      if (live(note)&&(note['text'] ?? '').toString().trim().length >= 20) {
        addTimestamp(note['meaningful_updated_at'] ?? note['updated_at']);
      }
    }
    for (final task in AcademicTaskStorage.all()) {
      if (live(task)&&task['done'] == true) {
        addTimestamp(task['completed_at']);
      }
    }
    return days;
  }

  /// One grace day can bridge a missed calendar day, but never adds a
  /// fabricated learning day to the count. A second gap ends the run.
  static int streakFromDays(Set<String> activityDays, DateTime now) {
    var cursor = DateTime(now.year, now.month, now.day);
    var earned = 0;
    var graceUsed = false;
    for (var index = 0; index < 366; index++) {
      if (activityDays.contains(dayKey(cursor))) {
        earned++;
      } else if (!graceUsed) {
        graceUsed = true;
      } else {
        break;
      }
      cursor = DateTime(cursor.year, cursor.month, cursor.day - 1);
    }
    return earned;
  }

  static int streak({DateTime? now}) => streakFromDays(learningDays(now:now), now ?? DateTime.now());

  static bool learnedToday({DateTime? now}) => learningDays(now:now).contains(dayKey(now));

  /// Only previously saved missions count. Do not invent historical goals.
  static CampusPulseSnapshot localPulse(int period, {DateTime? now}) {
    final today = now ?? DateTime.now();
    DateTime start;
    if (period == 0) {
      start = DateTime(today.year, today.month, today.day);
    } else if (period == 1) {
      start = DateTime(today.year, today.month, today.day - (today.weekday - 1));
    } else {
      start = DateTime(today.year, today.month, 1);
    }
    final records = <List<Map<String, dynamic>>>[];
    for (var day = start; !day.isAfter(today); day = DateTime(day.year, day.month, day.day + 1)) {
      records.add(_read(dayKey(day)));
    }
    return AcademicProgressEngine.calculate(records);
  }

  /// Only previously saved dates are uploaded. No historical missions invented.
  /// Empty dates in a rolling window are supplied by the server as zero progress
  /// for subscribers; the client never creates a fabricated completion.
  static List<Map<String, dynamic>> progressDays({DateTime? now}) {
    final today = now ?? DateTime.now();
    final monthStart = DateTime(today.year, today.month, 1);
    final weekStart = DateTime(today.year, today.month, today.day - today.weekday + 1);
    final start = monthStart.isBefore(weekStart) ? monthStart : weekStart;
    final days = <Map<String, dynamic>>[];
    for (var day = start; !day.isAfter(today); day = DateTime(day.year, day.month, day.day + 1)) {
      final date = dayKey(day);
      final saved = _read(date);
      if (saved.isNotEmpty) days.add(AcademicProgressEngine.uploadDay(date, saved));
    }
    return days;
  }
}
