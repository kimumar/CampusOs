import 'dart:async';
import 'package:flutter/widgets.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'profile_storage.dart';
import 'auth_api.dart';
import 'course_storage.dart';
import 'lecture_storage.dart';
import '../models/campus_course.dart';
import '../models/lecture_session.dart';
import 'progress_delta_r96.dart';
import 'lesson_notes_storage.dart';
import 'recall_session_storage.dart';
import 'private_recovery_r123.dart';

class CloudSync {
  CloudSync._();

  static Timer? _debounce;
  static Timer? _retry;
  static Future<void>? _inFlight;
  static int? _flightGeneration;
  static bool _trailing = false;
  static final _lifecycle = _CloudSyncLifecycle();
  static bool _observing = false;
  static bool get _foreground {
    final state=WidgetsBinding.instance.lifecycleState;
    return state==null||state==AppLifecycleState.resumed;
  }
  static bool get progressConflict => ProgressDeltaR96.hasConflict;
  static void start() {
    // Avoid needless network traffic at scale; edits still queue near-immediate sync.
    if(!_observing){WidgetsBinding.instance.addObserver(_lifecycle);_observing=true;}
    _retry ??= Timer.periodic(const Duration(minutes: 30), (_) => queueSync());
    queueSync();
  }
  static void stop() {
    if(_observing){WidgetsBinding.instance.removeObserver(_lifecycle);_observing=false;}
    _retry?.cancel(); _retry = null;
    _debounce?.cancel(); _debounce = null;
    ProgressDeltaR96.stop(); _trailing = false;
  }
  static void queueSync() {
    if(!_foreground)return;
    _debounce?.cancel();
    _debounce = Timer(const Duration(seconds: 2), () {
      if (!_foreground || AuthApi.account == null || !AuthApi.onlineSessionVerified) return;
      if (_inFlight != null) { _trailing = true; return; }
      synchronize().catchError((Object _) { /* Local data stays pending. */ });
    });
  }
  static Future<void> synchronize() {
    if (AuthApi.account == null) return Future.value();
    final generation = AuthApi.sessionGeneration;
    if (_inFlight != null) {
      if (_flightGeneration == generation) return _inFlight!;
      return _inFlight!.catchError((Object _) {}).then<void>((_) async {
        if (generation != AuthApi.sessionGeneration || AuthApi.account == null) return;
        await synchronize();
      });
    }
    _flightGeneration = generation;
    late final Future<void> task;
    task = _synchronizeInternal().whenComplete(() {
      if (!identical(_inFlight, task)) return;
      _inFlight = null; _flightGeneration = null;
      if (_trailing) { _trailing = false; queueSync(); }
    });
    _inFlight = task;
    return task;
  }

