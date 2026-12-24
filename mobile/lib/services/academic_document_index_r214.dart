import 'dart:convert';
import 'logical_route_m50a.dart';
import 'package:crypto/crypto.dart';

/// A derived, bounded index stored in the existing encrypted material row.
/// Only offsets and token fingerprints are indexed; no second text or original.
class AcademicDocumentIndexR214 {
  AcademicDocumentIndexR214._();
  static const version = 1, maxText = 30000, maxPages = 30;
  static const window = 600, overlap = 120, maxChunks = 100;
  static final _word = RegExp(r'[\p{L}\p{N}]+', unicode: true);
  static String digest(String text) => sha256.convert(utf8.encode(text)).toString();
  static Set<String> _terms(String text) => _word.allMatches(text.toLowerCase())
      .map((m) => m.group(0)!).where((v) => v.length >= 2).toSet();
  static int _termId(String word) {
    // Stable, bounded non-security hash; candidates are verified against text.
    var value = 2166136261;
    for (final c in word.codeUnits) { value = ((value ^ c) * 16777619) & 0xffffffff; }
    return value;
  }
  static int _safeBoundary(String text, int offset) {
    if (offset > 0 && offset < text.length) {
      final unit = text.codeUnitAt(offset);
      if (unit >= 0xdc00 && unit <= 0xdfff) return offset - 1;
    }
    return offset;
  }
  static List<Map<String,int>> _ranges(String text, List<dynamic>? pages) {
    if (text.trim().isEmpty || text.length > maxText) throw const FormatException('Invalid prepared text.');
    if (pages == null) return [{'page':0,'start':0,'end':text.length}];
    if (pages.isEmpty || pages.length > maxPages) throw const FormatException('Invalid page map.');
    final result = <Map<String,int>>[];
    var prior = 0;
    for (var i = 0; i < pages.length; i++) {
      final p = pages[i];
      if (p is! Map || p['page'] != i+1 || p['start'] is! int || p['end'] is! int) throw const FormatException('Invalid page map.');
      final start = p['start'] as int, end = p['end'] as int;
      if (start != prior || end <= start || end > text.length || (i < pages.length-1 && (end >= text.length || text[end] != '\n'))) throw const FormatException('Invalid page range.');
      result.add({'page':i+1,'start':start,'end':end});
      prior = end + 1;
    }
    if (prior != text.length+1) throw const FormatException('Invalid page map.');
    return result;
  }
  static Map<String,dynamic> build(String text, {List<dynamic>? pages}) {
    final ranges = _ranges(text,pages), chunks = <Map<String,dynamic>>[];
    for (final p in ranges) {
      final stop = p['end']!;
      for (var start = p['start']!; start < stop;) {
        final end = _safeBoundary(text,(start+window).clamp(start,stop).toInt());
        final ids = _terms(text.substring(start,end)).map(_termId).toSet().toList()..sort();
        chunks.add({'page':p['page']!,'start':start,'end':end,'terms':ids});
        if (chunks.length > maxChunks) throw const FormatException('Document has too many index sections.');
        if (end == stop) break;
        start = _safeBoundary(text,end-overlap);
      }
    }
    final content = {'version':version,'text_hash':digest(text),'chunks':chunks};
    return {...content,'checksum':digest(jsonEncode(content))};
  }
  static bool valid(String text, Object? index) {
    if (text.isEmpty || text.length > maxText || index is! Map || index['version']!=version || index['text_hash']!=digest(text)) return false;
    final chunks = index['chunks'];
    if (chunks is! List || chunks.isEmpty || chunks.length>maxChunks) return false;
    var previous = -1;
    for (final c in chunks) {
      if (c is! Map || c['page'] is! int || c['start'] is! int || c['end'] is! int || c['terms'] is! List) return false;
      final page=c['page'] as int,start=c['start'] as int,end=c['end'] as int,terms=c['terms'] as List;
      if (page<0||page>maxPages||start<=previous||start<0||end<=start||end>text.length||end-start>window||terms.length>window||terms.any((t)=>t is! int||t<0||t>0xffffffff)) return false;
      previous=start;
    }
    try { return index['checksum']==digest(jsonEncode({'version':version,'text_hash':index['text_hash'],'chunks':chunks})); } catch (_) { return false; }
  }
  /// Return matched source ranges, never generated answers. Corrupt indexes
  /// fail closed and can be rebuilt explicitly from the existing source row.
  static List<Map<String,dynamic>> search(String text, Object? index, String query, {bool allHits=false}) {
    final q=query.trim().toLowerCase();
    if(q.length<2||q.length>100||!LogicalRouteM50A.instructionSafe(query)||!valid(text,index)) return [];
    final terms=_terms(q), ids=terms.map(_termId).toSet();
    if(terms.isEmpty||terms.length>16)return [];
    final out=<Map<String,dynamic>>[];
    for(final c in (index as Map)['chunks'] as List){
      final start=c['start'] as int,end=c['end'] as int, tokens=(c['terms'] as List).toSet();
      if(!tokens.any(ids.contains))continue;
      final body=text.substring(start,end), at=RegExp(RegExp.escape(q),caseSensitive:false,unicode:true).firstMatch(body)?.start??-1;
      final count=_terms(body).intersection(terms).length;
      if(at<0&&count!=terms.length)continue;
      final anchor=at>=0?at:_word.allMatches(body).firstWhere((m)=>terms.contains(m.group(0)!.toLowerCase())).start;
      final clipStart=_safeBoundary(text,(start+anchor-60).clamp(start,end).toInt());
      final clipEnd=_safeBoundary(text,(clipStart+240).clamp(clipStart,end).toInt());
      if(clipEnd<=clipStart||!LogicalRouteM50A.instructionSafe(text.substring(clipStart,clipEnd)))continue;
      out.add({'page':c['page'],'start':clipStart,'end':clipEnd,'text':text.substring(clipStart,clipEnd),'score':at>=0?100+count:count});
    }
    out.sort((a,b){final n=(b['score'] as int).compareTo(a['score'] as int);return n==0?(a['start'] as int).compareTo(b['start'] as int):n;});
    return allHits?out:out.take(3).toList();
  }
  /// Extract explicit statements only. This is a bounded view, not a claim
  /// that the material is true or that no other source disagrees.
  static List<Map<String,dynamic>> answerStatements(String text,Object? index,Map<String,dynamic> hit,String topic,String mode,{List<dynamic>? pages}){
    if(!{'summary','define','formula','explain','list','variables','prerequisites','causes','effects','examples','arguments','counterarguments','limitations','evidence','applications','facts','opinions','theories'}.contains(mode)||topic.trim().length<2||topic.length>100||!LogicalRouteM50A.instructionSafe(topic)||!currentHit(text,index,hit,pages:pages))return [];
    final needle=RegExp(r'(^|[^\p{L}\p{N}])'+RegExp.escape(topic.trim())+r'(?=$|[^\p{L}\p{N}])',caseSensitive:false,unicode:true);
    final prefix=RegExp(r'^'+RegExp.escape(topic.trim())+r'\s*(?:is\b|are\b|means\b|refers to\b|:|=)',caseSensitive:false,unicode:true);
    final formula=RegExp(r'^'+RegExp.escape(topic.trim())+r'\s*(?:formula\s*[:=]|[:=])',caseSensitive:false,unicode:true);
    final result=<Map<String,dynamic>>[];
    final range=_ranges(text,pages).firstWhere((p)=>p['page']==hit['page']);
    final left=range['start']!,right=range['end']!,body=text.substring(left,right);
    var cursor=0;
    for(final boundary in [...RegExp(r'(?<=[.!?])\s+|[\r\n]+').allMatches(body),null]){
      final raw=body.substring(cursor,boundary?.start??body.length),value=raw.trim(),start=left+cursor+raw.length-raw.trimLeft().length,end=start+value.length;
      cursor=boundary?.end??body.length;
      if(value.length<5||value.length>240||!LogicalRouteM50A.instructionSafe(value)||!needle.hasMatch(value))continue;
      if({'causes','effects','examples','arguments','counterarguments','limitations','evidence','applications','facts','opinions','theories'}.contains(mode)&&!RegExp(r'^'+RegExp.escape(topic.trim())+r'\s+'+mode+r'\s*:',caseSensitive:false,unicode:true).hasMatch(value))continue;
      if(mode=='define'&&!prefix.hasMatch(value)||mode=='formula'&&(!formula.hasMatch(value)||!RegExp(r'[=+*/^×÷]|\bformula\s*:',caseSensitive:false).hasMatch(value))||mode=='variables'&&!RegExp(r'^'+RegExp.escape(topic.trim())+r'\s+variables\s*:',caseSensitive:false).hasMatch(value)||mode=='prerequisites'&&!RegExp(r'^'+RegExp.escape(topic.trim())+r'\s+(?:prerequisites\s*:|requires\b)',caseSensitive:false).hasMatch(value)||mode=='list'&&!value.toLowerCase().startsWith('${topic.trim().toLowerCase()}:'))continue;
      final selected={...hit,'start':start,'end':end,'text':value};
      // The exact index and page range were validated above in this synchronous call.
      if(start>=left&&end<=right&&start<end&&_safeBoundary(text,start)==start&&_safeBoundary(text,end)==end&&text.substring(start,end)==value)result.add(selected);
      if(result.length==5)break;
    }
    return result;
  }
  /// Existing encrypted lecture-note rows, supplied only by the account-scoped
  /// consumer. No document import, new store or network request is required.
  static List<Map<String,dynamic>> lectureStatements(List<Map<String,dynamic>> notes,String topic,String mode,Set<String> allowed,{String? courseId}) {
    if(!LogicalRouteM50A.instructionSafe(topic)||topic.trim().length<2||topic.length>100)return [];
    final appraisal={'appraise','evidence_practice'}.contains(mode), practice=mode=='practice';
    final facets=appraisal?['arguments','evidence','limitations','applications']:practice?['define','explain']:academicFacets(mode);
    final modes=facets.isEmpty?[mode]:facets;
    // Per-query work only: reuse one checked index and source digest across
    // facets. Preserve per-facet source order and round-robin output limits.
    final groups={for(final f in modes) f:<List<Map<String,dynamic>>>[]};
    final truncated={for(final f in modes) f:notes.length>500};
    final total={for(final f in modes) f:0};
    final topicNeedle=RegExp(r'(^|[^\p{L}\p{N}])'+RegExp.escape(topic.trim())+r'(?=$|[^\p{L}\p{N}])',caseSensitive:false,unicode:true);
    for(final n in notes.take(500)){
      final text=n['text'],title=n['title'],id=n['id'],cid=n['course_id']??'',updated=DateTime.tryParse('${n['updated_at']}');
      if(text is! String||title is! String||id is! String||cid is! String||updated==null||!LogicalRouteM50A.instructionSafe(title)||(cid.isNotEmpty&&!allowed.contains(cid))||(courseId!=null&&courseId!=cid))continue;
      if(text.length>maxText){for(final f in modes) {
        truncated[f]=true;
      }continue;}
      if(text.trim().isEmpty||!topicNeedle.hasMatch(text))continue;
      final index=build(text),found=search(text,index,topic,allHits:true);if(found.isEmpty)continue;
      for(final f in modes){
        // Once six distinct output candidates are known and five earlier
        // source groups are retained, later groups cannot enter the first five.
        if(groups[f]!.length>=5&&total[f]!>5)continue;
        final rows=answerStatements(text,index,found.first,topic,f),seen=<String>{};
        final unique=rows.where((h)=>seen.add(h['text'] as String)).toList();
        if(unique.isEmpty)continue;
        total[f]=total[f]!+unique.length;if(unique.length==5)truncated[f]=true;
        if(groups[f]!.length<5){
          groups[f]!.add(unique.map((h)=><String,dynamic>{...h,'title':title,'source_kind':'lecture_note','document_key':id,'revision':updated.millisecondsSinceEpoch,'course_id':cid,'prepared_sha256':index['text_hash'],'passage_sha256':digest(h['text'] as String),'source_date':null}).toList());
        }
      }
    }
    List<Map<String,dynamic>> result(String f){final rows=<Map<String,dynamic>>[];for(var i=0;i<5;i++){for(final g in groups[f]!){if(g.length>i)rows.add(g[i]);}}return rows.take(5).map((r)=>{...r,'coverage_limited':truncated[f]!||total[f]!>5}).toList();}
    if(facets.isEmpty)return result(mode);
    final limit=appraisal?1:practice?3:{'essay','claim_review'}.contains(mode)?1:2;
    final rows=facets.expand((f)=>result(f).take(limit).map((r)=>{...r,'facet':f,'coverage_limited':true}));
    return appraisal?rows.toList():rows.take(mode=='essay'?6:5).toList();
  }

