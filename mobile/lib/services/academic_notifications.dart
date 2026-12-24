import 'academic_reminder_policy_r183.dart';
import 'study_mission_storage.dart';
import 'academic_insights_r88.dart';
import 'academic_m02_storage.dart';
import 'academic_m02_rules.dart';
import 'revision_m02.dart';
import 'course_storage.dart';
import 'academic_brain_r89.dart';
import 'recall_storage.dart';
import 'daily_insights056.dart';
import 'quiet_hours055n.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';

import 'academic_task_storage.dart';
import 'auth_api.dart';
import 'lecture_storage.dart';

/// Opt-in Android alarms. Works without connectivity after scheduling.
/// Essential reminders do not extend beyond the currently verified offline authority.
class AcademicNotifications {
  AcademicNotifications._();
  static const _channel = MethodChannel('campusos/reminders');
  static Box<dynamic>? _prefs;
  static int _scheduleGeneration = 0;
  static DateTime? _briefChecked;
  static String? _briefAccount;
  static List<Map<String, dynamic>> _briefs = [];

  static Future<void> initialize() async {
    _prefs ??= await Hive.openBox<dynamic>('campus_notification_preferences_v1');
  }

  static String get _owner=>'${AuthApi.account?['id']??''}';
  static bool get enabled => _owner.isNotEmpty&&_prefs?.get('enabled:$_owner', defaultValue: false) == true;
  static bool get adaptiveEnabled=>_owner.isNotEmpty&&_prefs?.get('adaptive:$_owner',defaultValue:true)==true;
  static Future<void> _setAccountPreference(String prefix,Object value)async{
    final owner=_owner,epoch=AuthApi.sessionGeneration;
    if(owner.isEmpty)return;
    await initialize();
    if(owner!=_owner||epoch!=AuthApi.sessionGeneration)return;
    await _prefs!.put('$prefix:$owner',value);
    if(owner==_owner&&epoch==AuthApi.sessionGeneration)await reschedule();
  }
  static Future<void> setAdaptiveEnabled(bool value)=>_setAccountPreference('adaptive',value);
  static bool get criticalExamEnabled=>_owner.isNotEmpty&&_prefs?.get('criticalExam:$_owner',defaultValue:false)==true;
  static Future<void> setCriticalExamEnabled(bool value)async{final owner=_owner,epoch=AuthApi.sessionGeneration;if(owner.isEmpty)return;await initialize();if(owner!=_owner||epoch!=AuthApi.sessionGeneration)return;await _prefs!.put('criticalExam:$owner',value);if(owner==_owner&&epoch==AuthApi.sessionGeneration)await reschedule();}
  static bool get gentleEnabled => _owner.isNotEmpty && _prefs?.get('gentleEnabled:$_owner', defaultValue: true) == true;
  static Future<void> setGentleEnabled(bool value) => _setAccountPreference('gentleEnabled',value);

