import 'dart:convert';
import 'dart:async';
import 'package:crypto/crypto.dart';
import 'academic_document_index_r214.dart';
import 'logical_route_m50a.dart';
import 'document_storage_budget_m36a.dart';
import 'document_text_extractor.dart';
import 'document_image_bounds_r214.dart';
import 'photo_text_recognizer.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'private_recovery_r123.dart';
import 'academic_revision_cache_r98.dart';

/// Reviewed notes in an encrypted Hive replacement. Originals remain in the separate existing library.
class LessonNotesStorage {
  LessonNotesStorage._();
  static const boxName = 'campus_lesson_notes_v1';
  static const encryptedBoxName = 'campus_lesson_notes_encrypted_r213';
  static const _keyName = 'cw.notes.encryption.r213';
  static const _secure = FlutterSecureStorage();
  static const maxNotes = 500, maxBytes = 8*1024*1024, maxText = 30000;
  static Box<dynamic>? _box, _witness;
  static Future<void>? _opening;
  static Future<void> _tail = Future<void>.value();
  static final changes = ValueNotifier<int>(0);
  static Future<T> _serial<T>(Future<T> Function() task){final result=_tail.then((_)=>task());_tail=result.then<void>((_) {},onError:(Object _,StackTrace _){});return result;}
  static Future<void> initialize() async {
    if (_box?.isOpen == true && _witness?.isOpen == true) return;
    final current=_opening??=_initialize();
    try {await current;} finally {if(identical(_opening,current))_opening=null;}
  }
  static const materialsBoxName='campus_shared_materials_034e', encryptedMaterialsBoxName='campus_shared_materials_encrypted_r213';
  static Future<Box<dynamic>>? _materialsOpening;
  static Box<dynamic>? _materials, _materialWitness;
  static bool get available=>_box?.isOpen==true&&_witness?.isOpen==true;
  static bool sameValue(Object? a,Object? b){
    if(a is List&&b is List){if(a.length!=b.length)return false;for(var i=0;i<a.length;i++){if(!sameValue(a[i],b[i]))return false;}return true;}
    if(a is Map&&b is Map){if(a.length!=b.length)return false;for(final k in a.keys){if(!b.containsKey(k)||!sameValue(a[k],b[k]))return false;}return true;}
    return a==b;
  }
  // Copy, flush, reopen and verify before removing the old box. Interrupted
  // migrations retry identically; divergence preserves both copies for review.
  static Future<Box<dynamic>> migrate(Box<dynamic> legacy,Box<dynamic> replacement,List<int> key) async {
    for(final k in legacy.keys){if(replacement.containsKey(k)&&!sameValue(replacement.get(k),legacy.get(k)))throw StateError('Material migration requires review.');}
    for(final k in legacy.keys){if(!replacement.containsKey(k))await replacement.put(k,legacy.get(k));}
    await replacement.flush();final name=replacement.name;await replacement.close();
    final reopened=await Hive.openBox<dynamic>(name,encryptionCipher:HiveAesCipher(key));
    for(final k in legacy.keys){if(!reopened.containsKey(k)||!sameValue(reopened.get(k),legacy.get(k)))throw StateError('Material migration verification failed.');}
    await legacy.deleteFromDisk();return reopened;
  }
  static Future<Box<dynamic>> _encrypted(String oldName,String newName,String keyName) async {
    var encoded=await _secure.read(key:keyName);
    if(encoded==null){if(await Hive.boxExists(newName))throw StateError('Local encryption key unavailable.');encoded=base64Encode(Hive.generateSecureKey());await _secure.write(key:keyName,value:encoded);if(await _secure.read(key:keyName)!=encoded)throw StateError('Unable to verify local encryption key.');}
    final key=base64Decode(encoded);if(key.length!=32)throw const FormatException('Invalid local material key.');
    var box=await Hive.openBox<dynamic>(newName,encryptionCipher:HiveAesCipher(key));
    if(await Hive.boxExists(oldName)){final legacy=await Hive.openBox<dynamic>(oldName);box=await migrate(legacy,box,key);}
    return box;
  }
  static StreamSubscription<dynamic>? _notesWatch,_witnessWatch,_materialsWatch;
  static Future<void> _initialize() async {
    final box=await _encrypted(boxName,encryptedBoxName,_keyName);
    final witness=await Hive.openBox<dynamic>('campus_metadata_sync_r98');
    // Complete interrupted explicit deletions without exposing the old text.
    var purged=false;
    for(final k in box.keys.toList()){if(k is! String)continue;final split=k.indexOf('::lesson_note::');if(split<=0)continue;final owner=k.substring(0,split),id=k.substring(split+'::lesson_note::'.length),row=box.get(k);if(row is Map&&!PrivateRecoveryR123.deleted(row)&&PrivateRecoveryR123.recordDeleted(witness,owner,'lesson_note',id)){await box.put(k,{'id':id,'updated_at':DateTime.now().toUtc().toIso8601String(),'deleted':true,'is_deleted':true});purged=true;}}
    await box.flush();if(purged)await box.compact();
    await _notesWatch?.cancel();await _witnessWatch?.cancel();_box=box;_witness=witness;
    _notesWatch=box.watch().listen((_)=>changes.value++);
    _witnessWatch=witness.watch().listen((e){if(e.key is String&&((e.key as String).contains('::private_tombstone_r123::lesson_note::')||(e.key as String).contains('::private_tombstone_r123::revision_portable::')))changes.value++;});
  }
  static Future<Box<dynamic>> openMaterials() async {
    if(_materials?.isOpen==true&&_materialWitness?.isOpen==true)return _materials!;
    final future=_materialsOpening??=_initializeMaterials();
    try{return await future;}finally{if(identical(_materialsOpening,future))_materialsOpening=null;}
  }
  static String materialDeletionKey(String key){
    final split=key.indexOf('::');if(split<=0||split+2>=key.length)throw StateError('Invalid material identity.');
    return PrivateRecoveryR123.witnessKey(key.substring(0,split),'material',key.substring(split+2));
  }
  static bool materialDeleted(Box<dynamic> box,String key){final split=key.indexOf('::');if(split<=0||split+2>=key.length)throw StateError('Invalid material identity.');return PrivateRecoveryR123.recordDeleted(box,key.substring(0,split),'material',key.substring(split+2));}
  static bool materialVisible(String key){
    if(!AccountScope.active||!key.startsWith('${AccountScope.id}::'))return false;
    final witness=_materialWitness;
    return witness!=null&&witness.isOpen&&!materialDeleted(witness,key);
  }
  static Future<Box<dynamic>> _initializeMaterials() async {
    await PhotoTextRecognizer.cleanupStaleImports();
    final witness=await Hive.openBox<dynamic>('campus_metadata_sync_r98');
    final box=await _encrypted(materialsBoxName,encryptedMaterialsBoxName,'cw.materials.encryption.r213');
    // A crash after the durable witness or a stale legacy copy must not expose
    // an already deleted original. Do not reset the witness during recovery.
    var purged=false;
    for(final k in box.keys.toList()){
      if(k is String&&k.contains('::')&&materialDeleted(witness,k)){await box.delete(k);purged=true;}
    }
    await box.flush();if(purged)await box.compact();await _materialsWatch?.cancel();_materialWitness=witness;_materials=box;_materialsWatch=box.watch().listen((_)=>changes.value++);return box;
  }
  static const materialMaxBytes=DocumentStorageBudgetM36A.maxBytes,materialMaxCount=DocumentStorageBudgetM36A.maxDocuments;
  /// Snapshot of the same managed rows counted by admission. Never expose another
  /// account's keys or contents; hidden tombstoned rows still consume capacity.
  static ({int bytes,int count,Map<String,int> sizes}) materialUsage(Box<dynamic> box,String owner,int generation){
    PrivateRecoveryR123.check(owner,generation);
    if(!box.isOpen)throw StateError('Document library closed.');
    var total=0,count=0;final sizes=<String,int>{};
    for(final k in box.keys){
      if(k is! String||!k.startsWith('$owner::'))continue;
      final raw=box.get(k);
      if(raw is! Map||raw['bytes'] is! Uint8List)throw StateError('Unreadable existing material.');
      final size=DocumentStorageBudgetM36A.rowBytes(k,raw);total+=size;count++;
      if(materialVisible(k))sizes[k]=size;
    }
    PrivateRecoveryR123.check(owner,generation);
    return (bytes:total,count:count,sizes:Map.unmodifiable(sizes));
  }
  // All quota decisions run inside the existing serialized encrypted-box mutation.
  // Count physical live values even if a deletion witness hides them until cleanup.
  static void _checkMaterialGrowth(Box<dynamic> box,String owner,String key,Map next,{required bool adding}){
    var total=0,count=0,priorBytes=0;
    for(final k in box.keys){
      if(k is! String||!k.startsWith('$owner::'))continue;
      final raw=box.get(k);
      if(raw is! Map||raw['bytes'] is! Uint8List)throw StateError('Unreadable existing material.');
      final size=DocumentStorageBudgetM36A.rowBytes(k,raw);
      total+=size;count++;if(k==key)priorBytes=size;
    }
    DocumentStorageBudgetM36A.checkMutation(total:total,count:count,oldBytes:priorBytes,newBytes:DocumentStorageBudgetM36A.rowBytes(key,next),adding:adding);
  }
  static void _materialGuard(String owner,int generation,void Function() guard){
    PrivateRecoveryR123.check(owner,generation);guard();PrivateRecoveryR123.check(owner,generation);
  }
  static Map<dynamic,dynamic> _material(Box<dynamic> box,String owner,String key){
    if(!key.startsWith('$owner::')||!materialVisible(key))throw StateError('Material access changed.');
    final row=box.get(key);if(row is! Map||row['bytes'] is! Uint8List)throw StateError('Unreadable material.');return row;
  }
  // Originals and extracted text are written atomically to the same encrypted
  // record. All mutation operations share the existing local serial boundary.
  static Future<String> addMaterial(String name,bool pdf,Uint8List bytes,{required void Function() guard,void Function()? onDuplicate}){
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{
      final box=await openMaterials();_materialGuard(owner,generation,guard);
      DocumentStorageBudgetM36A.checkImportSize(bytes.length,pdf);
      if(name.trim().isEmpty||name.length>240)throw const FormatException('Invalid document name.');
      if(pdf){DocumentTextExtractor.validatePdf(bytes);}else{DocumentImageBoundsR214.validate(bytes);}
      for(final k in box.keys){if(k is! String||!k.startsWith('$owner::')||!materialVisible(k))continue;final raw=box.get(k);if(raw is! Map||raw['bytes'] is! Uint8List)throw StateError('Unreadable existing material.');if(sameValue(raw['bytes'],bytes)){_materialGuard(owner,generation,guard);onDuplicate?.call();return k;}}
      final key='$owner::${DateTime.now().microsecondsSinceEpoch}';if(box.containsKey(key)||!materialVisible(key))throw StateError('Retry document import.');
      final next={'name':name,'pdf':pdf,'bytes':bytes,'academic':false,'course_id':'','revision':1};
      _checkMaterialGrowth(box,owner,key,next,adding:true);
      _materialGuard(owner,generation,guard);
      await box.put(key,next);await box.flush();changes.value++;
      _materialGuard(owner,generation,guard);return key;
    });
  }
  /// Existing records without an explicit opt-in are private by default. A
  /// permission change discards the derived index; preparing again is explicit.
  static Future<void> classifyMaterial(String key,{required int expectedRevision,required bool academic,required String courseId,required void Function() guard}){
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{
      final box=await openMaterials();_materialGuard(owner,generation,guard);final row=_material(box,owner,key);
      if((row['revision']??0)!=expectedRevision)throw StateError('Document permission changed. Review again.');
      if(courseId.length>100)throw const FormatException('Invalid course.');
      final next=Map<dynamic,dynamic>.from(row)..remove('index');
      next['academic']=academic;next['course_id']=academic?courseId:'';next['revision']=(row['revision'] is int?row['revision'] as int:0)+1;
      if(!academic){next.remove('text');next.remove('pages');next.remove('prepared_hash');}
      _checkMaterialGrowth(box,owner,key,next,adding:false);
      _materialGuard(owner,generation,guard);await box.put(key,next);await box.flush();changes.value++;
    });
  }
  static Future<void> prepareMaterial(String key,int revision,String text,{List<dynamic>? pages,required void Function() guard}){
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{
      final box=await openMaterials();_materialGuard(owner,generation,guard);final row=_material(box,owner,key);
      if(row['academic']!=true||row['revision']!=revision)throw StateError('Document permission changed.');
      final index=AcademicDocumentIndexR214.build(text,pages:pages);
      final next=Map<dynamic,dynamic>.from(row)..remove('pages');
      next['text']=text;next['prepared_hash']=AcademicDocumentIndexR214.digest(text);next['index']=index;next['revision']=revision+1;if(pages!=null)next['pages']=pages;
      _checkMaterialGrowth(box,owner,key,next,adding:false);
      _materialGuard(owner,generation,guard);await box.put(key,next);await box.flush();changes.value++;
    });
  }
  static Future<void> deleteMaterial(String key,{required void Function() guard}){
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{
      final box=await openMaterials();_materialGuard(owner,generation,guard);
      if(!key.startsWith('$owner::')||!box.containsKey(key))throw StateError('Material access changed.');
      final witness=_materialWitness!;
      await witness.put(materialDeletionKey(key),true);await witness.flush();AcademicRevisionCacheR98.clear();changes.value++;
      // Once witnessed, finish the originally authorized account-specific
      // deletion even if the UI/account changed during the disk write.
      await box.delete(key);await box.flush();changes.value++;
    });
  }
  // Complete already-authorized deletion witnesses after sync or recovery.
  // The local identity remains authoritative even if physical cleanup is interrupted.
  static Future<void> purgeWitnessed(String owner,int generation)=>_serial(()async{
    PrivateRecoveryR123.check(owner,generation);await initialize();PrivateRecoveryR123.check(owner,generation);
    final notes=_db,witness=_witness!,prefix='$owner::lesson_note::';var changed=false;
    for(final key in notes.keys.toList()){PrivateRecoveryR123.check(owner,generation);if(key is! String||!key.startsWith(prefix))continue;final id=key.substring(prefix.length),row=notes.get(key);if(row is Map&&!PrivateRecoveryR123.deleted(row)&&PrivateRecoveryR123.recordDeleted(witness,owner,'lesson_note',id)){await notes.put(key,{'id':id,'updated_at':DateTime.now().toUtc().toIso8601String(),'deleted':true,'is_deleted':true});changed=true;}}
    if(changed){await notes.flush();await notes.compact();}PrivateRecoveryR123.check(owner,generation);changed=false;
    final materials=await openMaterials();PrivateRecoveryR123.check(owner,generation);
    for(final key in materials.keys.toList()){PrivateRecoveryR123.check(owner,generation);if(key is String&&key.startsWith('$owner::')&&materialDeleted(witness,key)){await materials.delete(key);changed=true;}}
    if(changed){await materials.flush();await materials.compact();}PrivateRecoveryR123.check(owner,generation);AcademicRevisionCacheR98.clear();changes.value++;
  });
  static bool readyMaterial(Object? row)=>row is Map&&row['academic']==true&&row['revision'] is int&&row['text'] is String&&row['prepared_hash']==AcademicDocumentIndexR214.digest(row['text'] as String)&&AcademicDocumentIndexR214.valid(row['text'] as String,row['index']);
  static bool currentMaterial(Box<dynamic> box,String owner,int generation,String key,int revision){
    try{PrivateRecoveryR123.check(owner,generation);if(!box.isOpen||!key.startsWith('$owner::')||!materialVisible(key))return false;final row=box.get(key);return readyMaterial(row)&&row['revision']==revision;}catch(_){return false;}
  }
  // Shared, read-only retrieval contract. The consumer must recheck its own
  // feature entitlement and protected-study authorization before publication.
  static List<Map<String,dynamic>> materialExcerpts(Box<dynamic> box,String owner,int generation,{String query='',String? documentKey,String? courseId,Set<String>? allowedCourseIds,String? answerMode}){
    PrivateRecoveryR123.check(owner,generation);
    if({'appraise','evidence_practice'}.contains(answerMode))return ['arguments','evidence','limitations','applications'].expand((f)=>materialExcerpts(box,owner,generation,query:query,documentKey:documentKey,courseId:courseId,allowedCourseIds:allowedCourseIds,answerMode:f).take(1).map((r)=>{...r,'facet':f,'coverage_limited':true})).toList();
    final facets=AcademicDocumentIndexR214.academicFacets(answerMode);if(facets.isNotEmpty||answerMode=='practice')return (answerMode=='practice'?['define','explain']:facets).expand((f)=>materialExcerpts(box,owner,generation,query:query,documentKey:documentKey,courseId:courseId,allowedCourseIds:allowedCourseIds,answerMode:f).take(answerMode=='practice'?3:{'essay','claim_review'}.contains(answerMode)?1:2).map((r)=>{...r,'facet':f,if(answerMode!='practice')'coverage_limited':true})).take(answerMode=='essay'?6:5).toList();
    final out=<Map<String,dynamic>>[],groups=<List<Map<String,dynamic>>>[];
    if(query.trim().length<2||query.trim().length>100||!LogicalRouteM50A.instructionSafe(query))return out;
    var seen=0;
    for(final k in box.keys){if(k is! String||!k.startsWith('$owner::')||!materialVisible(k))continue;if(++seen>materialMaxCount)break;if(documentKey!=null&&k!=documentKey)continue;
      final row=box.get(k);if(row is! Map||!readyMaterial(row)||(courseId!=null&&row['course_id']!=courseId)||(allowedCourseIds!=null&&(row['course_id']??'')!=''&&!allowedCourseIds.contains(row['course_id'])))continue;
      final indexed=AcademicDocumentIndexR214.search(row['text'] as String,row['index'],query,allHits:answerMode!=null);
      final seenPages=<dynamic>{};
      final candidates=answerMode==null?indexed:indexed.where((h)=>seenPages.add(h['page'])).expand((h)=>AcademicDocumentIndexR214.answerStatements(row['text'] as String,row['index'],h,query,answerMode,pages:row['pages'] as List<dynamic>?)).toList();
      final seenRanges=<String>{},seenText=<String>{};final group=<Map<String,dynamic>>[];
      for(final hit in candidates){
        if(!LogicalRouteM50A.instructionSafe('${row['name']??'Material'}')||!LogicalRouteM50A.instructionSafe(hit['text'] as String)||!seenRanges.add('${hit['start']}:${hit['end']}'))continue;
        if(!AcademicDocumentIndexR214.currentHit(row['text'] as String,row['index'],hit,pages:row['pages'] as List<dynamic>?))continue;
        if(answerMode!=null&&!seenText.add(hit['text'] as String))continue;
        (answerMode==null?out:group).add({...hit,'title':row['name']??'Material','source_kind':'material','document_key':k,'revision':row['revision'],'course_id':row['course_id']??'','prepared_sha256':row['prepared_hash'],'page_map_sha256':AcademicDocumentIndexR214.pageMapDigest(row['text'] as String,row['pages'] as List<dynamic>?),'passage_sha256':AcademicDocumentIndexR214.digest(hit['text'] as String),if(answerMode!=null)'source_date':AcademicDocumentIndexR214.labelledDate(row['text'] as String,DateTime.now())});
        if(group.length==5)break;
      }
      if(group.isNotEmpty)groups.add(group);
      // Bound retained candidates independently of the number of documents.
      if(out.length>15){out.sort((a,b)=>(b['score'] as int).compareTo(a['score'] as int));out.removeRange(15,out.length);}
    }
    if(answerMode!=null){for(var i=0;i<5;i++){for(final g in groups){if(g.length>i)out.add(g[i]);}}final limited=out.length>5||groups.any((g)=>g.length==5);PrivateRecoveryR123.check(owner,generation);return out.take(5).map((r)=>{...r,'coverage_limited':limited}).toList();}
    out.sort((a,b)=>(b['score'] as int).compareTo(a['score'] as int));PrivateRecoveryR123.check(owner,generation);return out.take(5).toList();
  }
  static Map<String,dynamic>? materialGenerationPassage(Box<dynamic> box,String owner,int generation,String query,{Set<String>? allowedCourseIds}){
    for(final hit in materialExcerpts(box,owner,generation,query:query,allowedCourseIds:allowedCourseIds)){
      final key=hit['document_key'] as String,rev=hit['revision'] as int;
      if(!currentMaterial(box,owner,generation,key,rev))continue;
      final row=box.get(key) as Map;
      final selected=AcademicDocumentIndexR214.generationPassage(row['text'] as String,hit,query,pages:row['pages'] as List<dynamic>?);
      if(selected!=null){final witness={...selected,'passage_sha256':AcademicDocumentIndexR214.digest(selected['text'] as String),'original_sha256':sha256.convert(row['bytes'] as Uint8List).toString()};if(generationPassageCurrent(box,owner,generation,witness))return witness;}
    }
    return null;
  }
  static bool generationPassageCurrent(Box<dynamic> box,String owner,int generation,Map<String,dynamic> passage){
    try{
      final key=passage['document_key'] as String,rev=passage['revision'] as int;
      if(!currentMaterial(box,owner,generation,key,rev))return false;
      final row=box.get(key) as Map,source=row['text'] as String;
      final text=passage['text'] as String;
      return AcademicDocumentIndexR214.currentHit(source,row['index'],passage,pages:row['pages'] as List<dynamic>?)&&text!=source.trim()&&text.length>=40&&utf8.encode(text).length<=480&&(row['course_id']??'')==passage['course_id']&&(row['name']??'Material')==passage['title']&&row['prepared_hash']==passage['prepared_sha256']&&AcademicDocumentIndexR214.pageMapDigest(source,row['pages'] as List<dynamic>?)==passage['page_map_sha256']&&AcademicDocumentIndexR214.digest(text)==passage['passage_sha256']&&sha256.convert(row['bytes'] as Uint8List).toString()==passage['original_sha256'];
    }catch(_){return false;}
  }
  // Backup retains the historical logical box name, never the device key.
  static Future<Box<dynamic>> openForBackup() async {await initialize();return _db;}
  static bool hidden(String owner,String id)=>_witness==null||!_witness!.isOpen||PrivateRecoveryR123.recordDeleted(_witness!,owner,'lesson_note',id);
  static void checkGrowth(Box<dynamic> box,String owner,String key,Map row){
    if(PrivateRecoveryR123.deleted(row))return;
    final text=row['text'],title=row['title'];
    if(text is! String||text.trim().isEmpty||text.length>maxText||title is! String||title.length>120)throw const FormatException('Notes exceed local text limits.');
    int count=0,bytes=0;for(final k in box.keys){if(k is! String||!k.startsWith('$owner::lesson_note::'))continue;final old=box.get(k);if(old is Map&&!PrivateRecoveryR123.deleted(old)){count++;bytes+=utf8.encode(jsonEncode(old)).length;}}
    final prior=box.get(key),oldSize=prior is Map&&!PrivateRecoveryR123.deleted(prior)?utf8.encode(jsonEncode(prior)).length:0;
    final newSize=utf8.encode(jsonEncode(row)).length;
    if((oldSize==0&&count>=maxNotes)||(bytes-oldSize+newSize>maxBytes&&newSize>oldSize))throw StateError('Local notes storage limit reached. Export or delete notes first.');
  }

  static Box<dynamic> get _db {
    final box = _box;
    if (box == null || !box.isOpen) throw StateError('Lesson notes storage not initialized');
    return box;
  }

  // Protected auxiliary record in the existing encrypted vault. Never exposed
  // as a note, material, or generic backup row.
  static Object? cachedRevisionWitness(String key)=>_db.get(key);
  static Future<void> writeRevisionWitness(String key,Object value,String owner,int generation)async{
    if(key!=PrivateRecoveryR123.graphKey(owner))throw StateError('Invalid revision witness key');
    await _serial(()async{await initialize();PrivateRecoveryR123.check(owner,generation);await _db.put(key,value);await _db.flush();PrivateRecoveryR123.check(owner,generation);});
  }
  static List<Map<String, dynamic>> all() {
    final records = <Map<String, dynamic>>[];
    for (final key in _db.keys) {
      if (!AccountScope.owns(key) || !key.toString().startsWith('${AccountScope.id}::lesson_note::')) continue;
      final raw = _db.get(key);
      if (raw is Map && raw['id']==key.toString().substring('${AccountScope.id}::lesson_note::'.length) && !PrivateRecoveryR123.deleted(raw) && !hidden(AccountScope.id,key.toString().substring('${AccountScope.id}::lesson_note::'.length))) records.add(Map<String, dynamic>.from(raw));
    }
    records.sort((a, b) => (b['updated_at'] ?? '').toString().compareTo((a['updated_at'] ?? '').toString()));
    return records;
  }

  /// Manual additive recovery; never replace a divergent local record.
  static Future<void> mergeFromCloud(Map<String, dynamic> remote) {
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{await initialize();PrivateRecoveryR123.check(owner,generation);
    final key=AccountScope.key('lesson_note::${remote['id']}');
    final box=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    final witness=PrivateRecoveryR123.witnessKey(owner,'lesson_note','${remote['id']}');
    if(PrivateRecoveryR123.recordDeleted(box,owner,'lesson_note','${remote['id']}')&&!PrivateRecoveryR123.deleted(remote))throw StateError('Known deleted record requires review');
    final next=PrivateRecoveryR123.additive(_db.get(key),remote,'id');
    if(next!=null){checkGrowth(_db,owner,key,next);await _db.put(key,next);}
    PrivateRecoveryR123.check(owner,generation);
    if(PrivateRecoveryR123.deleted(remote)){await box.put(witness,true);await box.flush();AcademicRevisionCacheR98.clear();}
    });
  }

  static Future<String> save({String? id, required String title, required String text,
    String courseId = '', String courseName = '', String courseCode = '', void Function()? beforeWrite, bool createOnly=false}) {
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{await initialize();PrivateRecoveryR123.check(owner,generation);
    if (text.trim().isEmpty) throw ArgumentError('Notes text is empty');
    final now = DateTime.now().toUtc();
    final identifier = id ?? '${now.microsecondsSinceEpoch}_${title.hashCode.abs()}';
    if(identifier.isEmpty||identifier.length>100||identifier.contains('::'))throw const FormatException('Invalid note identity.');
    final witness=await PrivateRecoveryR123.witness(owner,generation);PrivateRecoveryR123.check(owner,generation);
    if(PrivateRecoveryR123.recordDeleted(witness,owner,'lesson_note',identifier))throw StateError('Known deleted note requires review');
    final previous = _db.get(AccountScope.key('lesson_note::$identifier'));
    if(createOnly&&previous!=null)throw StateError('Already accepted or edited; no overwrite.');
    PrivateRecoveryR123.requireWritable(previous);
    final prior = previous is Map ? Map<String, dynamic>.from(previous) : null;
    final changed = prior == null || (prior['text'] ?? '').toString().trim() != text.trim();
    final meaningfulAt = !createOnly && changed && text.trim().length >= 20
        ? now.toIso8601String()
        : (prior?['meaningful_updated_at'] ?? prior?['updated_at'] ?? '').toString();
    beforeWrite?.call();
    PrivateRecoveryR123.check(owner,generation);
    final key=AccountScope.key('lesson_note::$identifier');
    final row=<String, dynamic>{
      'id': identifier, 'title': title.trim(), 'text': text.trim(),
      'course_id': courseId, 'course_name': courseName, 'course_code': courseCode,
      'updated_at': now.toIso8601String(),
      'meaningful_updated_at': meaningfulAt,
    };
    checkGrowth(_db,owner,key,row);
    await _db.put(key,row);PrivateRecoveryR123.check(owner,generation);
    return identifier;
    });
  }
  static Future<void> remove(String id,{void Function()? beforeWrite}) {
    final owner=AccountScope.id,generation=AccountScope.generation;
    return _serial(()async{await initialize();PrivateRecoveryR123.check(owner,generation);
      final key=AccountScope.key('lesson_note::$id'),raw=_db.get(AccountScope.key('lesson_note::$id'));
      if(raw is! Map||raw['id']!=id||PrivateRecoveryR123.deleted(raw))throw StateError('Note changed.');
      beforeWrite?.call();
      final marker=PrivateRecoveryR123.witnessKey(owner,'lesson_note',id);
      await _witness!.put(marker,true);await _witness!.flush();AcademicRevisionCacheR98.clear();
      PrivateRecoveryR123.check(owner,generation);
      await _db.put(key,{'id':id,'updated_at':DateTime.now().toUtc().toIso8601String(),'deleted':true,'is_deleted':true});
      await _db.flush();PrivateRecoveryR123.check(owner,generation);
    });
  }
}