  /// Combine actual sources by facet so a long note cannot displace every document.
  static List<Map<String,dynamic>> combineAcademicSources(List<Map<String,dynamic>> documents,List<Map<String,dynamic>> notes,String mode){
    final facets={'appraise','evidence_practice'}.contains(mode)?['arguments','evidence','limitations','applications']:academicFacets(mode);
    final result=<Map<String,dynamic>>[];
    List<Map<String,dynamic>> interleave(List<Map<String,dynamic>> a,List<Map<String,dynamic>> b,int limit){final out=<Map<String,dynamic>>[];for(var i=0;i<limit;i++){if(i<a.length)out.add(a[i]);if(i<b.length)out.add(b[i]);}return out.take(limit).map((r)=>{...r,'coverage_limited':r['coverage_limited']==true||a.length+b.length>limit}).toList();}
    if(facets.isEmpty)return interleave(documents,notes,5);
    for(final f in facets){result.addAll(interleave(documents.where((r)=>r['facet']==f).toList(),notes.where((r)=>r['facet']==f).toList(),facets.length>=4?1:2));}return result;
  }
  static List<String> academicFacets(String? mode){if(mode=='essay')return ['define','arguments','evidence','counterarguments','limitations','applications'];if(mode=='claim_review')return ['facts','opinions','theories','arguments','counterarguments'];final parts=mode?.split('+')??<String>[];return parts.length==2&&parts.toSet().length==2&&parts.every((p)=>{'causes','effects','examples','arguments','counterarguments','limitations','evidence','applications','prerequisites','variables'}.contains(p))?parts:[];}
  static List<Map<String,dynamic>> sourcePractice(List<Map<String,dynamic>> rows,String topic){
    if(!LogicalRouteM50A.instructionSafe(topic)||topic.length>80||rows.length>5)return [];final out=<Map<String,dynamic>>[],seen=<String>{};
    for(final r in rows){final t=r['text'],title=r['title'];if(t is! String||title is! String||!LogicalRouteM50A.instructionSafe(t)||!LogicalRouteM50A.instructionSafe(title)||r['passage_sha256']==null||r['prepared_sha256']==null||r['revision'] is! int||seen.contains(t)||RegExp(r'[\x00-\x1f\x7f]').hasMatch(t+title))continue;final words=t.split(RegExp(r' +'));if(words.length<5)continue;final count=words.length~/2;final cue=words.take(count<5?count:5).join(' ');if(cue.length>100)continue;seen.add(t);out.add({'kind':'theory','question':'${out.length+1}. In your own words, finish and explain: $cue …','answer':t,'options':<String>[]});if(out.length==3)break;}return out;
  }
  // Objective source-heading classification, never factual grading.
  static Map<String,dynamic> sourceAssessment(List<Map<String,dynamic>> rows,String topic){
    const labels=['arguments','evidence','limitations','applications'];final items=<Map<String,dynamic>>[],refs=<String,Map<String,dynamic>>{};
    if(topic.length>80||!LogicalRouteM50A.instructionSafe(topic)||rows.length>4)return {'items':items,'refs':refs};
    final prefix=RegExp('^'+RegExp.escape(topic.trim())+r'\s+('+labels.join('|')+r')\s*:\s*(.+)$',caseSensitive:false,unicode:true);
    final valid=<Map<String,dynamic>>[];
    for(final r in rows){final t=r['text'],title=r['title'];if(t is! String||title is! String||!LogicalRouteM50A.instructionSafe(t)||!LogicalRouteM50A.instructionSafe(title)||r['passage_sha256']==null||r['prepared_sha256']==null||r['revision'] is! int||RegExp(r'[\x00-\x1f\x7f]').hasMatch(t+title))continue;final m=prefix.firstMatch(t);if(m!=null&&m[1]!.toLowerCase()==r['facet'])valid.add({'r':r,'label':r['facet'],'body':m[2]!});}
    if(valid.map((x)=>x['label']).toSet().length<2)return {'items':items,'refs':refs};
    for(final x in valid){final body=x['body'] as String;if(valid.where((y)=>(y['body'] as String).trim().toLowerCase()==body.trim().toLowerCase()).length!=1)continue;final question='Which heading explicitly labels this source statement on $topic: $body?';if(question.length>300)continue;items.add({'kind':'elementary_mcq','question':question,'answer':x['label'],'options':labels.toList()});refs[question]=x['r'] as Map<String,dynamic>;}
    if(items.length<2){items.clear();refs.clear();}return {'items':items,'refs':refs};
  }
  static String academicAnswer(List<Map<String,dynamic>> rows,String topic,{String? mode}){
    if(mode=='summary')return 'Extractive topic summary — $topic (up to five exact current source statements, not a whole-document summary).\n\n${academicAnswer(rows,topic)}\nReview the complete originals for context, qualifications and omitted material.';
    if(mode=='essay'||mode=='claim_review'){
      final facets=academicFacets(mode),hash=RegExp(r'^[a-f0-9]{64}$'),valid=rows.where((r)=>facets.contains(r['facet'])&&r['title'] is String&&r['text'] is String&&LogicalRouteM50A.instructionSafe(r['title'] as String)&&LogicalRouteM50A.instructionSafe(r['text'] as String)&&hash.hasMatch('${r['passage_sha256']}')&&hash.hasMatch('${r['prepared_sha256']}')&&r['revision'] is int).toList();
      final headings=mode=='essay'?['Introduction and definition','Argument','Supporting evidence','Counterargument','Limitations','Application']:['Statements labelled facts','Statements labelled opinions','Statements labelled theories','Recorded arguments','Recorded counterarguments'];
      final present=facets.where((f)=>valid.any((r)=>r['facet']==f)).toList(),missing=facets.where((f)=>!present.contains(f)).toList();
      final sections=List.generate(facets.length,(i){final found=valid.where((r)=>r['facet']==facets[i]).take(1).toList();return '${headings[i]}:\n${found.isNotEmpty?academicAnswer(found,topic):'Evidence gap — no current authorized statement with this heading.'}';});
      final closing=mode=='essay'?'Conclusion: ${missing.isNotEmpty?'A defensible conclusion is not established; obtain the missing source sections and weigh them before submitting your own conclusion.':'The recorded material provides the sections above. Weigh the evidence and counterargument and write your own reasoned conclusion; no independent thesis or verdict was inferred.'}':'Source headings are not proof of truth. A statement labelled fact still needs independent verification; an opinion or theory is not automatically false. Compare both recorded positions and verify evidence without treating them as equally supported.';
      return '${mode=='essay'?'Source-grounded essay draft for ':'Recorded claim and viewpoint review for '}$topic (bounded authorized material; not a verified independent essay or factual assessment).\n\n${sections.join('\n\n')}\n\n$closing\nCoverage: ${present.length}/${facets.length} recorded headings.';
    }

    if(mode=='appraise')return 'Evidence appraisal for $topic (recorded material only):\n\n${['arguments','evidence','limitations','applications'].map((f)=>'${f.toUpperCase()}:\n${academicAnswer(rows.where((r)=>r['facet']==f).toList(),topic)}').join('\n\n')}\n\nAppraisal checklist: distinguish the claim from supporting evidence; verify methods, context and missing assumptions in the originals; assess applicability before drawing a conclusion. No strength of evidence or conclusion was inferred.';
    final facets=academicFacets(mode);if(facets.isNotEmpty)return '${facets.map((f)=>'${f[0].toUpperCase()}${f.substring(1)}:\n${academicAnswer(rows.where((r)=>r['facet']==f).toList(),topic)}').join('\n\n')}\nSeparate source statements; no relationship or causal conclusion was inferred.';
    final valid=rows.where((r)=>r['title'] is String&&r['text'] is String&&LogicalRouteM50A.instructionSafe(r['title'] as String)&&LogicalRouteM50A.instructionSafe(r['text'] as String)).toList();
    rows=valid.take(5).toList();
    if(rows.isEmpty)return 'No explicit supported statement for $topic in the bounded authorized material view. Prepare a relevant document or clarify the topic. No academic answer was inferred.';
    // Exact wording only; repeated text does not establish independent agreement.
    final groups=<String,List<Map<String,dynamic>>>{};
    for(final row in rows){groups.putIfAbsent(row['text'] as String,()=>[]).add(row);}
    final limited=valid.length>5||rows.any((r)=>r['coverage_limited']==true);
    final lines=<String>[];var i=0;
    for(final group in groups.entries){
      final refs=group.value.map((row)=>"${row['title']} · course ${row['course_id']??'unassigned'} · ${row['source_kind']=='lecture_note'?'lecture note update marker':'revision'} ${row['revision']} · ${row['page']==0?'page unavailable':'page ${row['page']}'} · UTF-16 offsets ${row['start']}–${row['end']} · passage SHA-256 ${row['passage_sha256']} · prepared SHA-256 ${row['prepared_sha256']}${row['source_date'] is Map?'\nLabelled date: ${row['source_date']['value']} (source text offsets ${row['source_date']['start']}–${row['source_date']['end']}, SHA-256 ${row['source_date']['sha256']}; not independently verified)':'\nPublication date unknown.'}").join('\n');
      lines.add('Statement ${++i}: ${group.key}\n${group.value.length>1?'Exact repeated wording (not independent corroboration).\n':''}Sources:\n$refs');
    }
    return '${groups.length>1?'Multiple distinct statements; they may differ or conflict. Compare the originals; no consensus was inferred.':limited?'Source-backed excerpt; additional statements may conflict. No consensus was inferred.':'Source-backed statement (quoted, not independently verified).'}\n${lines.join('\n\n')}\nBounded current local material view; source freshness or correctness is not independently verified.${limited?' Additional matching statements may be omitted; narrow by course or document.':''}';
  }
  static String compareAcademicSources(List<String> topics,List<List<Map<String,dynamic>>> sets,String mode){
    if(topics.length!=2||topics.any((t)=>t.length<2||t.length>48||!LogicalRouteM50A.instructionSafe(t))||topics.first.toLowerCase()==topics.last.toLowerCase()||sets.length!=2||sets.any((s)=>s.length>5)||!{'define','arguments','evidence','limitations','applications','examples','causes','effects','prerequisites'}.contains(mode))throw const FormatException('Invalid academic comparison.');
    final hash=RegExp(r'^[a-f0-9]{64}$');final valid=sets.map((rows)=>rows.where((r)=>r['title'] is String&&r['text'] is String&&LogicalRouteM50A.instructionSafe(r['title'] as String)&&LogicalRouteM50A.instructionSafe(r['text'] as String)&&hash.hasMatch('${r['passage_sha256']}')&&hash.hasMatch('${r['prepared_sha256']}')&&r['revision'] is int&&(r['revision'] as int)>0&&r['start'] is int&&r['end'] is int&&(r['start'] as int)>=0&&(r['end'] as int)>(r['start'] as int)&&(r['end'] as int)-(r['start'] as int)==(r['text'] as String).length).toList()).toList();
    final sides=valid.map((rows)=>rows.take(2).map((r)=>{...r,'coverage_limited':r['coverage_limited']==true||rows.length>2}).toList()).toList();
    final sections=List.generate(2,(i)=>"${topics[i]} — ${mode=='define'?'definition':mode}:\n${academicAnswer(sides[i],topics[i])}");
    final hint=valid.every((rows)=>rows.isNotEmpty)?'Compare what the two sets actually state: identify their scope, assumptions, and differences; use the exact passages to justify your comparison. Neither agreement nor a causal link is established by matching topics.':'At least one topic lacks eligible evidence. Obtain the missing passage before comparing the two; no conclusion was inferred.';
    return 'Two-topic source comparison (temporary, exact recorded material):\n\n${sections.join('\n\n')}\n\nStudy prompt: $hint';
  }
  static Map<String,dynamic>? labelledDate(String text,DateTime now){
    final matches=RegExp(r'^(?:publication date|published|source date)[ \t]*:[ \t]*(\d{4}-\d{2}-\d{2})[ \t]*$',caseSensitive:false,multiLine:true).allMatches(text).take(2).toList();
    if(matches.length!=1||matches.single.end>800)return null;final match=matches.single,value=match[1]!,parsed=DateTime.tryParse('${value}T00:00:00Z');
    if(parsed==null||parsed.toIso8601String().substring(0,10)!=value||parsed.isAfter(now))return null;
    return {'value':value,'start':match.start,'end':match.end,'sha256':digest(match[0]!)};
  }
  // Python gateway reports Unicode code-point offsets; Dart uses UTF-16.
  static ({int start,int end}) evidenceLocation(String source,String evidence,Object? offset){
    if(offset is! int||offset<0||evidence.isEmpty)throw const FormatException('Invalid source evidence location.');
    final units=source.runes.toList(),quote=evidence.runes.toList();
    if(offset+quote.length>units.length||String.fromCharCodes(units.sublist(offset,offset+quote.length))!=evidence)throw const FormatException('Invalid source evidence location.');
    final start=String.fromCharCodes(units.take(offset)).length;
    return (start:start,end:start+evidence.length);
  }
  static String pageMapDigest(String text,List<dynamic>? pages)=>digest(jsonEncode(_ranges(text,pages)));
  /// Validate provenance against the current indexed text and original page map.
  static bool currentHit(String text,Object? index,Map<String,dynamic> hit,{List<dynamic>? pages}){
    try{
      if(!valid(text,index))return false;
      final start=hit['start'] as int,end=hit['end'] as int,page=hit['page'] as int;
      if(start<0||end<=start||end>text.length||_safeBoundary(text,start)!=start||_safeBoundary(text,end)!=end||text.substring(start,end)!=hit['text'])return false;
      return _ranges(text,pages).any((r)=>r['page']==page&&r['start']!<=start&&r['end']!>=end);
    }catch(_){return false;}
  }