  static Future<void> setEnabled(bool value) async {
    final owner=_owner,epoch=AuthApi.sessionGeneration;
    if(owner.isEmpty)return;
    await initialize();
    if(owner!=_owner||epoch!=AuthApi.sessionGeneration)return;
    await _prefs!.put('enabled:$owner', value);
    if(owner!=_owner||epoch!=AuthApi.sessionGeneration)return;
    if (!value) {
      await cancel();
    } else {
      if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
        try { await _channel.invokeMethod<bool>('requestPermission'); } on PlatformException { /* Local history remains available. */ } on MissingPluginException { /* No system permission channel. */ }
        if(owner!=_owner||epoch!=AuthApi.sessionGeneration)return;
      }
      await reschedule();
    }
  }

  static Future<bool> permissionGranted() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return false;
    try { return await _channel.invokeMethod<bool>('permissionStatus') ?? false; }
    on PlatformException { return false; }
    on MissingPluginException { return false; }
  }

  static Future<List<Map<String, dynamic>>> recentDelivered() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return [];
    final owner=_owner,epoch=AuthApi.sessionGeneration;if(owner.isEmpty)return [];
    try {
      final data = await _channel.invokeMethod<List<dynamic>>('recentDelivered',owner);
      if(owner!=_owner||epoch!=AuthApi.sessionGeneration)return [];
      return (data ?? []).whereType<Map>().map((e) => Map<String,dynamic>.from(e)).take(64).toList();
    } on PlatformException { return []; }
      on MissingPluginException { return []; }
  }

  static Future<void> clearHistory() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return;
    try { await _channel.invokeMethod<void>('clearHistory'); }
    on PlatformException { /* No history on unsupported device. */ }
    on MissingPluginException { /* No Android platform implementation. */ }
  }

  static int _stableId(String input) {
    var hash = 2166136261;
    for (final unit in input.codeUnits) {
      hash = ((hash ^ unit) * 16777619) & 0x7fffffff;
    }
    return hash;
  }

  static String get _quietKey=>'quiet:${AuthApi.account?['id'] ?? ''}';
  static List<int> get quietHours {
    final raw=_prefs?.get(_quietKey);
    if(raw is List && raw.length==2 && raw[0] is int && raw[1] is int){
      final a=raw[0] as int,b=raw[1] as int;
      if(a>=0&&a<1440&&b>=0&&b<1440&&a!=b)return [a,b];
    }
    return [23*60,7*60];
  }
  static Future<void> setQuietHours(int start,int end) async {
    if(AuthApi.account==null)throw StateError('Sign in required');
    quietAt055n(0,start,end);await _setAccountPreference('quiet',[start,end]);
  }
  // Device OS permission and opt-in remain local, never restored from cloud.
  static Map<String,dynamic> sharedPreferences()=>{'adaptive':adaptiveEnabled,'gentle':gentleEnabled,'quiet_start':quietHours[0],'quiet_end':quietHours[1]};
  static Future<void> restorePreferences(Map<String,dynamic> value,int epoch) async {
    await initialize();
    final owner=_owner;
    if(owner.isEmpty||epoch!=AuthApi.sessionGeneration)throw StateError('Account changed');
    final start=value['quiet_start'] as int,end=value['quiet_end'] as int;
    quietAt055n(0,start,end);
    await _prefs!.putAll({'adaptive:$owner':value['adaptive'] as bool,'gentleEnabled:$owner':value['gentle'] as bool,'quiet:$owner':[start,end]});
    if(epoch!=AuthApi.sessionGeneration)throw StateError('Account changed');
    await reschedule();
  }
  static List<int> reminderLeads(String kind) => AcademicReminderPolicyR183.read(kind, _owner.isEmpty ? null : _prefs?.get('lead:$kind:$_owner'));
  static Future<void> setReminderLeads(String kind, List<int> minutes) async {
    final owner = _owner, epoch = AuthApi.sessionGeneration;
    if (owner.isEmpty) throw StateError('Sign in required');
    await initialize();
    if (epoch != AuthApi.sessionGeneration || owner != _owner) return;
    final valid = AcademicReminderPolicyR183.validate(kind, minutes);
    await _prefs!.put('lead:$kind:$owner', valid.toList());
    if (epoch != AuthApi.sessionGeneration || owner != _owner) return;
    await reschedule();
  }
  static bool _suitable(DateTime at, DateTime now, DateTime accessUntil,{bool critical=false}) {
    final hours=quietHours;
    return at.isAfter(now) && at.isBefore(accessUntil) && (critical||!quietAt055n(at.hour*60+at.minute,hours[0],hours[1]));
  }

  static Future<void> reschedule() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android || !enabled) return;
    final requestGeneration = ++_scheduleGeneration;
    final account = AuthApi.account;
    final generation = AuthApi.sessionGeneration;
    final now = DateTime.now();
    final entitlementUntil = AuthApi.offlineAccessUntil;
    final freeUntil=AuthApi.freeReminderHorizon; // bounded schedule horizon, not Free access expiry
    final accessUntil=entitlementUntil!=null && (freeUntil==null||entitlementUntil.isAfter(freeUntil))?entitlementUntil:freeUntil;
    if (account == null || accessUntil == null || !accessUntil.isAfter(now) ||
        !AuthApi.hasUsableAccess) {
      await cancel();
      return;
    }
    if (!AuthApi.remoteFeatureEnabled('academics')) { await cancel(); return; }
    final disabled=(account['remote_disabled_notifications'] is List ? (account['remote_disabled_notifications'] as List).whereType<String>().toSet() : <String>{});
    final records = <Map<String, Object>>[];
    final scheduledIds = <int>{};
    void add(String key, DateTime at, String title, String body, {bool insight = false, String source = '', DateTime? sourceExpiry, bool premium = false, bool critical = false}) {
      final bound=premium?entitlementUntil:accessUntil;
      if (bound==null || disabled.contains(insight?'insight':'academic') || !_suitable(at, now, bound,critical:critical)) return;
      final id = _stableId(key);
      if (!scheduledIds.add(id)) return;
      var expiry = at.add(const Duration(hours: 3));
      if (bound.isBefore(expiry)) expiry = bound;
      if (sourceExpiry != null && sourceExpiry.isBefore(expiry)) expiry = sourceExpiry;
      if (!expiry.isAfter(at)) return;
      if (!critical) {
        final hours = quietHours;
        for (var minute = 1; minute <= 180; minute++) {
          final later = at.add(Duration(minutes: minute));
          if (!later.isBefore(expiry)) break;
          if (quietAt055n(later.hour*60+later.minute,hours[0],hours[1])) { expiry = later; break; }
        }
      }
      records.add({'id': id, 'epochMillis': at.millisecondsSinceEpoch,
        'title': title, 'body': body, 'owner':_owner, 'critical':critical, 'quietStart':quietHours[0], 'quietEnd':quietHours[1],
        if (insight) 'kind': 'insight' else if (critical) 'kind':'exam_critical',
        'expiresMillis': expiry.millisecondsSinceEpoch,
        if (source.isNotEmpty) 'source': source});
    }

    final days = accessUntil.difference(now).inDays + 2;
    for (var offset = 0; AuthApi.remoteFeatureEnabled('timetable') && offset < days && offset < 3; offset++) {
      final day = DateTime(now.year, now.month, now.day + offset);
      for (final lecture in LectureStorage.getLectures()) {
        if (lecture.day != day.weekday) continue;
        final start = DateTime(day.year, day.month, day.day).add(Duration(minutes: lecture.startMinute));
        for(final entry in AcademicReminderPolicyR183.schedule('class',start,now,reminderLeads('class'))) {
          add('lecture:${lecture.id}:${day.toIso8601String()}:lead:${entry.key}',entry.value,
            'Lecture reminder 🎓','Your scheduled lecture begins in ${AcademicReminderPolicyR183.label(entry.key)}.',sourceExpiry:start);
        }
      }
    }
    for (final task in AuthApi.remoteFeatureEnabled('planner') ? AcademicTaskStorage.all(includeDone: false) : <Map<String,dynamic>>[]) {
      final due = DateTime.tryParse((task['due_at'] ?? '').toString())?.toLocal();
      if (due == null) continue;
      final kind = {'exam','test'}.contains(task['kind']) ? 'exam' : 'assignment';
      for(final entry in AcademicReminderPolicyR183.schedule(kind,due,now,reminderLeads(kind))) {
        add('deadline:${task['id']}:lead:${entry.key}',entry.value,
          kind == 'exam' ? 'Upcoming examination' : 'Upcoming academic deadline 💜',
          'A saved academic event is due in ${AcademicReminderPolicyR183.label(entry.key)}.',sourceExpiry:due,critical:AcademicReminderPolicyR183.criticalException(kind,entry.key,criticalExamEnabled));
      }
    }
    // Only one pleasant access reminder is queued. Refreshing the entitlement
    // replaces this schedule, so active returning students stop receiving it.
    final accountExpiry = [account['trial_ends_at'], account['paid_until'], account['complimentary_until'], account['sponsored_until']]
      .map((value) => DateTime.tryParse((value ?? '').toString())?.toLocal())
      .whereType<DateTime>().toList();
    final paidOrTrialEnd = accountExpiry.isEmpty ? accessUntil
        : accountExpiry.reduce((a, b) => a.isAfter(b) ? a : b);
    final renewalNeeded = account['complimentary_lifetime'] != true && !paidOrTrialEnd.isAfter(accessUntil);
    var reminderAt = accessUntil.add(const Duration(minutes: 15));
    if (reminderAt.hour < 9 || reminderAt.hour >= 21) {
      reminderAt = DateTime(reminderAt.year, reminderAt.month,
        reminderAt.hour >= 21 ? reminderAt.day + 1 : reminderAt.day, 9);
    }
    final quiet = quietHours;
    for (var i = 0; i < 1440 && quietAt055n(reminderAt.hour*60+reminderAt.minute, quiet[0], quiet[1]); i++) {
      reminderAt = reminderAt.add(const Duration(minutes: 1));
    }
    if (!AuthApi.freeLocalAccess && (!renewalNeeded || !disabled.contains('subscription_reminder')) && reminderAt.isAfter(now) && scheduledIds.add(_stableId('access-reminder'))) {
      records.add({'id': _stableId('access-reminder'),
        'epochMillis': reminderAt.millisecondsSinceEpoch,
        'title': 'Campus Walk reminder', 'owner':_owner, 'quietStart':quietHours[0], 'quietEnd':quietHours[1],
        'body': 'Open Campus Walk to review your account.', 'expiresMillis':reminderAt.add(const Duration(hours:1)).millisecondsSinceEpoch});
    }
    // Optional adaptive reminders use recorded plan and review evidence only.
    if (AuthApi.hasUnlimitedAcademicUsage && adaptiveEnabled && AuthApi.remoteFeatureEnabled('academic_coach')) {
      try {
        final plan=AcademicM02Storage.cached('coach_plan',generation);
        final day=DateTime.tryParse('${plan['date']??''}');
        if(day!=null){
          final valid=StudyMissionStorage.suggestionsFor(day,advancedPlan:true,max:100).map((r)=>r['id']?.toString()).toSet();
          final completed=AcademicM02Rules.day(day)==AcademicM02Rules.day(now)?StudyMissionStorage.today().where((r)=>r['done']==true).map((r)=>r['id']?.toString()).toSet():<String?>{};
          var scheduledBlocks=0;
          for(final block in AcademicM02Rules.maps(plan['blocks'])){
            if(scheduledBlocks>=3)break;
            final minute=block['start_minute'];
            if(minute is! int||minute<0||minute>=1440||block['done']==true||!valid.contains(block['id']?.toString())||completed.contains(block['id']?.toString()))continue;
            final start=DateTime(day.year,day.month,day.day).add(Duration(minutes:minute));
            final before=records.length;
            for(final entry in AcademicReminderPolicyR183.schedule('study',start,now,reminderLeads('study'))) {
              add('adaptive-plan:${plan['date']}:${block['id']}:lead:${entry.key}',entry.value,'Your study plan','A planned study block starts in ${AcademicReminderPolicyR183.label(entry.key)}. Adjust it if your priorities have changed.',sourceExpiry:start,premium:true);
            }
            if(records.length>before)scheduledBlocks++;
          }
        }
        final practice=AcademicM02Storage.cached('practice',generation);
        final bank=AcademicM02Storage.cached('bank',generation);
        final history=DateTime.utc(1970);
        final ids=AcademicBrainR89.activeCourseIds(CourseStorage.getCourses().map((c)=>c.toMap()).toList());
        final due=RevisionM02.dueItems(AcademicInsightsR88.distinct(RecallStorage.all().where(AcademicBrainR89.live).toList(),'created_at',now,history),AcademicInsightsR88.distinct(RevisionM02.attempts(practice).where(AcademicBrainR89.live).toList(),'created_at',now,history),bank,now,includeMaintenance:true).where((r)=>AcademicBrainR89.live(r)&&(AcademicBrainR89.text(r['course_id']).isEmpty||ids.contains(AcademicBrainR89.text(r['course_id'])))).toList();
        if(due.isNotEmpty){
          final candidates=[DateTime(now.year,now.month,now.day,18),DateTime(now.year,now.month,now.day+1,9),DateTime(now.year,now.month,now.day+1,18)];
          DateTime? at;
          for(final time in candidates){if(_suitable(time,now,accessUntil)){at=time;break;}}
          if(at!=null)add('adaptive-review:${AcademicM02Rules.day(at)}',at,'A gentle revision reminder','Open Academic Autopilot to review your saved revision priorities when you are ready.',premium:true);
        }
      } catch (_) { /* Essential reminders remain scheduled. */ }
    }
    records.sort((a,b)=>(a['epochMillis'] as int).compareTo(b['epochMillis'] as int));
    if(records.length>64)records.removeRange(64,records.length);
    // Keep genuine reminders first: Android's bounded schedule must not let
    // educational content displace lecture, deadline or account alerts.
    if (disabled.contains('insight')) { _briefs=[]; _briefChecked=null; }
    if (gentleEnabled && !disabled.contains('insight')) {
      final accountKey = account['id'].toString();
      if (_briefAccount != accountKey) {
        _briefAccount = accountKey; _briefChecked = null; _briefs = [];
      }
      if (AuthApi.onlineSessionVerified && (_briefChecked == null || now.difference(_briefChecked!) >= const Duration(minutes: 30))) {
        try {
          final data = await AuthApi.cwic('notifications/insights/').timeout(const Duration(seconds: 4));
          if (generation != AuthApi.sessionGeneration || requestGeneration != _scheduleGeneration) return;
          final raw = data['results'];
          _briefs = raw is List ? raw.whereType<Map>().map((x) => Map<String, dynamic>.from(x)).take(5).toList() : [];
          _briefChecked = now;
        } catch (_) {
          if (generation != AuthApi.sessionGeneration || requestGeneration != _scheduleGeneration) return;
          _briefChecked = now; _briefs = [];
        }
      }
      for (var offset = 0; AuthApi.remoteFeatureEnabled('timetable') && offset < days && offset < 3; offset++) {
        final day = DateTime(now.year, now.month, now.day + offset);
        for (final hour in dailyInsightHours056) {
          if (records.length >= 64) break;
          final at = DateTime(day.year, day.month, day.day, hour);
          var message = insightForSlot056(day, hour);
          var source = '';
          DateTime? sourceExpiry;
          // One reviewed current-affairs brief in the noon slot, if fresh.
          if (hour == 12) {
            for (final brief in _briefs) {
              final fresh = currentAffairs056(brief, at);
              if (fresh != null) {message = fresh; source = brief['source_url'].toString(); sourceExpiry = DateTime.parse(brief['expires_at'].toString()); break;}
            }
          }
          add('daily-insight:${day.toIso8601String()}:$hour', at, message[0], message[1], insight: true, source: source, sourceExpiry: sourceExpiry);
        }
      }
    }
    if (generation != AuthApi.sessionGeneration || requestGeneration != _scheduleGeneration || !enabled) return;
    try {
      await _channel.invokeMethod<void>('replaceSchedule', records.take(64).toList());
    } on PlatformException catch (error) {
      debugPrint('Reminder scheduling unavailable: ${error.code}');
    } on MissingPluginException {
      debugPrint('Local reminders are unavailable on this platform.');
    }
  }

  static Future<void> cancel() async {
    ++_scheduleGeneration;
    _briefAccount = null; _briefChecked = null; _briefs = [];
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return;
    try { await _channel.invokeMethod<void>('cancelAll'); }
    on PlatformException catch (error) { debugPrint('Reminder cancel failed: ${error.code}'); }
    on MissingPluginException { debugPrint('Local reminders are unavailable on this platform.'); }
  }
}
