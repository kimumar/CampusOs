import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import '../models/campus_course.dart';
import '../models/lecture_session.dart';
import 'account_scope.dart';
import 'auth_api.dart';
import 'course_storage.dart';
import 'lecture_storage.dart';
import 'academic_task_storage.dart';

/// Explicit metadata-only sync, separate from private study records and their
/// encrypted manual backup. Never starts automatically. Server revisions, not
/// device timestamps, authorize overwrites; tombstones cannot be resurrected.
class AcademicMetadataSyncR98 {
  static bool _running=false;
  static String? _signature(Map<String,dynamic>? row) {
    if(row==null)return null;
    final keys=row.keys.where((k)=>k!='sync_version').toList()..sort();
    final canonical=row['is_deleted']==true?{'id':row['id'],'is_deleted':true,'updated_at':row['updated_at']}:{for(final k in keys) k:row[k]};
    return sha256.convert(utf8.encode(jsonEncode(canonical))).toString();
  }
  static Map<String,dynamic>? _local(String kind,String id)=>kind=='course'?CourseStorage.forRecovery(id)?.toMap():kind=='task'?AcademicTaskStorage.metadataForSync(id):LectureStorage.forRecovery(id)?.toMap();
  static Map<String,dynamic> _normalized(String kind,Map<String,dynamic> raw)=>kind=='course'?CampusCourse.fromMap(raw).toMap():kind=='task'?raw:LectureSession.fromMap(raw).toMap();
  static Future<int> sync(Future<String> Function(String kind,String id,Map<String,dynamic>? local,Map<String,dynamic> remote) choose) async {
    if(_running)throw StateError('Metadata sync already running');
    final owner=AccountScope.id,epoch=AuthApi.sessionGeneration;
    _running=true;
    void check(){if(!AccountScope.active||AccountScope.id!=owner||AuthApi.sessionGeneration!=epoch)throw StateError('Account changed');}
    try {
      await AcademicTaskStorage.initialize();check();
      final box=await Hive.openBox<dynamic>('campus_metadata_sync_r98');check();
      final prefix='$owner::r98::';
      String ackKey(String kind,String id)=>'$prefix$kind::$id';
      Map<String,dynamic>? ack(String kind,String id){final v=box.get(ackKey(kind,id));return v is Map?Map<String,dynamic>.from(v):null;}
      Future<void> acknowledge(String kind,String id,int revision,String? signature,String digest,bool deleted) async {
        check();
        final previous=ack(kind,id);
        if(revision<=0||!RegExp(r'^[0-9a-f]{64}$').hasMatch(digest)||
            (previous!=null && ((previous['revision'] as int)>revision ||
            (previous['revision']==revision && previous['digest']!=digest) ||
            ((previous['deleted']==true||previous['signature']==null)&&!deleted)))) {
          throw StateError('Account revision history requires assisted review');
        }
        await box.put(ackKey(kind,id),{'revision':revision,'signature':signature,'digest':digest,'deleted':deleted});check();
      }
      Future<void> apply(String kind,String id,Map<String,dynamic>? before,Map<String,dynamic> remote) async {
        check();if(_signature(_local(kind,id))!=_signature(before))throw StateError('Device record changed; review again');
        final raw=Map<String,dynamic>.from(remote['payload'] as Map);
        Map<String,dynamic>? intended;
        if(kind=='task'){
          intended=remote['deleted']==true?{'id':id,'updated_at':raw['updated_at'],'is_deleted':true}:raw;
          await AcademicTaskStorage.applyMetadata(id,raw,remote['deleted']==true);
          check();
        }else if(remote['deleted']==true){
          final timestamp=DateTime.parse(raw['updated_at'] as String).toUtc();
          if(kind=='course') {final value=CampusCourse.fromMap(before??raw).copyWith(isDeleted:true,updatedAt:timestamp);intended=value.toMap();await CourseStorage.saveCourse(value);}
          else {final value=LectureSession.fromMap(before??raw).copyWith(isDeleted:true,updatedAt:timestamp);intended=value.toMap();await LectureStorage.saveLecture(value);}
        }else{
          if(before?['is_deleted']==true)throw StateError('Deleted device record cannot be silently restored');
          if(kind=='course'){final value=CampusCourse.fromMap(raw);intended=value.toMap();await CourseStorage.saveCourse(value);}
          else{final value=LectureSession.fromMap(raw);intended=value.toMap();await LectureStorage.saveLecture(value);}
        }
        check();await acknowledge(kind,id,remote['revision'] as int,_signature(intended),remote['digest'] as String,remote['deleted']==true);
      }
      Future<Map<String,dynamic>> pushOne(String kind,String id,Map<String,dynamic> local,int expected,String? digest) async {
        check();final result=await AuthApi.metadataSyncR98('push',changes:[{'kind':kind,'id':id,'expected_revision':expected,'expected_digest':digest,'deleted':local['is_deleted']==true,'payload':local}]);check();
        if(result['version']!=3||result['results'] is! List||(result['results'] as List).length!=1)throw StateError('Invalid sync acknowledgement');
        final row=Map<String,dynamic>.from((result['results'] as List).single as Map);
        if(row['kind']!=kind||row['id']!=id||row['revision'] is! int)throw StateError('Invalid sync record');
        if(row['state']=='accepted'){
          // A concurrent local edit remains dirty instead of acknowledging it.
          await acknowledge(kind,id,row['revision'] as int,_signature(local),row['digest'] as String,row['deleted']==true);
        }
        return row;
      }
      Future<bool> merge(Map<String,dynamic> row) async {
        check();final kind=row['kind'],id=row['id'],revision=row['revision'];
        if(!{'course','lecture','task'}.contains(kind)||id is! String||revision is! int||revision<=0||row['payload'] is! Map||row['review_required']==true||row['digest'] is! String)return false;
        final k=kind as String,local=_local(k,id),base=ack(k,id);
        final localSig=_signature(local);
        final raw=Map<String,dynamic>.from(row['payload'] as Map);
        if(raw['id']!=id||row['deleted'] is! bool||!RegExp(r'^[0-9a-f]{64}$').hasMatch(row['digest'] as String))throw StateError('Invalid account record');
        if(base!=null&&((base['revision'] as int)>revision||(base['revision']==revision&&base['digest']!=row['digest'])||((base['deleted']==true||base['signature']==null)&&row['deleted']!=true)))throw StateError('Account revision history requires assisted review');
        if(row['deleted']==true&&local==null){await apply(k,id,null,row);return true;}
        if(row['deleted']!=true){
          final normalized=_normalized(k,raw);
          if(localSig==_signature(normalized)){await acknowledge(k,id,revision,localSig,row['digest'] as String,false);return true;}
        }
        if(local!=null&&base?['revision']==revision&&base?['digest']==row['digest']){
          // The device edit belongs to this exact acknowledged server version.
          // Leave it dirty for the CAS push phase; never overwrite it here.
          return true;
        }
        if(local==null|| (base!=null&&base['signature']==localSig&&local['is_deleted']!=true)){
          await apply(k,id,local,row);return true;
        }
        final choice=await choose(k,id,local,row);check();
        if(_signature(_local(k,id))!=localSig)throw StateError('Device record changed; review again');
        if(choice=='cloud' && (local['is_deleted']!=true||row['deleted']==true)){await apply(k,id,local,row);return true;}
        if(choice=='device'&&row['deleted']!=true){return (await pushOne(k,id,local,revision,row['digest'] as String))['state']=='accepted';}
        return false;
      }
      // Check all previously acknowledged identities, not just the cursor anchor.
      // Only record identity, revision and digest leave this device in this phase.
      final witnesses=<List<dynamic>>[];
      Future<void> verifyBatch() async {
        if(witnesses.isEmpty)return;
        check();final result=await AuthApi.metadataSyncR98('verify',witnesses:List<List<dynamic>>.of(witnesses));check();
        if(result['version']!=3||result['verified']!=witnesses.length)throw StateError('Account history requires review');
        witnesses.clear();
      }
      for(final key in box.keys.whereType<String>().where((k)=>k.startsWith(prefix)).toList()){
        check();final suffix=key.substring(prefix.length),split=suffix.indexOf('::');
        if(split<0)continue;
        final kind=suffix.substring(0,split),id=suffix.substring(split+2);
        if(!const {'course','lecture','task'}.contains(kind))continue;
        final base=ack(kind,id);if(base==null)throw StateError('Invalid saved acknowledgement');
        witnesses.add([kind,id,base['revision'],base['digest'],base['deleted']==true||base['signature']==null]);
        if(witnesses.length==40)await verifyBatch();
      }
      await verifyBatch();
      var count=0;
      final cursorKey='${prefix}cursor_v3';
      String? cursor=box.get(cursorKey) as String?;
      // Bound the foreground operation. Unfinished pages are durable and the
      // next explicit run resumes rather than silently skipping the tail.
      var more=true;
      for(var pageNo=0;pageNo<5&&more;pageNo++){
        final result=await AuthApi.metadataSyncR98('pull',cursor:cursor);check();
        if(result['version']!=3||result['records'] is! List||result['cursor'] is! String||result['more'] is! bool)throw StateError('Invalid metadata delta');
        for(final raw in result['records'] as List){
          if(raw is! Map||!await merge(Map<String,dynamic>.from(raw)))throw StateError('Metadata conflict unresolved; no cursor advanced');
          count++;
        }
        cursor=result['cursor'] as String;more=result['more'] as bool;
        await box.put(cursorKey,cursor);check();
      }
      if(more)throw StateError('More metadata pages remain; select sync again to continue');
      // Scan local metadata only. Acknowledged unchanged rows create no POST.
      // Missing rows are never interpreted as deletions.
      final localRows=<MapEntry<String,Map<String,dynamic>>>[
        for(final c in CourseStorage.allForSync())MapEntry('course',c.toMap()),
        for(final l in LectureStorage.allForSync())MapEntry('lecture',l.toMap()),
        for(final t in AcademicTaskStorage.metadataForSyncAll())MapEntry('task',t),
      ];
      final dirty=<MapEntry<String,Map<String,dynamic>>>[];
      for(final entry in localRows){
        check();final id=entry.value['id'] as String;
        if(ack(entry.key,id)?['signature']!=_signature(entry.value))dirty.add(entry);
      }
      // One batch of up to 40 changes per explicit run. No per-record network
      // calls in the normal path; individual retry only for an actual conflict.
      if(dirty.isNotEmpty){
        final sent=dirty.take(40).toList();
        final changes=[for(final e in sent){'kind':e.key,'id':e.value['id'],'expected_revision':ack(e.key,e.value['id'] as String)?['revision']??0,'expected_digest':ack(e.key,e.value['id'] as String)?['digest'],'deleted':e.value['is_deleted']==true,'payload':e.value}];
        final result=await AuthApi.metadataSyncR98('push',changes:changes);check();
        if(result['version']!=3||result['results'] is! List||(result['results'] as List).length!=sent.length)throw StateError('Invalid metadata batch acknowledgement');
        for(var i=0;i<sent.length;i++){
          final raw=(result['results'] as List)[i];if(raw is! Map)throw StateError('Invalid sync acknowledgement');
          final row=Map<String,dynamic>.from(raw),entry=sent[i];final id=entry.value['id'] as String;
          if(row['kind']!=entry.key||row['id']!=id||row['revision'] is! int)throw StateError('Invalid sync acknowledgement');
          if(row['state']=='accepted'){await acknowledge(entry.key,id,row['revision'] as int,_signature(entry.value),row['digest'] as String,row['deleted']==true);count++;}
          else if(row['state']=='conflict'){
            // An unknown or disappeared server row requires an explicit resync.
            if(!await merge(row))throw StateError('Metadata conflict requires review');
          }else{throw StateError('Unknown sync result');}
        }
        if(dirty.length>sent.length)throw StateError('More device changes remain; select sync again');
      }
      return count;
    }finally{_running=false;}
  }
  /// Re-scan the server after a cursor mismatch/restore. Do not erase local
  /// records or acknowledgements automatically; conflicts remain explicit.
  static Future<void> restartPull() async {
    if(_running)throw StateError('Sync running');
    final owner=AccountScope.id,epoch=AuthApi.sessionGeneration;
    final box=await Hive.openBox<dynamic>('campus_metadata_sync_r98');
    if(!AccountScope.active||AccountScope.id!=owner||AuthApi.sessionGeneration!=epoch)throw StateError('Account changed');
    await box.delete('$owner::r98::cursor_v3');
  }
}
