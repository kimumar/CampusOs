// Single public cache slot, signed content digest and existing native trust.
// A disconnected device cannot know revocation until its short lease expires.
import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'account_scope.dart';
import 'auth_api.dart';
import 'trust052.dart';
class ReviewedKnowledgeR301 {
  static const _storage=FlutterSecureStorage(), _key='cw.reviewed.public.r301';
  static const maxBytes=128000, maxSetBytes=768000, maxCacheEnvelopeBytes=1600000;
  static List<String>? topic(String q){if(q.length>300||RegExp(r'\b(?:my|mine|private|notes|documents|lecture notes)\b',caseSensitive:false).hasMatch(q))return null;final m=RegExp(r'^(?:what is|what are|define|explain) ([\p{L}][\p{L}\p{M}\p{N} -]{0,119})\??$',caseSensitive:false,unicode:true).firstMatch(q.trim());if(m==null)return null;final p=norm(m.group(1)!).split(' in ');return p.length<=2&&p.every((v)=>v.isNotEmpty)?p:null;}
  static ({String topic,List<String> disciplines,bool comparison})? query(String q,Map<String,dynamic>? previous){
    final direct=topic(q);if(direct!=null)return (topic:direct[0],disciplines:direct.skip(1).toList(),comparison:false);
    if(q.length>300||RegExp(r'\b(?:my|mine|private|notes|documents)\b',caseSensitive:false).hasMatch(q))return null;
    const term=r'[\p{L}][\p{L}\p{M}\p{N} -]{0,79}';
    final cmp=RegExp('^compare ($term) in ($term) (?:vs\\.?|versus) ($term)\\??\$',caseSensitive:false,unicode:true).firstMatch(q.trim());
    if(cmp!=null){final t=norm(cmp[1]!),a=norm(cmp[2]!),b=norm(cmp[3]!);if(a!=b&&![t,a,b].any((v)=>v.contains(' in ')))return (topic:t,disciplines:[a,b],comparison:true);return null;}
    final follow=RegExp('^(?:what about|and) in ($term)\\??\$',caseSensitive:false,unicode:true).firstMatch(q.trim());
    if(follow==null||previous==null||previous['generated']!=false||previous['premium']!=false||previous['answer'] is! String||!RegExp(r'^(?:1\. )?Reviewed public study material \(not independent proof\):').hasMatch(previous['answer'] as String)||previous['question'] is! String)return null;
    final prior=topic(previous['question'] as String);if(prior==null)return null;
    return (topic:prior[0],disciplines:[norm(follow[1]!)],comparison:false);
  }
  // Explicit public evidence queries are resolved entirely on device.
  static List<List<String>>? evidenceQuery(String q){
    if(q.length>300||RegExp(r'\b(?:my|mine|private|notes|documents)\b',caseSensitive:false).hasMatch(q))return null;
    final m=RegExp(r'^(?:reviewed evidence for|compare reviewed evidence for) (.+?)\??$',caseSensitive:false,unicode:true).firstMatch(q.trim());if(m==null)return null;
    final raw=m.group(1)!.split(RegExp(r' (?:vs\.?|versus) ',caseSensitive:false));if(raw.length>3||(q.trim().toLowerCase().startsWith('compare ')&&raw.length<2))return null;
    final targets=raw.map((t)=>topic('Define $t')).toList();if(targets.any((t)=>t==null)||targets.map((t)=>jsonEncode(t)).toSet().length!=targets.length)return null;
    return targets.cast<List<String>>();
  }
  static String norm(String s)=>s.trim().toLowerCase().replaceAll(RegExp(r'\s+'),' ');
  static int now()=>AuthApi.academicTrustedNow.millisecondsSinceEpoch~/1000;
  static Future<List<Map<String,dynamic>>> validate(Map b,String account,bool paid,{required bool offline})async{
    final payload=b['payload'],hash=b['digest'],expires=b['expires_at'];final at=now();
    if(b['account']!=account||b['paid']!=paid||payload is! String||utf8.encode(payload).length>maxSetBytes||hash is! String||!RegExp(r'^[a-f0-9]{64}$').hasMatch(hash)||expires is! int||expires<=at||expires>at+900||await CampusTrust.digest(utf8.encode(payload))!=hash)throw const FormatException('Invalid reviewed knowledge.');
    if(offline){final cert=b['certificate'];if(cert is! String||!CampusTrust.enabled)throw const FormatException('No signed knowledge lease.');final expiry=await CampusTrust.verify(cert,account,requiredScope:'knowledge:r301',expectedVersion:AuthApi.academicEntitlementVersion);if(expiry==null||!expiry.isAfter(AuthApi.academicTrustedNow))throw const FormatException('Expired knowledge lease.');final signed=jsonDecode(utf8.decode(CampusTrust.unb64(cert.split('.').first)));if(signed is! Map||signed['scope'] is! List||!(signed['scope'] as List).contains('ksha:$hash')||!(signed['scope'] as List).contains('ktier:${paid?'plus':'free'}')||expires>expiry.millisecondsSinceEpoch~/1000)throw const FormatException('Wrong knowledge lease.');}
    final p=jsonDecode(payload);if(p is! Map||p.length!=2)throw const FormatException('Invalid knowledge schema.');
    final rows=<dynamic>[];
    if(p['schema']==1){if(p['records'] is! List||(p['records'] as List).length>512||utf8.encode(payload).length>maxBytes)throw const FormatException('Invalid legacy knowledge.');rows.addAll(p['records'] as List);}
    else if(p['schema']==2){final partitions=p['partitions'];if(partitions is! List||partitions.isEmpty||partitions.length>16)throw const FormatException('Invalid knowledge partitions.');for(final part in partitions){if(part is! Map||part.length!=1||part['records'] is! List||(part['records'] as List).isEmpty||(part['records'] as List).length>512||utf8.encode(jsonEncode(part)).length>maxBytes)throw const FormatException('Invalid knowledge partition.');rows.addAll(part['records'] as List);if(rows.length>2048)throw const FormatException('Knowledge row limit.');}}
    else{throw const FormatException('Invalid knowledge schema.');}
    const fields={'id','topic','discipline','summary','revision','published_at','attribution','source_url','provider','license','license_evidence_url','reviewed_at','expires_at','pack_sha256'};
    return rows.map((r){if(r is! Map||r.length!=fields.length||fields.any((k)=>r[k] is! String||(r[k] as String).isEmpty||(r[k] as String).length>2000))throw const FormatException('Invalid knowledge record.');final reviewed=DateTime.tryParse(r['reviewed_at']),expiry=DateTime.tryParse(r['expires_at']);if(reviewed==null||expiry==null||reviewed.millisecondsSinceEpoch~/1000>at||expiry.millisecondsSinceEpoch~/1000<expires)throw const FormatException('Invalid source time.');return Map<String,dynamic>.from(r);}).toList();
  }
  static String? select(String q,List<Map<String,dynamic>> rows,{Map<String,dynamic>? previous}){
    final evidence=evidenceQuery(q),t=query(q,previous);if(t==null&&evidence==null)return null;
    String source(Map r)=>"${r['attribution']} — ${r['source_url']} | revision ${r['revision']} | ${r['license']} | reviewed ${r['reviewed_at']}";
    String exact(String s)=>s;
    List<Map<String,dynamic>> matching(String topic,String? discipline)=>rows.where((r)=>norm(r['topic'])==topic&&(discipline==null||norm(r['discipline'])==discipline)).toList();
    String? describe(List<Map<String,dynamic>> group,{bool evidence=false}){
      if(group.isEmpty)return null;if(group.map((r)=>norm(r['discipline'])).toSet().length>1)return 'Reviewed sources are ambiguous. Specify the discipline; no meaning was assumed.';
      final refs=group.map((r)=>source(r)+(evidence?" | provider ${r['provider']} | record version date ${r['published_at']} | license evidence ${r['license_evidence_url']}":'')).toSet().toList()..sort();final shown=refs.take(3).toList();final more=refs.length>shown.length?'\nAdditional source references omitted: ${refs.length-shown.length}.':'';
      final citations='\n\n${shown.length==1?'Source: ':'Sources:\n'}${shown.join('\n')}$more';
      if(group.map((r)=>exact(r['summary'])).toSet().length>1)return 'Reviewed sources disagree or differ in wording. Further academic review is required; no conclusion was selected.$citations';
      return "Reviewed public study material (not independent proof):\n${group.first['summary']}$citations${evidence?'\nEvidence status: reviewed for admission, not independently verified for correctness. Matching wording does not establish independent corroboration. Review date is not proof of current factual accuracy.':''}";
    }
    String? bounded(String? text)=>text!=null&&text.length>3900?'Reviewed material exceeds this answer’s safe display limit. Request one narrower topic; no partial source was shown.':text;
    if(evidence!=null){final sections=evidence.map((x)=>"${x[0]}${x.length>1?' in ${x[1]}':''}:\n${describe(matching(x[0],x.length>1?x[1]:null),evidence:true)??'No currently reviewed material for this topic and discipline.'}");return bounded('Reviewed evidence comparison (local selection):\n\n${sections.join('\n\n')}\n\nSeparate source statements; no verified synthesis or conclusion of equivalence.');}
    final target=t!;if(!target.comparison)return bounded(describe(matching(target.topic,target.disciplines.isEmpty?null:target.disciplines.first)));
    final sections=target.disciplines.map((d)=>'$d:\n${describe(matching(target.topic,d))??'No currently reviewed material for this discipline.'}');
    return bounded('Cross-disciplinary reviewed material for ${target.topic}:\n\n${sections.join('\n\n')}\n\nThese are separate source perspectives, not a verified synthesis or proof of equivalence.');
  }
  // Exact canonical fragments; never publish a partially fetched set.
  static Future<Map> assemble(Map b,Map? prior,String account,bool paid,void Function() guard,Future<Map> Function(int,String) fetchPart,Future<Map> Function() fetchFull,{Future<String> Function(List<int>)? hash,int Function()? clock})async{
    final at=clock??now;final digest=hash??((bytes)=>CampusTrust.digest(bytes));
    bool lease(Map r)=>r['account']==account&&r['paid']==paid&&r['expires_at'] is int&&r['expires_at']>at()&&r['expires_at']<=at()+900;
    bool hex(dynamic s)=>s is String&&RegExp(r'^[a-f0-9]{64}$').hasMatch(s);
    final manifest=b['partition_manifest'];if(!lease(b)||!hex(b['digest'])||manifest is! List||manifest.isEmpty||manifest.length>16)throw const FormatException('Invalid knowledge manifest.');
    final descriptors=<Map>[];var size=utf8.encode('{"partitions":[],"schema":2}').length+manifest.length-1;
    for(var i=0;i<manifest.length;i++){final m=manifest[i];if(m is! Map||m['index']!=i||!hex(m['digest'])||m['bytes'] is! int||m['bytes']<1||m['bytes']>maxBytes)throw const FormatException('Invalid partition descriptor.');size+=m['bytes'] as int;descriptors.add(m);}
    if(size>maxSetBytes)throw const FormatException('Oversized knowledge manifest.');
    final cache=<String,String>{};if(prior!=null){try{final p=jsonDecode(prior['payload']);if(p is Map&&p['schema']==2&&p['partitions'] is List){for(final part in p['partitions']){guard();final raw=jsonEncode(part);cache[await digest(utf8.encode(raw))]=raw;}}}catch(_){guard();}}
    if(descriptors.where((m)=>!cache.containsKey(m['digest'])).length>4){guard();final full=await fetchFull();guard();if(!lease(full)||full['epoch']!=b['epoch']||full['digest']!=b['digest']||full.containsKey('partition_manifest'))throw const FormatException('Knowledge set changed.');return full;}
    var expiry=b['expires_at'] as int;final parts=<String>[];
    for(final m in descriptors){guard();dynamic raw=cache[m['digest']];if(raw==null){final r=await fetchPart(m['index'] as int,b['digest'] as String);guard();if(!lease(r)||r['epoch']!=b['epoch']||r['digest']!=b['digest']||r['index']!=m['index']||r['part_digest']!=m['digest'])throw const FormatException('Partition access changed.');if((r['expires_at'] as int)<expiry)expiry=r['expires_at'] as int;raw=r['fragment'];}
      if(raw is! String||utf8.encode(raw).length!=m['bytes']||await digest(utf8.encode(raw))!=m['digest'])throw const FormatException('Invalid partition bytes.');guard();parts.add(raw);}
    final payload='{"partitions":[${parts.join(',')}],"schema":2}';if(await digest(utf8.encode(payload))!=b['digest']||!lease(b)||expiry<=at())throw const FormatException('Incomplete knowledge set.');guard();return {...b,'payload':payload,'expires_at':expiry}..remove('partition_manifest');
  }
  static Future<({String answer,String digest,int expires})?> lookup(String q,void Function() guard,{Map<String,dynamic>? previous})async{
    if(query(q,previous)==null&&evidenceQuery(q)==null)return null;final account=AccountScope.id,generation=AccountScope.generation,paid=AuthApi.currentPremiumAccess,online=AuthApi.onlineSessionVerified;
    void current(){guard();if(!AccountScope.active||AccountScope.id!=account||AccountScope.generation!=generation||paid!=AuthApi.currentPremiumAccess||online!=AuthApi.onlineSessionVerified)throw StateError('Knowledge access changed.');}
    try{current();Map? prior;final raw=await _storage.read(key:_key);current();
      if(raw!=null&&utf8.encode(raw).length<=maxCacheEnvelopeBytes){try{final p=jsonDecode(raw);if(p is Map&&p['account']==account&&p['paid']==paid&&p['payload'] is String&&utf8.encode(p['payload']).length<=maxSetBytes&&p['digest'] is String&&await CampusTrust.digest(utf8.encode(p['payload']))==p['digest'])prior=p;}catch(_){}current();}
      Map b;if(online){b=await AuthApi.reviewedKnowledgeR301(beforeSend:current,known:prior?['digest'] as String?,manifest:prior!=null);current();if(b.containsKey('partition_manifest')){b=await assemble(b,prior,account,paid,current,(index,digest)=>AuthApi.reviewedKnowledgeR301(beforeSend:current,part:index,setDigest:digest),()=>AuthApi.reviewedKnowledgeR301(beforeSend:current));current();}else if(b['payload']==null){if(prior==null||b['digest']!=prior['digest'])throw const FormatException('Invalid cache revalidation.');b={...b,'payload':prior['payload']};}}else{if(prior==null)return null;b=prior;}
      final rows=await validate(b,account,paid,offline:!online);current();
      if(online){await _storage.delete(key:_key);current();if(rows.isNotEmpty&&b['certificate'] is String){try{await validate(b,account,paid,offline:true);current();final raw=jsonEncode(b);if(utf8.encode(raw).length<=maxCacheEnvelopeBytes)await _storage.write(key:_key,value:raw);}catch(_){current();}}}
      current();if(b['expires_at']<=now())throw const FormatException('Expired knowledge lease.');final answer=select(q,rows,previous:previous);return answer==null?null:(answer:answer,digest:b['digest'] as String,expires:b['expires_at'] as int);
    }catch(_){current();await _storage.delete(key:_key);current();return null;}
  }
}
