import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'academic_actions_m36b.dart';

/// Offline task and exam records, isolated to the authenticated account.
/// New records use stable IDs; deleting a task retains a tombstone.
class AcademicTaskStorage {
  AcademicTaskStorage._();
  static const boxName = 'campus_academic_tasks_v1';
  static Box<dynamic>? _box;

  static Future<void> initialize() async {
    if (_box == null || !_box!.isOpen) {
      _box = await Hive.openBox<dynamic>(boxName);
    }
  }

  static Box<dynamic> get _db {
    final box = _box;
    if (box == null || !box.isOpen) {
      throw StateError('Academic tasks storage not initialized');
    }
    return box;
  }

  static String _key(String id) => AccountScope.key('academic_task::$id');

  static List<Map<String, dynamic>> all({bool includeDone = true}) {
    final records = <Map<String, dynamic>>[];
    for (final key in _db.keys) {
      if (!AccountScope.owns(key) || !key.toString().contains('::academic_task::')) continue;
      final raw = _db.get(key);
      if (raw is! Map) continue;
      final item = Map<String, dynamic>.from(raw);
      if (item['deleted'] == true || (!includeDone && item['done'] == true)) continue;
      records.add(item);
    }
    records.sort((a, b) => (a['due_at'] ?? '').toString().compareTo((b['due_at'] ?? '').toString()));
    return records;
  }

  // Only metadata, never the local private details field. A tombstone is retained.
  static Map<String,dynamic> _metadata(Map raw) => raw['deleted']==true ? <String,dynamic>{'id':raw['id'],'updated_at':raw['updated_at'],'is_deleted':true} : <String,dynamic>{
    for(final k in ['id','title','kind','due_at','course_id','course_name','course_code','done','completed_at','created_at','updated_at']) k:raw[k],
    'is_deleted':raw['deleted']==true,
  };
  static Map<String,dynamic>? metadataForSync(String id) {
    final raw=_db.get(_key(id));return raw is Map?_metadata(raw):null;
  }
  static List<Map<String,dynamic>> metadataForSyncAll() => [for(final key in _db.keys) if(AccountScope.owns(key)&&key.toString().contains('::academic_task::')&&_db.get(key) is Map) _metadata(_db.get(key) as Map)];
  static Future<void> applyMetadata(String id,Map<String,dynamic> remote,bool deleted) async {
    final key=_key(id);final old=_db.get(key);
    if(deleted){
      await _db.put(key,{if(old is Map)...Map<String,dynamic>.from(old),'id':id,'deleted':true,'updated_at':remote['updated_at']});
      return;
    }
    if(old is Map&&old['deleted']==true)throw StateError('Deleted task cannot be restored silently');
    final next=Map<String,dynamic>.from(remote)..remove('is_deleted');
    next['details']=old is Map?(old['details']??''):'';
    next['deleted']=false;
    await _db.put(key,next);
  }

  static Future<String> save({
    String? id,
    required String title,
    required String kind,
    required DateTime dueAt,
    String courseId = '',
    String courseName = '',
    String courseCode = '',
    String details = '',
  }) async {
    if (title.trim().isEmpty) throw ArgumentError('Task title is required');
    if (!{'assignment', 'exam', 'test'}.contains(kind)) throw ArgumentError('Invalid task type');
    final now = DateTime.now().toUtc();
    final uid = (id != null && id.isNotEmpty) ? id : '${now.microsecondsSinceEpoch}_${title.hashCode.abs()}';
    final prior = _db.get(_key(uid));
    if (prior is Map && prior['deleted'] == true) throw StateError('Deleted task cannot be restored under the same ID');
    await _db.put(_key(uid), <String, dynamic>{
      'id': uid,
      'title': title.trim(),
      'kind': kind,
      'due_at': dueAt.toUtc().toIso8601String(),
      'course_id': courseId,
      'course_name': courseName,
      'course_code': courseCode,
      'details': details.trim(),
      'done': prior is Map && prior['done'] == true,
      'completed_at': prior is Map ? (prior['completed_at'] ?? '') : '',
      'deleted': false,
      'created_at': prior is Map ? (prior['created_at'] ?? now.toIso8601String()) : now.toIso8601String(),
      'updated_at': now.toIso8601String(),
    });
    return uid;
  }

  /// Imported records must not overwrite edits or resurrect archived tasks.
  static Future<bool> importNotice({required String account, required int noticeId,
      required String title, required String kind, required DateTime dueAt,
      required String details, String courseCode = '', String courseId = '', String courseName = ''}) async {
    if (AccountScope.id != account || noticeId <= 0) {
      throw StateError('Account or announcement changed');
    }
    final id = 'connect_task_$noticeId';
    if (_db.containsKey(_key(id))) return false;
    await save(id: id, title: title, kind: kind, dueAt: dueAt, details: details, courseCode: courseCode, courseId: courseId, courseName: courseName);
    return true;
  }

  /// One reviewed exact local change. Compare and write without an async gap;
  /// a replay, competing editor, deletion or account switch fails closed.
  static Future<void> applyConfirmedAction(Map<String,dynamic> shown,Map<String,dynamic> action,{required bool confirmed,required void Function() guard})async{
    if(!confirmed)throw StateError('Explicit confirmation required.');
    final a=AcademicActionsM36B.validate(action);guard();
    final id=shown['id'];if(id is! String||id.isEmpty)throw StateError('Task unavailable.');
    final key=_key(id),raw=_db.get(key);
    if(raw is! Map||raw['deleted']==true||!AcademicActionsM36B.same(raw,shown))throw StateError('Task changed; review again.');
    final current=AcademicActionsM36B.task(a,all());if(current==null||!AcademicActionsM36B.same(current,shown))throw StateError('Task selection changed.');
    final next=Map<String,dynamic>.from(raw);
    final at=AcademicActionsM36B.nextRevision('${raw['updated_at']}',DateTime.now().toUtc());
    if(a['kind']=='task_complete'){
      if(raw['done']==true)throw StateError('Task already completed.');next['done']=true;next['completed_at']=at.toIso8601String();
    }else if(a['kind']=='task_reschedule'){
      final due=DateTime.parse(a['due_at'] as String).toUtc();if(due==DateTime.tryParse('${raw['due_at']}'))throw StateError('Task already has that date.');next['due_at']=due.toIso8601String();
    }else{throw StateError('Unsupported action.');}
    next['updated_at']=at.toIso8601String();guard();await _db.put(key,next);
  }

  static Future<void> setCompleted(String id, bool done) async {
    final raw = _db.get(_key(id));
    if (raw is! Map || raw['deleted']==true) return;
    final item = Map<String, dynamic>.from(raw);
    item['done'] = done;
    item['completed_at'] = done ? DateTime.now().toUtc().toIso8601String() : '';
    item['updated_at'] = DateTime.now().toUtc().toIso8601String();
    await _db.put(_key(id), item);
  }

  static Future<void> archive(String id) async {
    final raw = _db.get(_key(id));
    if (raw is! Map) return;
    final item = Map<String, dynamic>.from(raw);
    item['deleted'] = true;
    item['updated_at'] = DateTime.now().toUtc().toIso8601String();
    await _db.put(_key(id), item);
  }
}
