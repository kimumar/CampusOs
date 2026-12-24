import 'dart:convert';
import 'dart:math';
import 'package:crypto/crypto.dart';
import 'lesson_notes_storage.dart';
import 'academic_revision_cache_r98.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';

/// Manual legacy recovery is additive, never a timestamp-based authority.
class PrivateRecoveryR123 {
  static String witnessKey(String owner,String kind,String id)=>'$owner::private_tombstone_r123::$kind::$id';
  static Future<Box<dynamic>> witness(String owner,int generation) async {
    final box=await Hive.openBox<dynamic>('campus_metadata_sync_r98');
    check(owner,generation);return box;
  }
  static void check(String owner,int generation){if(AccountScope.generation!=generation||AccountScope.id!=owner)throw StateError('Account changed');}
  static const revisionSlots={'brain_links':'graph_local_only','brain_interventions_r90':'trial_local_only','practice':'practice_local_only'};
  static String revisionKey(String owner,String slot)=>witnessKey(owner,'revision_category',slot);
  static bool revisionFenceNeeded(String slot,Map before,Map after){
    if(!revisionSlots.containsKey(slot))return false;
    if(slot=='practice'&&jsonEncode(canonical(before['adaptive_exclusions']??[]))!=jsonEncode(canonical(after['adaptive_exclusions']??[])))return true;
    List<String> ids(Map state,String field)=>((state[field] as List?)??[]).whereType<Map>().map((r)=>field=='links'?jsonEncode([r['from'],r['to']]):jsonEncode(r['id'])).toList();
    final fields=slot=='brain_links'?['links']:slot=='brain_interventions_r90'?['entries']:['attempts','shared_attempts'];
    return fields.any((field)=>ids(before,field).any((id)=>!ids(after,field).contains(id)));
  }
  static Future<bool> revisionFenced(String owner,int generation,String slot)async{
    if(!revisionSlots.containsKey(slot))return false;
    final box=await witness(owner,generation);final portable=await readPortable(owner,generation);check(owner,generation);
    return box.containsKey(revisionKey(owner,slot))||portable.containsKey('clear_id')||(slot=='practice'&&(portable.containsKey('practice_ids')||portable.containsKey('adaptive_decisions')))||(slot=='brain_interventions_r90'&&(portable.containsKey('trial_ids')||portable.containsKey('trial_digests')))||(slot=='brain_links'&&(portable.containsKey('graph_ids')||portable.containsKey('graph_digests')));
  }
  static Future<void> fenceRevision(String owner,int generation,String slot)async{
    if(!revisionSlots.containsKey(slot))throw StateError('Unknown revision category');
    final box=await witness(owner,generation);check(owner,generation);await box.put(revisionKey(owner,slot),true);await box.flush();check(owner,generation);
  }
  // Opaque revision IDs and preference decisions, never academic text. Old
  // category fences remain authoritative when their exact deleted IDs are unknown.
  static String portableKey(String owner)=>witnessKey(owner,'revision_portable','v1');
  static const portableFields={'clear_id','trial_ids','practice_ids','graph_ids','graph_digests','trial_digests','record_digests','adaptive_decisions','adaptive_events'};
  // The existing encrypted notes vault holds graph pair witnesses because a
  // topic pair can contain private labels. The metadata box carries only a
  // presence marker and opaque deletion/decision metadata.
  static String graphKey(String owner)=>'$owner::revision_privacy::graph_ids';
  static String graphMarker(String owner)=>witnessKey(owner,'revision_portable','graph_protected');
  static Future<void> _tail=Future<void>.value();
  static Future<T> serial<T>(Future<T> Function() run){final result=_tail.then((_)=>run());_tail=result.then<void>((_) {},onError:(Object _,StackTrace _){});return result;}
  static Map<String,dynamic> cachedPortable(String owner,int generation){
    check(owner,generation);
    if(!Hive.isBoxOpen('campus_metadata_sync_r98'))throw StateError('Deletion metadata unavailable');
    final box=Hive.box<dynamic>('campus_metadata_sync_r98');
    final base=portablePrivacy(box.get(portableKey(owner))??{});
    if(base.containsKey('graph_ids'))throw StateError('Unprotected graph metadata requires review');
    if(box.containsKey(graphMarker(owner))){
      final graph=LessonNotesStorage.cachedRevisionWitness(graphKey(owner));
      if(graph is! List||graph.isEmpty)throw StateError('Protected graph witness unavailable; review required');
      base['graph_ids']=graph;
    }
    final records=Set<String>.from(base['record_digests']??[]);
    for(final key in box.keys){if(key is! String)continue;for(final kind in recordKinds){final prefix=witnessKey(owner,kind,'');if(key.startsWith(prefix)&&key.length>prefix.length&&box.get(key)==true)records.add(recordDigest(owner,kind,key.substring(prefix.length)));}}
    if(records.isNotEmpty)base['record_digests']=records.toList()..sort();
    return portablePrivacy(base);
  }
  static Future<Map<String,dynamic>> readPortable(String owner,int generation)async{
    final box=await witness(owner,generation);check(owner,generation);
    if(box.containsKey(graphMarker(owner))){await LessonNotesStorage.initialize();check(owner,generation);}
    return cachedPortable(owner,generation);
  }
  static Future<void> writePortable(String owner,int generation,Map value)async{
    final next=portablePrivacy(value),box=await witness(owner,generation);check(owner,generation);
    // Convert graph pair labels into the same opaque account-bound identities
    // already accepted by the server and browser. A single durable write now
    // precedes publication; no new marker can be stranded before its payload.
    final existing=await readPortable(owner,generation);check(owner,generation);
    final safe=opaqueGraph(owner,next);
    final prior=opaqueGraph(owner,existing);
    for(final key in ['graph_digests','record_digests','trial_digests','trial_ids','practice_ids']){
      if(!Set<String>.from(safe[key]??[]).containsAll(List<String>.from(prior[key]??[])))throw StateError('Deletion witness cannot be discarded');
    }
    if(prior['clear_id']==safe['clear_id']){final merged=mergeAdaptive(prior,safe);if(!same(merged['decisions'],safe['adaptive_decisions']??{})||!same(merged['events'],safe['adaptive_events']??{}))throw StateError('Personalization witness cannot be discarded');}
    await box.put(portableKey(owner),safe);await box.flush();check(owner,generation);
    // Old protected graph labels are retained in their encrypted box for legacy
    // recovery. Remove their marker only after opaque equivalents are durable.
    if(box.containsKey(graphMarker(owner))){await box.delete(graphMarker(owner));await box.flush();check(owner,generation);}
    AcademicRevisionCacheR98.clear();
  }
  // Call under the existing revision serialization lock, after durable metadata.
  // Purge only the current account and only identities already witnessed.
  static Future<void> purgeRecallWitnessesLocked(String owner,int generation)async{
    final meta=await witness(owner,generation);check(owner,generation);
    final privacy=portablePrivacy(meta.get(portableKey(owner))??{});
    if((privacy['record_digests'] as List? ?? []).isEmpty&&!meta.keys.any((k)=>k is String&&(k.startsWith('$owner::private_tombstone_r123::recall::')||k.startsWith('$owner::private_tombstone_r123::recall_session::'))))return;
    var anyChanged=false;
    for(final kind in ['recall','recall_session']){final box=await Hive.openBox<dynamic>(kind=='recall'?'campus_recall_v1':'campus_recall_sessions_v1');check(owner,generation);final prefix='$owner::$kind::';var changed=false;
      for(final key in box.keys.toList()){check(owner,generation);if(key is! String||!key.startsWith(prefix))continue;final id=key.substring(prefix.length);if(recordDeleted(meta,owner,kind,id)){if(kind=='recall'){await box.delete(key);changed=true;}else{final row=box.get(key);if(row is Map&&!deleted(row)){await box.put(key,{'session_id':id,'updated_at':DateTime.now().toUtc().toIso8601String(),'deleted':true,'is_deleted':true});changed=true;}}}}
      if(changed){await box.flush();await box.compact();anyChanged=true;}check(owner,generation);
    }
    final revision=await Hive.openBox<dynamic>('campus_academic_m02_v1');check(owner,generation);final key='$owner::m02::bank',bank=revision.get(key);
    if(bank is Map){final next=Map<String,dynamic>.from(bank)..removeWhere((id,_)=>recordDeleted(meta,owner,'recall',id));check(owner,generation);if(!same(bank,next)){await revision.put(key,next);await revision.flush();await revision.compact();anyChanged=true;}}
    check(owner,generation);if(anyChanged)AcademicRevisionCacheR98.clear();
  }
  // Unknown legacy marker cannot establish individual deleted identities.
  // Student may explicitly quarantine the prerequisite category, never scores.
  static Future<bool> unknownGraphWitness(String owner,int generation)async{
    final box=await witness(owner,generation);if(!box.containsKey(graphMarker(owner)))return false;await LessonNotesStorage.initialize();check(owner,generation);final graph=LessonNotesStorage.cachedRevisionWitness(graphKey(owner));return graph is! List||graph.isEmpty||graph.length>4096||graph.any((id)=>!_graphIdentity(id))||graph.toSet().length!=graph.length;
  }
  static Future<void> quarantineUnknownGraph(String owner,int generation)=>serial(()async{
    if(!await unknownGraphWitness(owner,generation))throw StateError('Graph history changed; review again');
    final meta=await witness(owner,generation);check(owner,generation);await meta.put(revisionKey(owner,'brain_links'),true);await meta.flush();check(owner,generation);
    final revision=await Hive.openBox<dynamic>('campus_academic_m02_v1');check(owner,generation);await revision.delete('$owner::m02::brain_links');await revision.flush();check(owner,generation);
    // If interrupted before this step the stranded marker continues to fail closed.
    await meta.delete(graphMarker(owner));await meta.flush();check(owner,generation);AcademicRevisionCacheR98.clear();
  });
  static bool _graphIdentity(Object? key){
    if(key is! String||key.length>3000)return false;
    try{final pair=jsonDecode(key);return pair is List&&pair.length==2&&pair.every((x)=>x is String&&x.trim().isNotEmpty&&x.length<=240)&&pair[0]!=pair[1]&&jsonEncode(pair)==key;}catch(_){return false;}
  }
  static bool _digestId(Object? x)=>x is String&&RegExp(r'^[0-9a-f]{64}$').hasMatch(x);
  static String deletionDigest(String owner,String slot,Map row){
    final identity=slot=='brain_links'?[row['from'],row['to']]:[row['id']];
    // Server digest uses Python ensure_ascii JSON; escape UTF-16 code units
    // identically, including surrogate pairs. Input is a string/list only.
    final raw=jsonEncode([owner,slot,identity]);final out=StringBuffer();
    for(final unit in raw.codeUnits){if(unit>=127){out.write('\\u${unit.toRadixString(16).padLeft(4,'0')}');}else{out.writeCharCode(unit);}}
    return sha256.convert(utf8.encode(out.toString())).toString();
  }
  static const recordKinds={'lesson_note','material','recall_session','recall'};
  static String recordDigest(String owner,String kind,String id){
    if(!recordKinds.contains(kind)||id.isEmpty)throw StateError('Invalid private record witness');
    return deletionDigest(owner,kind,{'id':id});
  }
  static bool recordDeleted(Box<dynamic> box,String owner,String kind,String id){
    if(box.containsKey(witnessKey(owner,kind,id)))return true;
    final raw=portablePrivacy(box.get(portableKey(owner))??{});
    return (raw['record_digests'] as List? ?? []).contains(recordDigest(owner,kind,id));
  }
  static Map<String,dynamic> opaqueGraph(String owner,Map value){
    final next=portablePrivacy(value),rows=next.remove('graph_ids');
    if(rows!=null){final digests=Set<String>.from(next['graph_digests']??[]);
      for(final id in rows as List){final pair=jsonDecode(id as String) as List;digests.add(deletionDigest(owner,'brain_links',{'from':pair[0],'to':pair[1]}));}
      if(digests.isNotEmpty)next['graph_digests']=digests.toList()..sort();
    }
    return portablePrivacy(next);
  }
  static List<String> syncWitnesses(String owner,String slot,Map privacy){
    if(slot!='brain_links'&&slot!='brain_interventions_r90')return [];
    final graph=slot=='brain_links',out=Set<String>.from(privacy[graph?'graph_digests':'trial_digests']??[]);
    for(final id in List<String>.from(privacy[graph?'graph_ids':'trial_ids']??[])){
      if(graph){final pair=jsonDecode(id) as List;out.add(deletionDigest(owner,slot,{'from':pair[0],'to':pair[1]}));}
      else{out.add(deletionDigest(owner,slot,{'id':id}));}
    }
    if(out.length>1024)throw StateError('Deletion witness capacity requires review');
    return out.toList()..sort();
  }
  static const privateSyncSlot='private_deletion_r273';
  static Map<String,dynamic> privateSyncValue(Map privacy){
    final clean=portablePrivacy(privacy),ids=List<String>.from(clean['record_digests']??[])..sort();
    if(ids.length>900)throw StateError('Deletion metadata exceeds the existing sync budget; use encrypted backup');
    return {'record_digests':ids,if(clean.containsKey('clear_id'))'clear_id':clean['clear_id']};
  }
  static Map<String,dynamic> mergePrivateSync(Map local,Map remote,{required bool emptyRevision}){
    if(remote.keys.any((k)=>!{'record_digests','clear_id'}.contains(k))||remote['record_digests'] is! List||(remote['record_digests'] as List).length>900)throw StateError('Invalid account deletion metadata');
    final a=portablePrivacy(local),b=portablePrivacy(remote),epoch=b['clear_id'];
    if(epoch!=null&&a['clear_id']!=epoch&&(a.containsKey('clear_id')||!emptyRevision))throw StateError('Account clear epoch requires assisted recovery; no local records were erased');
    final combined=<String>{...List<String>.from(a['record_digests']??[]),...List<String>.from(b['record_digests']??[])};
    return portablePrivacy({...a,'clear_id':?epoch,if(combined.isNotEmpty)'record_digests':combined.toList()..sort()});
  }
  static Future<bool> emptyRevisionStore(String owner,int generation)async{
    final revision=await Hive.openBox<dynamic>('campus_academic_m02_v1');check(owner,generation);
    for(final slot in ['bank','practice','brain_links','brain_interventions_r90']){if(revision.containsKey('$owner::m02::$slot'))return false;}
    for(final name in ['campus_recall_v1','campus_study_sessions_v1']){final box=await Hive.openBox<dynamic>(name);check(owner,generation);if(box.keys.any((k)=>k is String&&k.startsWith('$owner::')))return false;}
    final metadata=await witness(owner,generation);check(owner,generation);
    return !revisionSlots.keys.any((slot)=>metadata.containsKey(revisionKey(owner,slot))||metadata.containsKey('$owner::brain_witness_r119::$slot'));
  }
  static Map<String,dynamic> mergeSyncWitnesses(String slot,Map privacy,Object? incoming){
    final next=portablePrivacy(privacy);
    if(slot!='brain_links'&&slot!='brain_interventions_r90'){if(incoming!=null&&incoming is List&&incoming.isNotEmpty)throw StateError('Unexpected deletion witnesses');return next;}
    if(incoming is! List||incoming.length>1024||incoming.any((x)=>!_digestId(x))||incoming.toSet().length!=incoming.length)throw StateError('Invalid synchronized deletion witnesses');
    final field=slot=='brain_links'?'graph_digests':'trial_digests';
    final union=<String>{...List<String>.from(next[field]??[]),...List<String>.from(incoming)};
    if(union.isNotEmpty)next[field]=union.toList()..sort();return portablePrivacy(next);
  }
  static bool _portableId(Object? x)=>x is String&&x.isNotEmpty&&x.length<=200&&x.trim()==x&&!{'__proto__','constructor','prototype'}.contains(x);
  static String legacyRef(List chain)=>'l:${chain.map((x)=>x==true?'1':'0').join()}';
  static String resolutionId(){final random=Random.secure();return 'r:${List.generate(16,(_)=>random.nextInt(256).toRadixString(16).padLeft(2,'0')).join()}';}
  static bool _eventId(Object? v)=>v is String&&RegExp(r'^r:[0-9a-f]{32}$').hasMatch(v);
  static bool _ref(Object? v)=>_eventId(v)||v is String&&RegExp(r'^l:[01]{1,64}$').hasMatch(v)&&!RegExp(r'00|11').hasMatch(v);
  static List<String> _frontier(List<List> chains,List events){
    final roots=<String>{for(final chain in chains)if(chain.isNotEmpty)legacyRef(chain)},nodes=<String,Map>{},used=<String>{};
    for(final e in events){if(e is! Map||e.length!=3||!_eventId(e['id'])||e['exclude'] is! bool||e['parents'] is! List)throw StateError('Invalid personalization resolution');final parents=e['parents'] as List,id=e['id'] as String;
      if(parents.isEmpty||parents.length>64||parents.toSet().length!=parents.length||parents.any((p)=>!_ref(p))||nodes.containsKey(id))throw StateError('Invalid personalization resolution');nodes[id]=e;
      for(final p in parents.cast<String>()){if(p.startsWith('l:'))roots.add(p);used.add(p);}}
    final visiting=<String>{},done=<String>{};void visit(String id){if(visiting.contains(id)||!nodes.containsKey(id))throw StateError('Invalid personalization ancestry');if(done.contains(id))return;visiting.add(id);for(final p in (nodes[id]!['parents'] as List).cast<String>()){if(p.startsWith('r:'))visit(p);}visiting.remove(id);done.add(id);}
    for(final id in nodes.keys){visit(id);}return [...roots,...nodes.keys].where((r)=>!used.contains(r)&&(!r.startsWith('l:')||!roots.any((x)=>x!=r&&x.startsWith(r)))).toList()..sort();
  }
  static bool _preference(String ref,List events)=>ref.startsWith('l:')?ref.endsWith('1'):(events.firstWhere((e)=>e['id']==ref) as Map)['exclude']==true;
  static Map<String,dynamic> mergeAdaptive(Map a,Map b,{Map choices=const {},bool review=false}){
    final ad=a['adaptive_decisions'] as Map? ?? {},bd=b['adaptive_decisions'] as Map? ?? {},ae=a['adaptive_events'] as Map? ?? {},be=b['adaptive_events'] as Map? ?? {};
    final decisions=<String,dynamic>{},events=<String,dynamic>{},conflicts=<Map<String,dynamic>>[],used=<String>{};
    for(final id in <String>{...ad.keys.cast<String>(),...bd.keys.cast<String>(),...ae.keys.cast<String>(),...be.keys.cast<String>()}){
      final chains=<List>[ad[id] as List? ?? [],bd[id] as List? ?? []],byId=<String,Map>{};
      for(final e in [...(ae[id] as List? ?? []),...(be[id] as List? ?? [])]){final key=e['id'] as String;if(byId.containsKey(key)&&!same(byId[key],e))throw StateError('Conflicting personalization event identity');byId[key]=Map.from(e);}
      final rows=byId.values.toList(),heads=_frontier(chains,rows);
      if(heads.length!=1){if(heads.isEmpty)throw StateError('Missing personalization history');conflicts.add({'id':id,'parents':heads,'states':[for(final ref in heads)_preference(ref,rows)]});if(review)continue;final c=choices[id];if(c is! Map||!same(c['parents'],heads)||c['exclude'] is! bool||!_eventId(c['id'])||byId.containsKey(c['id']))throw StateError('Conflicting personalization decisions require review');rows.add({'id':c['id'],'parents':heads,'exclude':c['exclude']});used.add(id);}
      final bases=chains.where((c)=>c.isNotEmpty).toList()..sort((x,y){final n=y.length.compareTo(x.length);return n!=0?n:legacyRef(x).compareTo(legacyRef(y));});if(bases.isNotEmpty)decisions[id]=bases.first;
      if(rows.isNotEmpty){if(rows.length>64)throw StateError('Personalization history capacity requires review');rows.sort((x,y)=>(x['id'] as String).compareTo(y['id'] as String));events[id]=rows;}
    }
    if(!review&&choices.keys.any((id)=>!used.contains(id)))throw StateError('Personalization review changed');
    return {'decisions':decisions,'events':events,'conflicts':conflicts};
  }
  static bool effectivePreference(Map privacy,String id){final chain=(privacy['adaptive_decisions'] as Map? ?? {})[id] as List? ?? [],events=(privacy['adaptive_events'] as Map? ?? {})[id] as List? ?? [];final heads=_frontier([chain],events);if(heads.length!=1)throw StateError('Unresolved personalization history');return _preference(heads.first,events);}
  static Map<String,dynamic> portablePrivacy(Object? value){
    if(value is! Map||value.keys.any((k)=>!portableFields.contains(k)))throw const FormatException('Invalid portable revision witness');
    final out=<String,dynamic>{};
    if(value.containsKey('clear_id')){final id=value['clear_id'];if(id is! String||!RegExp(r'^[a-fA-F0-9-]{36}$').hasMatch(id))throw const FormatException('Invalid clear witness');out['clear_id']=id;}
    for(final k in ['trial_ids','practice_ids','graph_ids','graph_digests','trial_digests','record_digests']){final rows=value[k]??[];if(rows is! List||rows.length>4096||rows.any((x)=>k=='graph_ids'?!_graphIdentity(x):k.endsWith('_digests')?!_digestId(x):!_portableId(x))||rows.toSet().length!=rows.length)throw const FormatException('Invalid deletion witness');if(rows.isNotEmpty)out[k]=List<String>.from(rows);}
    final decisions=value['adaptive_decisions']??{};
    if(decisions is! Map||decisions.length>2200)throw const FormatException('Invalid personalization decisions');
    final checked=<String,List<bool>>{};
    for(final e in decisions.entries){final chain=e.value;if(!_portableId(e.key)||chain is! List||chain.isEmpty||chain.length>64||chain.any((x)=>x is! bool))throw const FormatException('Invalid personalization decision');for(var i=1;i<chain.length;i++){if(chain[i]==chain[i-1])throw const FormatException('Invalid personalization decision history');}checked[e.key as String]=List<bool>.from(chain);}
    if(checked.isNotEmpty)out['adaptive_decisions']=checked;
    final events=value['adaptive_events']??{};if(events is! Map||events.length>2200)throw StateError('Invalid personalization resolutions');final resolved=<String,dynamic>{};for(final e in events.entries){final rows=e.value;if(!_portableId(e.key)||!checked.containsKey(e.key)||rows is! List||rows.isEmpty||rows.length>64||_frontier([checked[e.key]!],rows).length!=1)throw StateError('Invalid personalization resolution history');final ordered=(jsonDecode(jsonEncode(rows)) as List)..sort((a,b)=>(a['id'] as String).compareTo(b['id'] as String));resolved[e.key as String]=ordered;}if(resolved.isNotEmpty)out['adaptive_events']=resolved;
    return out;
  }
  static Map<String,dynamic> mergePortable(Map left,Map right,{required bool emptyLocal,Map choices=const {}}){
    final a=portablePrivacy(left),b=portablePrivacy(right);
    if(a['clear_id']!=b['clear_id']&&!(a.isEmpty&&emptyLocal&&b.containsKey('clear_id')))throw StateError('Backup clear witness differs; review required');
    final out=<String,dynamic>{...a,if(b.containsKey('clear_id'))'clear_id':b['clear_id']};
    for(final k in ['trial_ids','practice_ids','graph_ids','graph_digests','trial_digests','record_digests']){final ids=<String>{...List<String>.from(a[k]??[]),...List<String>.from(b[k]??[])};if(ids.isNotEmpty)out[k]=ids.toList();}
    final adaptive=mergeAdaptive(a,b,choices:choices);if((adaptive['decisions'] as Map).isNotEmpty)out['adaptive_decisions']=adaptive['decisions'];if((adaptive['events'] as Map).isNotEmpty)out['adaptive_events']=adaptive['events'];
    return portablePrivacy(out);
  }
  static Map<String,dynamic> projectPortable(String slot,Map raw,Map privacy,{String? owner}){
    final next=Map<String,dynamic>.from(jsonDecode(jsonEncode(raw)) as Map);
    if(slot=='bank'){
      final digests=Set<String>.from(privacy['record_digests']??[]);if(digests.isNotEmpty&&owner==null)throw StateError('Account required to check recall deletion');
      if(digests.isNotEmpty)next.removeWhere((id,_)=>digests.contains(recordDigest(owner!,'recall',id)));
    }
    if(slot=='brain_links'){
      final rows=next['links']??[];
      if(rows is! List||rows.any((r)=>r is! Map||!_graphIdentity(jsonEncode([r['from'],r['to']]))))throw const FormatException('Invalid prerequisite identity');
      final deleted=Set<String>.from(privacy['graph_ids']??[]),digests=Set<String>.from(privacy['graph_digests']??[]);
      if(digests.isNotEmpty&&owner==null)throw StateError('Account required to check graph deletion');
      if(next.containsKey('links'))next['links']=rows.where((r)=>!deleted.contains(jsonEncode([r['from'],r['to']]))&&(digests.isEmpty||!digests.contains(deletionDigest(owner!,slot,r)))).toList();
    }
    if(slot=='brain_interventions_r90'||slot=='practice'){
      final fields=slot=='practice'?['attempts','shared_attempts']:['entries'];
      final deleted=Set<String>.from(privacy[slot=='practice'?'practice_ids':'trial_ids']??[]);
      final digests=Set<String>.from(slot=='brain_interventions_r90'?privacy['trial_digests']??[]:[]);if(digests.isNotEmpty&&owner==null)throw StateError('Account required to check trial deletion');
      for(final field in fields){if(next[field]!=null){final rows=next[field];if(rows is! List||rows.any((r)=>r is! Map||!_portableId(r['id'])))throw const FormatException('Invalid revision identity');next[field]=rows.where((r)=>!deleted.contains(r['id'])&&(digests.isEmpty||!digests.contains(deletionDigest(owner!,slot,r)))).toList();}}
      if(slot=='practice'){
        final ids=<String>{for(final field in fields)for(final r in (next[field] as List? ?? []))r['id'] as String};
        final exclusions=Set<String>.from(next['adaptive_exclusions']??[])..retainAll(ids);
        for(final e in (privacy['adaptive_decisions'] as Map? ?? {}).entries){if(ids.contains(e.key)){if(effectivePreference(privacy,e.key as String)) {
          exclusions.add(e.key as String);
        } else {
          exclusions.remove(e.key);
        }}}
        if(exclusions.isEmpty) {
          next.remove('adaptive_exclusions');
        } else {
          next['adaptive_exclusions']=exclusions.toList();
        }
      }
    }
    return next;
  }
  static Map<String,dynamic> changedPortable(String slot,Map before,Map after,Map privacy,{String? owner}){
    final next=portablePrivacy(privacy);
    if(slot=='brain_links'){
      Set<String> graph(Map value){final rows=value['links']??[];if(rows is! List||rows.any((r)=>r is! Map||!_graphIdentity(jsonEncode([r['from'],r['to']]))))throw const FormatException('Invalid prerequisite identity');final ids=rows.map((r)=>jsonEncode([r['from'],r['to']])).toSet();if(ids.length!=rows.length)throw const FormatException('Duplicate prerequisite identity');return ids;}
      final live=graph(after),removed=Set<String>.from(next['graph_ids']??[])..addAll(graph(before).difference(live));
      if(removed.intersection(live).isNotEmpty||!same(after,projectPortable(slot,after,next,owner:owner)))throw StateError('Deleted prerequisite cannot be restored without review');
      if(removed.isNotEmpty)next['graph_ids']=removed.toList();return portablePrivacy(next);
    }
    if(slot!='practice'&&slot!='brain_interventions_r90')return next;
    final fields=slot=='practice'?['attempts','shared_attempts']:['entries'];
    Set<String> ids(Map raw){final out=<String>{};for(final field in fields){final rows=raw[field]??[];if(rows is! List||rows.any((r)=>r is! Map||!_portableId(r['id'])))throw const FormatException('Legacy revision identity requires review');for(final row in rows){if(!out.add(row['id'] as String))throw const FormatException('Duplicate revision identity');}}return out;}
    final old=ids(before),live=ids(after),key=slot=='practice'?'practice_ids':'trial_ids';
    final removed=Set<String>.from(next[key]??[])..addAll(old.difference(live));
    if(removed.intersection(live).isNotEmpty||slot=='brain_interventions_r90'&&!same(after,projectPortable(slot,after,next,owner:owner)))throw StateError('Deleted revision identity cannot be restored without review');
    if(removed.isNotEmpty)next[key]=removed.toList();
    if(slot=='practice'){
      final oldEx=Set<String>.from(before['adaptive_exclusions']??[]),newEx=Set<String>.from(after['adaptive_exclusions']??[]);
      if(!live.containsAll(newEx))throw StateError('Invalid personalization target');
      final decisions=Map<String,dynamic>.from(next['adaptive_decisions']??{});
      for(final id in live){final desired=newEx.contains(id),prior=oldEx.contains(id),chain=List<bool>.from(decisions[id]??[]);
        if(chain.isNotEmpty&&effectivePreference(next,id)!=prior&&old.contains(id))throw StateError('Personalization witness differs; review required');
        if(old.contains(id)&&desired!=prior){final events=(next['adaptive_events'] as Map? ?? {})[id] as List?;if(events!=null){final heads=_frontier([chain],events);if(heads.length!=1)throw StateError('Unresolved personalization history');events.add({'id':resolutionId(),'parents':heads,'exclude':desired});}else{if(chain.isEmpty&&prior)chain.add(true);if(chain.isEmpty||chain.last!=desired)chain.add(desired);decisions[id]=chain;}}
        if(!old.contains(id)&&chain.isNotEmpty&&effectivePreference(next,id)!=desired)throw StateError('Restored personalization differs; review required');
      }
      if(decisions.isNotEmpty)next['adaptive_decisions']=decisions;
    }
    return portablePrivacy(next);
  }
  static Future<void> recordPortableChange(String owner,int generation,String slot,Map before,Map after)async{
    if(!revisionSlots.containsKey(slot))return;
    final old=await readPortable(owner,generation),next=changedPortable(slot,before,after,old,owner:owner);
    if(!same(old,next))await writePortable(owner,generation,next);
  }
  static bool deleted(Map row)=>row['deleted']==true||row['is_deleted']==true;
  static Object? canonical(Object? value){
    if(value is Map){final keys=value.keys.cast<String>().toList()..sort();return {for(final k in keys)k:canonical(value[k])};}
    if(value is List)return value.map(canonical).toList();return value;
  }
  static bool same(Object? a,Object? b)=>jsonEncode(canonical(a))==jsonEncode(canonical(b));
  static Map<String,dynamic>? additive(Object? existing,Map<String,dynamic> remote,String idField){
    final id=remote[idField],at=remote['updated_at'];
    if(id is! String||id.isEmpty||id.length>100||id!=id.trim()||at is! String||DateTime.tryParse(at)==null)throw const FormatException('Invalid legacy identity or date');
    if(existing!=null&&existing is! Map)throw StateError('Unreadable local record');
    if(existing is Map){
      if(deleted(existing)&&deleted(remote))return null;
      if(same(existing,remote))return null;
      throw StateError('Divergent legacy record requires assisted review');
    }
    if(deleted(remote))return {idField:id,'updated_at':at,'is_deleted':true,'deleted':true};
    if(idField=='id'){
      if(remote['text'] is! String||remote['title'] is! String)throw const FormatException('Invalid note');
    }else{
      if(remote['notes'] is! String||remote['questions'] is! List||remote['answers'] is! Map||remote['current_index'] is! int||remote['completed_indices'] is! List||remote['skipped_indices'] is! List)throw const FormatException('Invalid recall session');
    }
    return Map<String,dynamic>.from(remote);
  }
  static void requireWritable(Object? existing){
    if(existing!=null&&(existing is! Map||deleted(existing)))throw StateError('Deleted or unreadable record requires assisted review');
  }
}