  static Future<void> _synchronizeInternal() async {
    final owner = AccountScope.id;
    final generation = AuthApi.sessionGeneration;
    void check() {
      if (AuthApi.sessionGeneration != generation || AuthApi.account?['id']?.toString() != owner) {
        throw StateError('Account changed');
      }
    }
    check();
    // Progress uses versioned, scoped delta cursors and explicit tombstones.
    if(AuthApi.hasAcademicIntelligence && AuthApi.onlineSessionVerified && ProfileStorage.progressSyncConsentR215(owner).isOdd && !ProgressDeltaR96.resolving){
      try { await ProgressDeltaR96.sync(owner,generation); }
      catch (_) { check(); /* Unacknowledged changes remain retryable. */ }
    }
    await _syncProfileR96(owner,generation);
  }
  static Future<void> resolveProgressR96(String owner,int epoch,String date,
      Map<String,dynamic>? shownRemote,Map<String,dynamic>? shownLocal,String choice) async {
    if(ProgressDeltaR96.resolving)throw StateError('Progress resolution already running');
    ProgressDeltaR96.resolving=true;
    try {
      if(_inFlight!=null){try{await _inFlight;}catch(_){}}
      await ProgressDeltaR96.resolve(owner,epoch,date,shownRemote,shownLocal,choice);
    } finally {ProgressDeltaR96.resolving=false;}
    queueSync();
  }
  static Map<String,dynamic> _profileFields(StudentProfile profile) => {
    'preferred_name':profile.name,'institution_type':profile.institutionType,
    'institution':profile.institution,'department':profile.department,'level':profile.level,
  };
  static String _profileToken(Map<String,dynamic> snapshot) {
    final token = snapshot['revision'];
    if (snapshot['sync_version'] != 3 || token is! String || token.length != 64 ||
        !_profileFields(const StudentProfile()).keys.every((key) => snapshot[key] is String)) {
      throw StateError('Invalid profile snapshot');
    }
    return token;
  }
  static bool _profileMatches(Map<String,dynamic> a,Map<String,dynamic> b) =>
    _profileFields(const StudentProfile()).keys.every((key) => a[key] == b[key]);
  static bool _profileEmpty(Map<String,dynamic> fields) =>
    _profileFields(const StudentProfile()).keys.every((key) => fields[key] == '');
  static void _checkProfileScope(String owner,int generation,int revision) {
    if (AccountScope.id != owner || AuthApi.sessionGeneration != generation ||
        ProfileStorage.revision != revision || ProfileStorage.writing) {
      throw StateError('Profile or account changed; retry');
    }
  }
  static Future<void> _acceptRemoteProfile(String owner,int generation,int revision,Map<String,dynamic> remote) async {
    _checkProfileScope(owner,generation,revision);
    final token = _profileToken(remote);
    final local = ProfileStorage.load();
    if (!_profileMatches(_profileFields(local),remote)) {
      await ProfileStorage.save(StudentProfile(name:remote['preferred_name'] as String,
        institutionType:remote['institution_type'] as String,institution:remote['institution'] as String,
        department:remote['department'] as String,level:remote['level'] as String,photo:local.photo),fromCloud:true);
      revision++;
    }
    _checkProfileScope(owner,generation,revision);
    await ProfileStorage.saveProfileBaseR96(owner,token);
    _checkProfileScope(owner,generation,revision);
    await ProfileStorage.markCloudSynced(owner:owner,revision:revision);
  }
  static Future<void> _syncProfileR96(String owner,int generation) async {
    if (ProfileStorage.writing || _profileResolutionRunning) return;
    final revision = ProfileStorage.revision;
    final local = _profileFields(ProfileStorage.load());
    final base = ProfileStorage.profileBaseR96(owner);
    final dirty = ProfileStorage.cloudPending;
    final remote = await AuthApi.profileSnapshotR96();
    _checkProfileScope(owner,generation,revision);
    if (_profileResolutionRunning) return;
    final token = _profileToken(remote);
    if (_profileMatches(local,remote) || (!dirty && (base != null || _profileEmpty(local)))) {
      await _acceptRemoteProfile(owner,generation,revision,remote);
      return;
    }
    // No legacy automatic last-writer-wins. First device setup may upload to
    // an empty remote profile, but competing nonempty versions require consent.
    if ((dirty && base == token) || (base == null && _profileEmpty(remote))) {
      final result = await AuthApi.syncProfileR96(local,token);
      _checkProfileScope(owner,generation,revision);
      if (result['state'] == 'accepted' && _profileMatches(result,local)) {
        await _acceptRemoteProfile(owner,generation,revision,result);
        return;
      }
    }
    throw StateError('Profile differs across devices. Review profile sync in My Profile.');
  }
  static bool _profileResolutionRunning = false;
  // The caller must display both snapshots and confirm an explicit choice.
  // A changed server revision cannot silently overwrite a newer remote edit.
  static Future<void> resolveProfileR96({required String owner,required int generation,
      required int revision,required Map<String,dynamic> shownRemote,required bool keepDevice}) async {
    if (_profileResolutionRunning) throw StateError('Profile resolution already running');
    _profileResolutionRunning = true;
    try {
      if (_inFlight != null) { try { await _inFlight; } catch (_) {} }
      _checkProfileScope(owner,generation,revision);
      final token = _profileToken(shownRemote);
      if (keepDevice) {
        final local = _profileFields(ProfileStorage.load());
        final result = await AuthApi.syncProfileR96(local,token);
        _checkProfileScope(owner,generation,revision);
        if (result['state'] != 'accepted' || !_profileMatches(local,result)) {
          throw StateError('Server profile changed. Review both versions again.');
        }
        await _acceptRemoteProfile(owner,generation,revision,result);
      } else {
        final current = await AuthApi.profileSnapshotR96();
        _checkProfileScope(owner,generation,revision);
        if (_profileToken(current) != token) throw StateError('Server profile changed. Review both versions again.');
        await _acceptRemoteProfile(owner,generation,revision,current);
      }
    } finally { _profileResolutionRunning = false; }
  }
  // Explicit paginated recovery only. Do not upload private records or persist
  // a cursor across accounts. Partial recovery is safe to repeat.
  static Future<void> recoverLegacyRecords() async {
    final owner=AccountScope.id;
    final generation=AuthApi.sessionGeneration;
    void check() {
      if (AuthApi.sessionGeneration != generation || AccountScope.id != owner) {
        throw StateError('Account changed');
      }
    }
    final witness=await Hive.openBox<dynamic>('campus_metadata_sync_r98');check();
    bool known(String kind,String id)=>witness.containsKey('$owner::r98::$kind::$id');
    String? cursor;
    final seen=<String>{};
    var failures=0;
    do {
      check();
      final page=await AuthApi.recoverAcademicPage(cursor);
      check();
      if (page['recovery_version'] != 1 || page['records'] is! List) {
        throw StateError('Recovery protocol unavailable');
      }
      for (final item in page['records'] as List) {
        check();
        try {
          if (item is! Map || item['payload'] is! Map) throw const FormatException('Invalid record');
          final data=Map<String,dynamic>.from(item['payload'] as Map);
          final kind=item['kind'];
          if (item['deleted'] == true || data['is_deleted'] == true || data['deleted'] == true) {
            // Preserve a missing metadata tombstone even on a new device.
            // Recovery is non-destructive: never delete an existing live record
            // without the explicit metadata conflict-review workflow.
            final id=item['id'];
            if(id is! String||id.isEmpty||data['id']!=id||
                DateTime.tryParse((data['updated_at']??'').toString())==null){failures++;continue;}
            if(kind=='course'){
              final local=CourseStorage.forRecovery(id);
              if(local==null&&known('course',id)){failures++;continue;}
              if(local==null){await CourseStorage.saveCourse(CampusCourse.fromMap({'id':id,'updated_at':data['updated_at'],'is_deleted':true}));}
              else if(!local.isDeleted){failures++;}
            }else if(kind=='lecture'){
              final local=LectureStorage.forRecovery(id);
              if(local==null&&known('lecture',id)){failures++;continue;}
              if(local==null){await LectureStorage.saveLecture(LectureSession.fromMap({'id':id,'updated_at':data['updated_at'],'is_deleted':true}));}
              else if(!local.isDeleted){failures++;}
            }else if(kind=='lesson_note'){
              await LessonNotesStorage.mergeFromCloud({...data,'is_deleted':true});
            }else if(kind=='recall_session'){
              if(data['session_id']!=id)throw const FormatException('Invalid recall tombstone');
              await RecallSessionStorage.mergeFromCloud({...data,'is_deleted':true});
            }else{failures++;}
            check();continue;
          }
          if (DateTime.tryParse((data['updated_at'] ?? '').toString()) == null) throw const FormatException('Invalid record timestamp');
          if (kind == 'course') {
            final value=CampusCourse.fromMap(data);
            if (value.id.isEmpty || value.id != item['id']) throw const FormatException('Invalid course ID');
            final local=CourseStorage.forRecovery(value.id);
            if (local?.isDeleted == true) { failures++; continue; }
            if (local == null && known('course',value.id)) { failures++;continue; }
            if (local == null) { await CourseStorage.saveCourse(value); }
            else if (!PrivateRecoveryR123.same(value.toMap(),local.toMap())) { failures++; continue; }
          } else if (kind == 'lecture') {
            final value=LectureSession.fromMap(data);
            if (value.id.isEmpty || value.id != item['id']) throw const FormatException('Invalid lecture ID');
            final local=LectureStorage.forRecovery(value.id);
            if (local?.isDeleted == true) { failures++; continue; }
            if (local == null && known('lecture',value.id)) { failures++;continue; }
            if (local == null) { await LectureStorage.saveLecture(value); }
            else if (!PrivateRecoveryR123.same(value.toMap(),local.toMap())) { failures++; continue; }
          } else if (kind == 'lesson_note') {
            if (data['id'] != item['id'] || data['id'] == null || DateTime.tryParse((data['updated_at'] ?? '').toString()) == null) throw const FormatException('Invalid note');
            await LessonNotesStorage.mergeFromCloud(data);
          } else if (kind == 'recall_session') {
            if (data['session_id'] != item['id'] || data['session_id'] == null || DateTime.tryParse((data['updated_at'] ?? '').toString()) == null) throw const FormatException('Invalid recall session');
            await RecallSessionStorage.mergeFromCloud(data);
          } else {
            throw const FormatException('Unsupported legacy record');
          }
        } catch (_) { failures++; }
        check();
      }
      final next=page['next_cursor'];
      if (next != null && (next is! String || next.isEmpty || !seen.add(next))) throw StateError('Invalid recovery cursor');
      cursor=next as String?;
    } while (cursor != null);
    if (failures > 0) throw StateError('Some legacy records require assisted recovery');
  }
}

class _CloudSyncLifecycle with WidgetsBindingObserver {
  @override void didChangeAppLifecycleState(AppLifecycleState state){
    if(state==AppLifecycleState.resumed){CloudSync.queueSync();}
    else {CloudSync._debounce?.cancel();CloudSync._debounce=null;}
  }
}
