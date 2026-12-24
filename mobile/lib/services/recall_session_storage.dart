import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'private_recovery_r123.dart';
import 'academic_revision_cache_r98.dart';

/// Stores resumable recall sessions locally and within the current account scope.
/// It contains no uploaded document bytes and makes no network requests.
class RecallSessionStorage {
  RecallSessionStorage._();

  static const boxName = 'campus_recall_sessions_v1';
  static Box<dynamic>? _box;

  static Future<void> initialize() async {
    if(_box?.isOpen!=true)_box=await Hive.openBox<dynamic>(boxName);
    await Hive.openBox<dynamic>('campus_metadata_sync_r98');
    if(AccountScope.active){final owner=AccountScope.id,generation=AccountScope.generation;await PrivateRecoveryR123.serial(()=>PrivateRecoveryR123.purgeRecallWitnessesLocked(owner,generation));}
  }

  static Box<dynamic> get _db {
    final box = _box;
    if (box == null || !box.isOpen) {
      throw StateError('Recall session storage not initialized');
    }
    return box;
  }

  static String _key(String sessionId) =>
      AccountScope.key('recall_session::$sessionId');

  static bool hidden(String owner,String sessionId){if(!Hive.isBoxOpen('campus_metadata_sync_r98'))return true;return PrivateRecoveryR123.recordDeleted(Hive.box<dynamic>('campus_metadata_sync_r98'),owner,'recall_session',sessionId);}
  static Map<String, dynamic>? read(String sessionId) {
    final raw = _db.get(_key(sessionId));
    return raw is Map && !PrivateRecoveryR123.deleted(raw)&&!hidden(AccountScope.id,sessionId) ? Map<String, dynamic>.from(raw) : null;
  }

  static List<Map<String, dynamic>> all() {
    final results = <Map<String, dynamic>>[];
    for (final key in _db.keys) {
      final keyText = key.toString();
      if (!AccountScope.owns(key) ||
          !keyText.startsWith('${AccountScope.id}::recall_session::')) {
        continue;
      }
      final raw = _db.get(key);
      if (raw is Map && !PrivateRecoveryR123.deleted(raw)&&!hidden(AccountScope.id,keyText.substring('${AccountScope.id}::recall_session::'.length))) results.add(Map<String, dynamic>.from(raw));
    }
    results.sort((a, b) =>
        (b['updated_at'] as String? ?? '').compareTo(a['updated_at'] as String? ?? ''));
    return results;
  }

  static List<Map<String, dynamic>> allForSync() {
    final records = <Map<String, dynamic>>[];
    for (final key in _db.keys) {
      if (!AccountScope.owns(key) || !key.toString().startsWith('${AccountScope.id}::recall_session::')) continue;
      final value = _db.get(key);
      if (value is Map){final id=key.toString().substring('${AccountScope.id}::recall_session::'.length);if(hidden(AccountScope.id,id)){records.add({'session_id':id,'updated_at':value['updated_at'],'deleted':true,'is_deleted':true});}else{records.add(Map<String,dynamic>.from(value));}}
    }
    return records;
  }

  /// Manual additive recovery; never replace a divergent local record.
  static Future<void> mergeFromCloud(Map<String, dynamic> remote) {
    final owner=AccountScope.id,generation=AccountScope.generation;
    return PrivateRecoveryR123.serial(()async{PrivateRecoveryR123.check(owner,generation);
    final key=_key('${remote['session_id']}');
    final box=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    final witness=PrivateRecoveryR123.witnessKey(owner,'recall_session','${remote['session_id']}');
    if(PrivateRecoveryR123.recordDeleted(box,owner,'recall_session','${remote['session_id']}')&&!PrivateRecoveryR123.deleted(remote))throw StateError('Known deleted record requires review');
    final next=PrivateRecoveryR123.additive(_db.get(key),remote,'session_id');
    if(PrivateRecoveryR123.deleted(remote)){await box.put(witness,true);await box.flush();AcademicRevisionCacheR98.clear();}
    PrivateRecoveryR123.check(owner,generation);if(next!=null){await _db.put(key,next);await _db.flush();}PrivateRecoveryR123.check(owner,generation);
    });
  }

  static Future<void> save({
    required String sessionId,
    required String missionId,
    required String topic,
    required String notes,
    required List<Map<String, dynamic>> questions,
    required int currentIndex,
    required Map<String, String> answers,
    required List<int> completedIndices,
    required List<int> skippedIndices,
    required List<String> warnings,
    String courseId = '',
    String courseName = '',
    String courseCode = '',
  }) {
    if (sessionId.trim().isEmpty) {
      throw ArgumentError.value(sessionId, 'sessionId');
    }
    final owner=AccountScope.id,generation=AccountScope.generation;
    return PrivateRecoveryR123.serial(()async{
    final witness=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    if(PrivateRecoveryR123.recordDeleted(witness,owner,'recall_session',sessionId))throw StateError('Known deleted recall session requires review');
    PrivateRecoveryR123.requireWritable(_db.get(_key(sessionId)));
    await _db.put(_key(sessionId), <String, dynamic>{
      'session_id': sessionId,
      'mission_id': missionId,
      'topic': topic,
      'course_id': courseId,
      'course_name': courseName,
      'course_code': courseCode,
      'notes': notes,
      'questions': questions,
      'current_index': currentIndex,
      'answers': answers,
      'completed_indices': completedIndices,
      'skipped_indices': skippedIndices,
      'warnings': warnings,
      'updated_at': DateTime.now().toUtc().toIso8601String(),
    });await _db.flush();PrivateRecoveryR123.check(owner,generation);
    });
  }

  static Future<void> delete(String sessionId) {
    final owner=AccountScope.id,generation=AccountScope.generation,key=_key(sessionId);
    return PrivateRecoveryR123.serial(()async{
    final witness=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    final existing=_db.get(key);if(existing is! Map)return;
    final at=DateTime.now().toUtc().toIso8601String();
    // Persist minimal marker and independent witness; never preserve deleted original text here.
    await witness.put(PrivateRecoveryR123.witnessKey(owner,'recall_session',sessionId),true);await witness.flush();AcademicRevisionCacheR98.clear();
    PrivateRecoveryR123.check(owner,generation);
    await _db.put(key,{'session_id':sessionId,'is_deleted':true,'deleted':true,'updated_at':at});await _db.flush();
    });
  }
}