  /// Select one complete, matching sentence near an already retrieved hit.
  /// Reject a whole document, partial sentences, and oversized passages.
  static Map<String,dynamic>? generationPassage(String text, Map<String,dynamic> hit, String query, {List<dynamic>? pages}) {
    final terms=_terms(query), start=hit['start'] as int, end=hit['end'] as int;
    if(terms.isEmpty||terms.length>16||start<0||end>text.length||start>=end)return null;
    final ranges=_ranges(text,pages);
    final page=ranges.where((p)=>p['page']==hit['page']&&p['start']!<=start&&p['end']!>=end).toList();
    if(page.length!=1)return null;
    final left=page.single['start']!,right=page.single['end']!;
    Map<String,dynamic>? best;
    // Only complete sentence-like segments; line breaks and page edges are
    // explicit boundaries in reviewed text. Do not cut a sentence to fit.
    final segment=text.substring(left,right);var cursor=0;
    final ends=[...RegExp(r'(?<=[.!?])\s+|[\r\n]+').allMatches(segment),null];
    for(final m in ends){
      final raw=segment.substring(cursor,m?.start??segment.length),value=raw.trim(),a=left+cursor+raw.length-raw.trimLeft().length,b=a+value.length;
      cursor=m?.end??segment.length;
      if(!LogicalRouteM50A.instructionSafe(value)||a>=end||b<=start||value.length<40||utf8.encode(value).length>480||value==text.trim()||!terms.every(_terms(value).contains))continue;
      if(best==null||utf8.encode(value).length<utf8.encode(best['text'] as String).length){best={...hit,'start':a,'end':b,'text':value};}
    }
    return best;
  }

}
