import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'private_recovery_r123.dart';
import 'academic_revision_cache_r98.dart';

/// Account-isolated, offline recall and revision records.
/// Existing keys and fields remain compatible; new metadata is additive.
class RecallStorage {
  RecallStorage._();

  static const boxName = 'campus_recall_v1';
  static Box<dynamic>? _box;

  static Future<void> initialize() async {
    if(_box?.isOpen!=true)_box=await Hive.openBox<dynamic>(boxName);
    await Hive.openBox<dynamic>('campus_metadata_sync_r98');
    if(AccountScope.active){final owner=AccountScope.id,generation=AccountScope.generation;await PrivateRecoveryR123.serial(()=>PrivateRecoveryR123.purgeRecallWitnessesLocked(owner,generation));}
  }

  static Box<dynamic> get _db {
    final box = _box;
    if (box == null || !box.isOpen) {
      throw StateError('Recall storage not initialized');
    }
    return box;
  }

  static String _key(String id) => AccountScope.key('recall::$id');

  static bool hidden(String owner,String id){if(!Hive.isBoxOpen('campus_metadata_sync_r98'))return true;return PrivateRecoveryR123.recordDeleted(Hive.box<dynamic>('campus_metadata_sync_r98'),owner,'recall',id);}
  static List<Map<String, dynamic>> all() {
    final results = <Map<String, dynamic>>[];
    for (final key in _db.keys) {
      if (!AccountScope.owns(key) || !key.toString().startsWith('${AccountScope.id}::recall::')) {
        continue;
      }
      final value = _db.get(key);
      if (value is Map && !PrivateRecoveryR123.deleted(value) && !hidden(AccountScope.id,key.toString().substring('${AccountScope.id}::recall::'.length))) results.add(Map<String, dynamic>.from(value));
    }
    results.sort((a, b) =>
        (b['created_at'] as String? ?? '').compareTo(a['created_at'] as String? ?? ''));
    return results;
  }

  static List<Map<String, dynamic>> due([DateTime? at]) {
    final today = (at ?? DateTime.now()).toUtc();
    return all().where((record) {
      final date = DateTime.tryParse(record['next_review_at'] as String? ?? '');
      return date != null && !date.isAfter(today);
    }).toList();
  }

  static int intervalDays(String rating) {
    switch (rating) {
      case 'Again':
        return 1;
      case 'Hard':
        return 2;
      case 'Good':
        return 4;
      case 'Easy':
        return 7;
      default:
        throw ArgumentError.value(rating, 'rating');
    }
  }

  static Future<void> save({
    required String missionId,
    required String topic,
    required String question,
    required String answer,
    required String rating,
    String referenceAnswer = '',
    String source = '',
    String questionType = '',
    List<String> keyConcepts = const [],
    List<String> acceptedAnswers = const [],
    String? recordId,
    String courseId = '',
    String courseName = '',
    String courseCode = '',
  }) {
    final owner=AccountScope.id,generation=AccountScope.generation;
    return PrivateRecoveryR123.serial(() async {
    PrivateRecoveryR123.check(owner,generation);
    if (question.trim().isEmpty) {
      throw ArgumentError('A question is required');
    }
    if (answer.trim().isEmpty && rating != 'Again') {
      throw ArgumentError('Enter an answer, or choose Again if you could not recall it');
    }
    final interval = intervalDays(rating);
    final now = DateTime.now().toUtc();
    final id = recordId?.trim().isNotEmpty == true
        ? recordId!.trim()
        : '${now.microsecondsSinceEpoch}';
    final witness=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    if(PrivateRecoveryR123.recordDeleted(witness,owner,'recall',id))throw StateError('Known deleted recall card');
    await _db.put('$owner::recall::$id', <String, dynamic>{
      'id': id,
      'mission_id': missionId,
      'topic': topic.trim(),
      'course_id': courseId,
      'course_name': courseName,
      'course_code': courseCode,
      'question': question.trim(),
      'answer': answer.trim(),
      'rating': rating,
      'reference_answer': referenceAnswer,
      'source': source,
      'question_type': questionType,
      'key_concepts': keyConcepts,
      'accepted_answers': acceptedAnswers,
      'created_at': now.toIso8601String(),
      'next_review_at': now.add(Duration(days: interval)).toIso8601String(),
    });await _db.flush();PrivateRecoveryR123.check(owner,generation);AcademicRevisionCacheR98.clear();
    });
  }

  static Future<void> reschedule(String id, String rating) {
    final owner=AccountScope.id,generation=AccountScope.generation;
    return PrivateRecoveryR123.serial(() async {
    final witness=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    if(PrivateRecoveryR123.recordDeleted(witness,owner,'recall',id))throw StateError('Known deleted recall card');
    final interval = intervalDays(rating);
    final key = '$owner::recall::$id';
    final raw = _db.get(key);
    if (raw is! Map) throw StateError('Recall record not found');
    final record = Map<String, dynamic>.from(raw);
    final now=DateTime.now().toUtc();
    record['rating'] = rating;
    record['reviewed_at']=now.toIso8601String();
    record['next_review_at'] = now
        .add(Duration(days: interval))
        .toIso8601String();
    await _db.put(key, record);await _db.flush();PrivateRecoveryR123.check(owner,generation);AcademicRevisionCacheR98.clear();
    });
  }
  static Future<void> delete(String id){
    final owner=AccountScope.id,generation=AccountScope.generation,key='$owner::recall::$id';
    return PrivateRecoveryR123.serial(()async{
      final witness=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
      if(!_db.containsKey(key)&&!PrivateRecoveryR123.recordDeleted(witness,owner,'recall',id))return;
      await witness.put(PrivateRecoveryR123.witnessKey(owner,'recall',id),true);await witness.flush();AcademicRevisionCacheR98.clear();PrivateRecoveryR123.check(owner,generation);
      await _db.delete(key);await _db.flush();PrivateRecoveryR123.check(owner,generation);
      final revision=await Hive.openBox<dynamic>('campus_academic_m02_v1');PrivateRecoveryR123.check(owner,generation);
      final bank=revision.get('$owner::m02::bank');if(bank is Map&&bank.containsKey(id)){final next=Map<String,dynamic>.from(bank)..remove(id);await revision.put('$owner::m02::bank',next);await revision.flush();}
      PrivateRecoveryR123.check(owner,generation);
    });
  }
}
