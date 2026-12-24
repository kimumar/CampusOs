import 'dart:convert';
import 'dart:math';
import 'package:cryptography/cryptography.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'academic_numeric_r211.dart';
import 'academic_knowledge_r299.dart';
import 'auth_api.dart';
import 'manual_backup051.dart';

/// Transient local guided study. Draft keys are not verified mastery.
class GuidedPracticeR228 {
  GuidedPracticeR228(Object? raw,{required this.plus,List<Map<String,dynamic>> prior=const [],this.sourceClassification=false,List<String> starterPrior=const [],this.tutorialMode=false}) {
    if(tutorialMode&&(!plus||sourceClassification||starterPrior.isNotEmpty))throw const FormatException('Invalid local tutorial mode.');
    if(raw is! List||raw.isEmpty||raw.length>(plus?20:3))throw const FormatException('Invalid practice set.');
    bool safe(Object? x,int cap)=>x is String&&x.trim().isNotEmpty&&x.length<=cap&&!RegExp(r'[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u206f]').hasMatch(x);
    final seen=<String>{};
    for(final item in raw){
      if(item is! Map||item.length!=4||!item.keys.every({'kind','question','answer','options'}.contains)||!{...basic,if(plus)...{'theory','calculation','application','adaptive'}}.contains(item['kind'])||!safe(item['question'],plus?300:160)||!safe(item['answer'],plus?1200:100)||item['options'] is! List)throw const FormatException('Invalid practice item.');
      final o=item['options'] as List;if(o.length>4||o.any((x)=>!safe(x,100)))throw const FormatException('Invalid choices.');
      if(item['kind']=='elementary_mcq'?(o.length<2||!o.contains(item['answer'])||o.map((x)=>(x as String).trim().toLowerCase()).toSet().length!=o.length):o.isNotEmpty)throw const FormatException('Invalid choices.');
      final k=(item['question'] as String).trim().toLowerCase().replaceAll(RegExp(r'\s+'),' ').replaceFirst(RegExp(r'[?.!]+$'),'');if(!seen.add(k)||k.isEmpty||item['kind']=='calculation'&&!keyCheck(item['question'] as String,item['answer'] as String))throw const FormatException('Invalid or duplicate practice question.');
      rows.add(Map<String,dynamic>.from(item)..['options']=List<String>.from(o));
    }if(sourceClassification&&(!plus||rows.length<2||rows.length>4||rows.any((r)=>r['kind']!='elementary_mcq'||!{'arguments','evidence','limitations','applications'}.contains(r['answer'])||!(r['question'] as String).startsWith('Which heading explicitly labels this source statement on '))||rows.map((r)=>r['answer']).toSet().length!=rows.length))throw const FormatException('Invalid source classification set.');queue.addAll(List.generate(rows.length,(i)=>i));if(starterPrior.isNotEmpty){if(!plus||sourceClassification||rows.any((r)=>r['kind']!='elementary_mcq')||starterPrior.length!=rows.length||!starterPrior.every(AcademicKnowledgeR299.outcomes.contains))throw const FormatException('Invalid starter history.');const rank={'review':0,'recovered':1,'assisted':2,'first':3};queue.sort((a,b){final c=rank[starterPrior[a]]!.compareTo(rank[starterPrior[b]]!);return c!=0?c:a.compareTo(b);});}_choose(0,validEvidence({'plus':plus,'items':prior})?prior:const []);
  }
  static bool keyCheck(String question,String answer){
    final q=question.trim().replaceFirst(RegExp(r'\?$'),'').trim();
    final r=AcademicNumericR211.answer(q,plus:true,strict:true);
    if(r==null||r['status']!='ok')return false;
    if(r['kind']=='roots'){
      final eq=RegExp(r'^solve\s+(.+?=.+)$',caseSensitive:false).firstMatch(q),parts=answer.split(',').map((x)=>x.trim()).toList();final expected=r['values'] as List;
      if(eq==null||parts.length!=expected.length||parts.any((x)=>!RegExp(r'^[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[-+]?\d+)?$',caseSensitive:false).hasMatch(x)))return false;
      final xs=parts.map(double.tryParse).toList();if(xs.any((v)=>v==null||!v.isFinite))return false;final values=xs.cast<double>()..sort();
      for(var i=0;i<values.length;i++){final x=values[i],y=(expected[i] as num).toDouble();if(x!=y&&(x-y).abs()>1e-6*max(x.abs(),y.abs())||AcademicNumericR211.answer('verify root x=$x in ${eq[1]}',plus:true)?['status']!='match')return false;}return true;
    }
    return AcademicNumericR211.answer('verify $q; result: $answer',plus:true)?['status']=='match';
  }
  static const basic={'recall','definition','elementary_mcq'};
  static bool wants(String q)=>RegExp(r'^(?:please )?(?:(?:give|generate|create|make) (?:me )?(?:\d{1,3} )?(?:practice questions?|mcqs?|flashcards?) (?:on|about|for)|quiz me (?:on|about)|test me (?:on|about)|(?:give me |start )?(?:exam|examination|socratic|guided) practice (?:on|about|for)|(?:help me )?prepare (?:me )?for (?:an? |my )?(?:exam|examination) (?:on|about)|socratic tutor me (?:on|about))\s+\S',caseSensitive:false).hasMatch(q.trim());
  final bool plus,sourceClassification,tutorialMode;
  final rows=<Map<String,dynamic>>[],queue=<int>[],reviewed=<int>{},first=<int>{};
  final _evidence=<int,Map<String,dynamic>>{};
  static const kinds={'recall','definition','elementary_mcq','theory','calculation','application','adaptive'};
  static const checked={'checked_first','checked_assisted','checked_value','checked_units','checked_roots','unchecked'};
  static bool validEvidence(Object? raw){if(raw is! Map||raw.length!=2||!raw.keys.every({'plus','items'}.contains)||raw['plus'] is! bool||raw['items'] is! List)return false;final items=raw['items'] as List;return items.isNotEmpty&&items.length<=(raw['plus']==true?20:3)&&items.every((x)=>x is Map&&(x.length==2||x.length==3&&x['recovered']==true&&{'checked_units','checked_roots','checked_value','unchecked','draft_review'}.contains(x['outcome']))&&x.keys.every({'kind','outcome','recovered'}.contains)&&x.containsKey('kind')&&x.containsKey('outcome')&&(!x.containsKey('recovered')||x['recovered']==true)&&kinds.contains(x['kind'])&&(raw['plus']==true||basic.contains(x['kind']))&&(x['kind']=='calculation'?checked.contains(x['outcome']):basic.contains(x['kind'])?{'draft_match','draft_review'}.contains(x['outcome']):{'self_again','self_developing','self_confident'}.contains(x['outcome'])));}
  static Map<String,dynamic> learningSummary(Iterable<Map<String,dynamic>> items){final good=items.where((x)=>x['outcome']=='checked_first').length;final weak=items.where((x)=>{'checked_value','checked_units','checked_roots','checked_assisted','unchecked','draft_review','self_again','self_developing'}.contains(x['outcome'])).toList();bool has(String x)=>weak.any((r)=>r['outcome']==x);final level=weak.isNotEmpty?'foundation':good>=2?'extend':'reinforce';final advice=has('checked_units')?'Revisit units and dimensions, then retry a similar explicit calculation.':has('checked_roots')?'Review all candidate roots and substitute them in the original equation.':has('checked_value')?'Review operands, signs and substitution before another calculation.':weak.isNotEmpty?'Review the relevant notes or example, then retry the weak topic before moving on.':level=='extend'?'Try a more demanding application; the checked attempts do not certify the whole topic.':'Consolidate the topic with Smart Recall; conceptual draft matches and confidence are not verified mastery.';return {'difficulty':level,'advice':advice,'checked':good,'review':weak.length,'recovered':items.where((x)=>x['recovered']==true).length,'activity':weak.isNotEmpty?'notes':level=='extend'?'practice':'recall'};}
  void _choose(int position,Iterable<Map<String,dynamic>> history){if(position>=rows.length||history.isEmpty)return;final level=learningSummary(history)['difficulty'];if(level=='reinforce')return;final weakKinds=history.where((x)=>{'checked_value','checked_units','checked_roots','checked_assisted','unchecked','draft_review','self_again','self_developing'}.contains(x['outcome'])).map((x)=>x['kind']).toSet();int rank(Object? kind)=>kind=='adaptive'?3:basic.contains(kind)?1:2;var best=position;for(var i=position+1;i<rows.length;i++){final ka=rows[queue[i]]['kind'],kb=rows[queue[best]]['kind'],a=rank(ka),b=rank(kb);if((level=='foundation'?a<b:a>b)||(level=='foundation'&&a==b&&weakKinds.contains(ka)&&!weakKinds.contains(kb)))best=i;}final hold=queue[position];queue[position]=queue[best];queue[best]=hold;}
  List<String> starterReview(){if(!complete||rows.any((r)=>r['kind']!='elementary_mcq'))throw StateError('Complete objective starter practice first.');return List.generate(rows.length,(i)=>first.contains(i)?'first':_evidence[i]?['recovered']==true?'recovered':_evidence[i]?['outcome']=='draft_match'?'assisted':'review');}
  Map<String,dynamic> learning(){if(!complete)throw StateError('Complete practice first.');final indices=_evidence.keys.toList()..sort();return {'plus':plus,'items':[for(final i in indices)Map<String,dynamic>.from(_evidence[i]!)]};}
  String reviewSuggestion(){if(complete||!revealed)return 'Hard';final observed=_evidence[queue[active]];return observed?['outcome']=='checked_first'?'Good':observed?['outcome']=='draft_match'||observed==null?'Hard':'Again';}
  Map<String,dynamic> summary()=>learningSummary(_evidence.values);
  List<Map<String,dynamic>> classificationReview(){if(!complete||!sourceClassification)throw StateError('Complete evidence classification first.');return List.generate(rows.length,(i)=>{'label':rows[i]['answer'],'firstMatch':first.contains(i),'recovered':_evidence[i]?['recovered']==true});}
  int active=0,hints=0,attempts=0;bool revealed=false,done=false;
  String lastAnswer='',firstChoice='';String message='Try an answer before checking the draft.';
  int get checkedTotal=>rows.where((r)=>r['kind']=='calculation').length;
  int get checkedMatched=>first.where((i)=>rows[i]['kind']=='calculation').length;
  bool get complete=>active>=queue.length;
  Map<String,dynamic> get row=>rows[queue[active]];
  void hint(){if(complete||revealed)return;hints=(hints+1).clamp(0,2).toInt();if(tutorialMode){final kind=row['kind'];final clues=kind=='application'?['Identify the given situation and the specific concept you need to apply.','Explain the connection using observable evidence and state one condition under which it might not hold.']:kind=='adaptive'?['Separate the claim, observations and assumptions.','Describe evidence that could challenge your interpretation and what would remain uncertain.']:(row['question'] as String).startsWith('Distinguish ')?['Use the same comparison criterion for both concepts.','State one difference and one condition or limit; a recorded association does not prove causation.']:kind=='theory'?['Start with the main definition or principle in your own words.','Identify a defining condition or limitation, then check your reasoning against course evidence.']:['Identify the key distinguishing words in the question.','Compare each option against the recorded concept or relationship.'];message=clues[hints-1];return;}if(sourceClassification){message=hints==1?'Does the statement present a claim, report support, name a limitation, or describe an application?':'Arguments present a position; evidence supports or challenges it; limitations qualify it; applications describe its use. Check how your notes labelled the statement.';return;}message=hints==1?'Recall the key definition or principle before choosing an answer.':(row['options'] as List).isNotEmpty?'Compare the options with the definition and eliminate those that conflict.':basic.contains(row['kind'])&&RegExp(r'^[A-Za-z]{4,24}$').hasMatch(row['answer'] as String)?'The draft key starts with “${(row['answer'] as String)[0]}” and has ${(row['answer'] as String).length} letters.':'State the main idea first; check the conditions, signs or units if applicable.';}
  void submit(String value){if(complete||revealed||value.trim().isEmpty||value.length>1200)throw const FormatException('Enter an answer first.');lastAnswer=value.trim();attempts++;if(attempts==1)firstChoice=lastAnswer;final computed=row['kind']=='calculation',objective=basic.contains(row['kind'])||computed;
    final equal=computed?keyCheck(row['question'] as String,value.trim()):value.trim()==(row['answer'] as String).trim();
    var outcome=equal?(hints>0||attempts>1?'checked_assisted':'checked_first'):'unchecked';if(computed&&!equal){final problem=(row['question'] as String).trim().replaceFirst(RegExp(r'\?$'),'').trim(),claim=AcademicNumericR211.answer('verify $problem; result: ${value.trim()}',plus:true);if(claim?['status']=='incompatible') {
      outcome='checked_units';
    } else if(claim?['status']=='mismatch')outcome='checked_value';else if(RegExp(r'^solve\s',caseSensitive:false).hasMatch(problem)&&RegExp(r'^[+\-0-9.eE,\s]+$').hasMatch(value.trim()))outcome='checked_roots';}if(objective)_evidence.putIfAbsent(queue[active],()=>{'kind':row['kind'],'outcome':computed?outcome:equal?'draft_match':'draft_review'});
    if(objective&&equal){final observed=_evidence[queue[active]];if(observed!=null&&{'checked_units','checked_roots','checked_value','unchecked','draft_review'}.contains(observed['outcome']))observed['recovered']=true;if(attempts==1&&hints==0&&!reviewed.contains(queue[active]))first.add(queue[active]);revealed=done=true;message=computed?'Matches the independently checked computation. Formula applicability and assumptions are not certified.':sourceClassification?'Matches the heading recorded in your notes. Review the exact statement before continuing.':'Matches the draft key. Review the explanation before continuing.';}
    else if(objective&&attempts<2){hint();message=computed?(outcome=='checked_units'?'Check units and dimensional consistency. ':outcome=='checked_roots'?'Check every root in the original equation and give the complete set. ':outcome=='checked_value'?'Check operands, signs and numerical substitution. ':'The supplied value or unit could not be verified. ')+message:sourceClassification?'Not the recorded heading. $message':'Not an exact draft-key match. $message';}
    else{revealed=true;done=objective;message=computed?'Review the checked numeric key, operands and units. Unsupported representations are not graded.':objective?(sourceClassification?'Review the recorded heading and original statement. You will see this item once more.':'Compare your answer with the draft key; an alternative may still be correct.'):'Compare your reasoning with the draft. Only you can self-assess this open response.';if(objective&&reviewed.add(queue[active]))queue.add(queue[active]);}
  }
  void next([String? rating]){if(complete||!revealed)throw const FormatException('Attempt the question first.');if(!done){if(!{'again','developing','confident'}.contains(rating))throw const FormatException('Choose a self-rating.');_evidence.putIfAbsent(queue[active],()=>{'kind':row['kind'],'outcome':'self_$rating'});if(rating!='confident'&&reviewed.add(queue[active]))queue.add(queue[active]);}active++;_choose(active,_evidence.values);hints=attempts=0;lastAnswer='';firstChoice='';revealed=done=false;message='Try an answer before checking the draft.';}
}

/// Bounded local chat history. No sync, upload, automatic deletion or quota state.
class ChatHistoryR161 {
  static const careerPlaceholder="Live career results are not cached. Open the authorized feature for current listings.";
  static const cap=6*1024*1024; // plaintext; encrypted record remains below 8 MiB plus envelope
  static const intents={'courses','timetable','tasks','cgpa','mission','tomorrow','catch_up','rescue','autopilot','recall','mastery','mistakes','practice','notes','worklife','competitions','events','gigs','opportunities','forecast','financial_referrals','financial_ambassador','financial_commissions','financial_profit','financial_withdrawals','financial_subscription'};
  static const archiveAfter=Duration(days:30);
  static bool _str(Object? v,int max,[int min=0])=>v is String&&v.length>=min&&v.length<=max;
  static bool _id(Object? v)=>v is String&&RegExp(r'^[a-f0-9-]{36}$').hasMatch(v);
  static bool _time(Object? v)=>v is int&&v>=0&&v<=9007199254740991;
  static bool _keys(Map m,Set<String> keys)=>m.length==keys.length&&m.keys.every(keys.contains);
  static bool _intent(Object? v)=>v==null||intents.contains(v);
  static Map<String,dynamic> empty(String account)=>{'version':1,'account':account,'revision':0,'chats':<Map<String,dynamic>>[]};
  static int size(Map<String,dynamic> s)=>utf8.encode(jsonEncode(s)).length;
  static Map<String,dynamic> validate(Map<String,dynamic> s,String account){
    if(!_keys(s,{'version','account','revision','chats'})||s['version']!=1||s['account']!=account||!_id(account)||!_time(s['revision'])||s['chats'] is! List||(s['chats'] as List).length>3000||size(s)>cap)throw const FormatException('Invalid or oversized chat history.');
    final ids=<String>{};
    for(final c in s['chats'] as List){
      if(c is! Map||!_keys(c,{'id','title','updated','pinned','archived','turns'})||!_id(c['id'])||!ids.add(c['id'] as String)||!_str(c['title'],100,1)||!_time(c['updated'])||c['pinned'] is! bool||c['archived'] is! bool||c['pinned']==true&&c['archived']==true||c['turns'] is! List||(c['turns'] as List).length>10000)throw const FormatException('Invalid chat.');
      for(final t in c['turns'] as List){
        if(t is! Map||!_keys(t,{'question','answer','intent','destination','premium','generated','minutes','created',if(t.containsKey('learning_rating'))'learning_rating',if(t.containsKey('learning_evidence'))'learning_evidence',if(t.containsKey('starter_evidence'))'starter_evidence'})||!_str(t['question'],300,1)||!_str(t['answer'],5000,1)||!_intent(t['intent'])||!_intent(t['destination'])||t['premium'] is! bool||t['generated'] is! bool||!_time(t['created'])||!(t['minutes']==null||t['minutes'] is int&&t['minutes']>=15&&t['minutes']<=240))throw const FormatException('Invalid chat turn.');
        if(({'gigs','opportunities'}.contains(t['intent'])||{'gigs','opportunities'}.contains(t['destination']))&&t['premium']!=true)throw const FormatException('Invalid career access marker.');
        if(t['premium']==true&&t['answer']!=careerPlaceholder)throw const FormatException('Live career listings cannot be stored.');if(t.containsKey('learning_rating')&&(!{'again','developing','confident'}.contains(t['learning_rating'])||followUp(t)==null))throw const FormatException('Invalid self-rated practice evidence.');if(t.containsKey('learning_evidence')&&(t['generated']!=true||t['premium']!=false||t['intent']!=null||t['destination']!=null||!GuidedPracticeR228.validEvidence(t['learning_evidence'])))throw const FormatException('Invalid local learning evidence.');if(t.containsKey('starter_evidence')&&!_validStarter(t,t['starter_evidence']))throw const FormatException('Invalid starter evidence.');
      }
    }return s;
  }
  static Map<String,dynamic> clone(Map<String,dynamic> s)=>Map<String,dynamic>.from(jsonDecode(jsonEncode(s)) as Map);
  static List<Map<String,dynamic>> chats(Map<String,dynamic> s)=>(s['chats'] as List).cast<Map<String,dynamic>>();
  static Map<String,dynamic> chat(Map<String,dynamic> s,String id)=>chats(s).firstWhere((c)=>c['id']==id,orElse:()=>throw StateError('Conversation changed.'));
  static Map<String,dynamic> edit(Map<String,dynamic> s,void Function(Map<String,dynamic>) change){validate(s,s['account'] as String);final next=clone(s);change(next);next['revision']=(next['revision'] as int)+1;return validate(next,s['account'] as String);}
  static Map<String,dynamic> create(Map<String,dynamic> s,String id,String title,int now)=>edit(s,(n){if(chats(n).any((c)=>c['id']==id))throw StateError('Duplicate conversation.');chats(n).insert(0,{'id':id,'title':title.trim(),'updated':now,'pinned':false,'archived':false,'turns':<Map<String,dynamic>>[]});});
  static Map<String,dynamic> rename(Map<String,dynamic> s,String id,String title)=>edit(s,(n)=>chat(n,id)['title']=title.trim());
  static Map<String,dynamic> pin(Map<String,dynamic> s,String id,bool pinned)=>edit(s,(n){final c=chat(n,id);c['pinned']=pinned;if(pinned)c['archived']=false;});
  static Map<String,dynamic> archive(Map<String,dynamic> s,String id,bool archived,int now)=>edit(s,(n){final c=chat(n,id);c['archived']=archived;if(archived){c['pinned']=false;}else{c['updated']=now;}});
  static Map<String,dynamic> remove(Map<String,dynamic> s,String id)=>edit(s,(n){chat(n,id);chats(n).removeWhere((c)=>c['id']==id);});
  static Map<String,dynamic> archiveInactive(Map<String,dynamic> s,int now,{int days=30}){if(days<1||days>365)throw const FormatException('Invalid archive threshold.');bool due(Map c)=>c['pinned']==false&&c['archived']==false&&now-(c['updated'] as int)>=Duration(days:days).inMilliseconds;if(!chats(s).any(due))return s;return edit(s,(n){for(final c in chats(n).where(due)) {
    c['archived']=true;
  }});}
  static Map<String,dynamic> append(Map<String,dynamic> s,String id,Map<String,dynamic> turn,int now)=>edit(s,(n){final c=chat(n,id);(c['turns'] as List).add(turn);c['updated']=now;c['archived']=false;});
  static Map<String,dynamic> saveLearning(Map<String,dynamic> s,String id,int index,String topic,Map<String,dynamic> evidence){if(!GuidedPracticeR228.validEvidence(evidence))throw const FormatException('Invalid local learning evidence.');return edit(s,(n){final c=chat(n,id),turns=c['turns'] as List;if(c['archived']==true||index<0||index!=turns.length-1)throw StateError('Practice changed.');final t=turns[index] as Map;if(t['question']!=topic||t['generated']!=true||t['premium']!=false||t['intent']!=null||t['destination']!=null||t.containsKey('learning_evidence'))throw StateError('Practice changed or already recorded.');t['learning_evidence']=clone(evidence);});}
  static bool _validStarter(Map t,Object? e){final q=t['question'];final p=q is String?AcademicKnowledgeR299.practice(q):null;return t['generated']==false&&t['premium']==false&&t['intent']==null&&t['destination']==null&&!t.containsKey('learning_evidence')&&!t.containsKey('learning_rating')&&p!=null&&p['status']=='ok'&&e is Map&&_keys(e,{'revision','topic','outcomes'})&&e['revision']=='R299'&&e['topic']==p['id']&&e['outcomes'] is List&&(e['outcomes'] as List).length==(p['items'] as List).length&&(e['outcomes'] as List).every(AcademicKnowledgeR299.outcomes.contains);}
  static Map<String,dynamic> saveStarter(Map<String,dynamic> s,String id,int index,String q,List<String> outcomes)=>edit(s,(n){final c=chat(n,id),turns=c['turns'] as List;if(c['archived']==true||index<0||index!=turns.length-1)throw StateError('Starter practice changed.');final t=turns[index] as Map,p=AcademicKnowledgeR299.practice(q),e={'revision':'R299','topic':p?['id'],'outcomes':List<String>.from(outcomes)};if(t['question']!=q||t.containsKey('starter_evidence')||!_validStarter(t,e))throw StateError('Starter practice changed or already recorded.');t['starter_evidence']=e;});
  static const starterRevisionPlaceholder='Starter revision reviewed locally. Reopen a current review to see eligible practice evidence; no results or plan were saved in this turn.';
  static Map<String,dynamic>? starterRevisionRequest(String q,Map<String,dynamic>? previous){
    if(q.length>300)return null;final x=q.trim(),direct=RegExp(r'^(?:please )?(?:review my starter practice|plan my starter revision(?: for (\d{1,3}) minutes?)?)\??$',caseSensitive:false).firstMatch(x);
    final anchor=previous?['generated']==false&&previous?['premium']==false&&previous?['intent']==null&&previous?['destination']==null&&previous?['answer']==starterRevisionPlaceholder;
    final follow=anchor?RegExp(r'^(?:make it |i have |only |for |actually,?\s+use\s+|correct the duration to\s+)(\d{1,3}) (?:minutes?|mins?)\??$',caseSensitive:false).firstMatch(x):null;
    if(direct!=null||follow!=null){final raw=(direct??follow!)[1],minutes=raw==null?null:int.parse(raw);return {'valid':minutes==null||minutes>=15&&minutes<=120,'minutes':minutes};}
    return RegExp(r'\b(?:my starter (?:practice|revision)|starter revision plan)\b',caseSensitive:false).hasMatch(x)||anchor&&RegExp(r'^(?:make it|i have|only|for|actually,?\s+use|correct the duration to)\b',caseSensitive:false).hasMatch(x)?{'valid':false,'minutes':null}:null;
  }
  static ({List<Map<String,dynamic>> rows,int conflicts}) _starterEvidence(Map<String,dynamic> s,String account,String id,bool plus,int now){
    validate(s,account);final c=chat(s,id);if(!plus||c['archived']==true||!_time(now))throw StateError('Current Plus and active conversation required.');
    const day=86400000;final groups=<String,({Map<String,dynamic> p,Map<int,Map<String,List<String>>> byTime})>{};
    for(final raw in c['turns'] as List){final t=raw as Map,e=t['starter_evidence'],at=t['created'] as int;if(e==null||at>now||at<now-90*day)continue;final p=AcademicKnowledgeR299.practice(t['question'] as String)!,topic=p['id'] as String,g=groups.putIfAbsent(topic,()=>(p:p,byTime:<int,Map<String,List<String>>>{})),outcomes=List<String>.from(e['outcomes'] as List);g.byTime.putIfAbsent(at,()=>{})[jsonEncode(outcomes)]=outcomes;}
    final rows=<Map<String,dynamic>>[];var conflicts=0;for(final entry in groups.entries){final g=entry.value,times=g.byTime.keys.toList()..sort((a,b)=>b.compareTo(a)),latest=g.byTime[times.first]!;if(latest.length!=1){conflicts++;continue;}final outcomes=latest.values.single,previous=times.length>1&&g.byTime[times[1]]!.length==1?g.byTime[times[1]]!.values.single:null,first=outcomes.where((v)=>v=='first').length,review=outcomes.where((v)=>v=='review').length,weak=outcomes.length-first,interval=review>0?0:weak>0?1:7;rows.add({'id':entry.key,'topic':g.p['topic'],'prompt':g.p['prompt'],'outcomes':outcomes,'first':first,'total':outcomes.length,'review':review,'weak':weak,'at':times.first,'due':times.first+interval*day,'previousFirst':previous?.where((v)=>v=='first').length});}
    return (rows:rows,conflicts:conflicts);
  }
  static Map<String,dynamic> starterRevision(Map<String,dynamic> s,String account,String id,bool plus,int now,int? minutes){
    if(minutes!=null&&(minutes<15||minutes>120))throw StateError('Choose 15–120 minutes.');final evidence=_starterEvidence(s,account,id,plus,now),rows=evidence.rows,conflicts=evidence.conflicts;
    final due=rows.where((r)=>(r['due'] as int)<=now).toList()..sort((a,b){for(final k in ['review','weak']){final c=(b[k] as int).compareTo(a[k] as int);if(c!=0)return c;}final c=(a['due'] as int).compareTo(b['due'] as int);return c!=0?c:(a['id'] as String).compareTo(b['id'] as String);});
    final count=min(3,min(due.length,minutes==null?3:minutes~/15)),budget=minutes==null?null:min(minutes,count*30),blocks=<Map<String,dynamic>>[];
    for(var i=0;i<count;i++) {
      blocks.add({...due[i],'minutes':budget==null?null:budget~/count+(i<budget%count?1:0)});
    }
    String date(int t)=>DateTime.fromMillisecondsSinceEpoch(t,isUtc:true).toIso8601String().substring(0,10);
    final lines=<String>['Starter revision · this conversation only (up to 90 days of saved outcomes).','Timing is a suggested heuristic: unresolved items now, assisted/recovered items after 1 day, all unaided matches after 7 days. Bundled keys are not independently reviewed; this is not mastery or official marks.'];
    if(rows.isEmpty){lines.add('No unambiguous saved starter practice in the permitted window. Complete and explicitly save a concept practice first.');}else if(due.isEmpty){lines.add('No review is due under this heuristic. Earliest suggested review: ${date(rows.map((r)=>r['due'] as int).reduce(min))} UTC.');}
    for(final b in blocks){final prior=b['previousFirst']==null?'':" Previous saved result: ${b['previousFirst']}/${b['total']} unaided.";lines.add("${b['minutes']==null?'Review':'${b['minutes']} min'} — ${b['topic']}: ${b['first']}/${b['total']} unaided first matches; ${b['review']} still need review.$prior\n${(b['review'] as int)>0?'Re-read the relevant definition and retry the missed items.':(b['weak'] as int)>0?'Retry assisted or recovered items without hints.':'Recall the concept without notes, then compare with the recorded key.'}\nDraft: ${b['prompt']}");}
    if(due.length>count)lines.add('${due.length-count} additional due topic(s) omitted from this bounded review.');if(conflicts>0)lines.add('$conflicts topic(s) excluded because the latest same-time outcomes conflict.');if(minutes!=null)lines.add('${budget??0}/$minutes minutes suggested; ${minutes-(budget??0)} minutes unallocated.');
    lines.add('Open Quick Study or Daily Missions to review your actual schedule separately. No plan, grade, completion or new practice was recorded.');return {'text':lines.join('\n\n'),'blocks':blocks,'eligible':rows.length,'due':due.length,'conflicts':conflicts};
  }
  static String? explanationPreference(Map<String,dynamic> s,String account,int now){validate(s,account);var latest=-1;final modes=<String>{};for(final c in s['chats'] as List){if(c['archived']==true)continue;for(final t in c['turns'] as List){final at=t['created'] as int;if(t['premium']==true||t['generated']==true||t['intent']!=null||t['destination']!=null||at>now||at<latest)continue;final mode=AcademicKnowledgeR299.preferenceRequest(t['question'] as String);if(mode==null||t['answer']!=AcademicKnowledgeR299.preferenceAnswer(mode))continue;if(at>latest){latest=at;modes.clear();}modes.add(mode);}}return modes.length==1?modes.single:null;}
  static List<String> priorStarter(Map<String,dynamic> s,String account,String id,String q,bool plus,int now){validate(s,account);final c=chat(s,id),p=AcademicKnowledgeR299.practice(q);if(!plus||c['archived']==true||p?['status']!='ok')return [];for(final row in _starterEvidence(s,account,id,plus,now).rows){if(row['id']==p!['id'])return List<String>.from(row['outcomes'] as List);}return [];}
  static String practiceTopic(String q){final m=RegExp(r'^(?:please )?(?:(?:give|generate|create|make) (?:me )?(?:\d{1,3} )?(?:practice questions?|mcqs?|flashcards?) (?:on|about|for)|quiz me (?:on|about)|test me (?:on|about)|(?:give me |start )?(?:exam|examination|socratic|guided) practice (?:on|about|for)|(?:help me )?prepare (?:me )?for (?:an? |my )?(?:exam|examination) (?:on|about)|socratic tutor me (?:on|about))\s+(.+)$',caseSensitive:false).firstMatch(q.trim());return (m?[1]??q).trim();}
  static List<Map<String,dynamic>> priorLearning(Map<String,dynamic> s,String account,String id,String topic,bool plus,int now){validate(s,account);final c=chat(s,id);if(c['archived']==true)return [];var latest=-1;final choices=<String,List>{};for(final t in c['turns'] as List){final at=t['created'] as int,e=t['learning_evidence'];if(e is! Map||practiceTopic(t['question'] as String)!=practiceTopic(topic)||e['plus']!=plus||at>now||at<now-const Duration(days:90).inMilliseconds||at<latest)continue;if(at>latest){latest=at;choices.clear();}final items=e['items'] as List;choices[jsonEncode(items)]=items;}return choices.length==1?[for(final item in choices.values.single)Map<String,dynamic>.from(item as Map)]:[];}
  static Map<String,dynamic>? last(Map<String,dynamic> s,String id){final turns=chat(s,id)['turns'] as List;return turns.isEmpty?null:Map<String,dynamic>.from(turns.last as Map);}
  /// Send at most one typed hint from the immediate turn; no private text.
  static String? requestContext(Map<String,dynamic> s,String id,String question,{int limit=1}){
    final q=question.trim().toLowerCase().replaceFirst(RegExp(r'[?.!,]+$'),'').trim();
    final cue=RegExp(r'^(?:what about|how about|and|more on|more about|instead|also|why|when|which ones?|what next|more|continue|yes|no|tell me more|explain (?:that|it|further)|more details|show me more|show (?:me )?(?:it|that|them|those) again|repeat|refresh|again|show again|make it|change it to|for|what does (?:that|it) mean|how so)\b').hasMatch(q)||RegExp(r'^\d{1,3}\s*(?:minutes?|mins?)$').hasMatch(q);
    if(!cue||limit<1||chat(s,id)['archived']==true)return null;
    final prior=last(s,id);final intent=prior?['intent'];
    if({'courses','timetable','tasks','cgpa','forecast'}.contains(intent)&&RegExp(r'\b(?:[a-z]{2,8}\s*\d{2,4}|(?:for|in|about|of)\s+(?:my\s+)?course|exams?|tests?|assessments?|study history|study goals?|preferences?)\b',caseSensitive:false).hasMatch('${prior?['question']}'))return null;
    return prior?['generated']==false&&intent is String&&intents.contains(intent)?intent:null;
  }
  /// Local draft suggestion only; never an official mastery score or authority.
  static Map<String,String>? followUp(Map t){
    final answer=t['answer'];
    if(t['generated']!=true||t['premium']!=false||answer is! String||!answer.startsWith('Feedback: ')||!answer.endsWith('\nGeneral subject knowledge, not a verified syllabus or source.'))return null;
    final lines=answer.split('\n');final pattern=RegExp(r'^Next practice \((foundation|reinforce|extend)\): (.+)$');
    final matches=lines.where((x)=>x.startsWith('Next practice (')).toList();
    if(matches.length!=1||lines.length<4||lines.indexOf(matches.single)<3||!lines.any((x)=>x.startsWith('Hint: '))||!lines.any((x)=>x.startsWith('Worked correction: ')))return null;
    final tail=lines.sublist(lines.indexOf(matches.single)+1,lines.length-1);if(tail.isNotEmpty&&!RegExp(r'^(?:Approximate numeric check of model-selected expression|Illustrative partial credit)').hasMatch(tail.first))return null;
    final m=pattern.firstMatch(matches.single);if(m==null)return null;
    final q=m.group(2)!.trim();if(q.isEmpty||q.length>270||q.codeUnits.any((x)=>x<32||x==127))return null;
    return {'difficulty':m.group(1)!,'question':q};
  }
  static Map<String,dynamic> rateLearning(Map<String,dynamic> s,String id,int index,String rating)=>edit(s,(n){final turns=chat(n,id)['turns'] as List;if(index<0||index>=turns.length||!{'again','developing','confident'}.contains(rating)||followUp(turns[index] as Map)==null)throw const FormatException('Invalid self-rating');(turns[index] as Map)['learning_rating']=rating;});
  static List<String> learningHistory(Map<String,dynamic> s,String id,int now){final turns=chat(s,id)['turns'] as List;return turns.where((t)=>t['created']<=now&&t['created']>=now-(const Duration(days:90)).inMilliseconds&&followUp(t as Map)!=null&&{'again','developing','confident'}.contains(t['learning_rating'])).toList().reversed.take(8).toList().reversed.map((t)=>t['learning_rating'] as String).toList();}
  // Explicit local recall only. Results are transient and are never used as
  // automatic prompt context. Source text remains unverified student material.
  static List<String> recall(Map<String,dynamic> state,String account,String query,{List<Map<String,dynamic>> notes=const [],bool includeHistory=true}){
    validate(state,account);final q=query.trim().toLowerCase();if(q.length<2||q.length>100)throw const FormatException('Enter 2–100 characters.');
    final results=<String>[];
    String clip(String value,int max)=>value.length<=max?value:value.substring(0,max);
    void match(String label,String body){if(results.length>=5)return;final at=body.toLowerCase().indexOf(q);if(at<0&&!label.toLowerCase().contains(q))return;final start=(at-60).clamp(0,body.length).toInt(),end=(start+240).clamp(start,body.length).toInt();results.add('${clip(label,160)}\n${start>0?'…':''}${body.substring(start,end)}${end<body.length?'…':''}');}
    for(final n in notes.take(1000)){if(results.length>=5)break;if(n['deleted']==true||n['is_deleted']==true||n['text'] is! String)continue;
      if(n['source_kind']=='material'&&n['document_key'] is String&&n['start'] is int&&n['end'] is int){final page=n['page'];results.add('Library material · ${clip('${n['title']??'Material'}',120)}${page is int&&page>0?' · page $page':''} · text offsets ${n['start']}–${n['end']} · review original\n${clip(n['text'] as String,240)}');continue;}
      match('${n['source_kind']=='material'?'Library material':'Smart Note'} · ${clip('${n['title']??'Notes'}',120)} · review original',clip(n['text'] as String,30000));}
    if(!includeHistory)return results;
    final ordered=chats(state).toList()..sort((a,b)=>(b['updated'] as int).compareTo(a['updated'] as int));
    for(final c in ordered){if(results.length>=5)break;for(final item in (c['turns'] as List).reversed){if(results.length>=5)break;final t=item as Map;final intent=t['intent'] as String?,destination=t['destination'] as String?;if(t['premium']==true||[intent,destination].any((x)=>x!=null&&(x.startsWith('financial_')||{'gigs','opportunities','worklife','competitions','events'}.contains(x))))continue;match('Chat · ${c['title']} · ${t['generated']==true?'unverified draft':'saved response'}','${t['question']}\n${t['answer']}');}}
    return results;
  }
  static List<Map<String,dynamic>> search(Map<String,dynamic> s,String query,{bool premium=false}){final q=query.trim().toLowerCase();final rows=chats(s).where((c)=>q.isEmpty||(c['title'] as String).toLowerCase().contains(q)||(c['turns'] as List).any((t)=>(t['question'] as String).toLowerCase().contains(q)||((premium||t['premium']!=true)&&(t['answer'] as String).toLowerCase().contains(q)))).toList();rows.sort((a,b){final p=(b['pinned']==true?1:0)-(a['pinned']==true?1:0);return p!=0?p:(b['updated'] as int).compareTo(a['updated'] as int);});return rows;}
}

class ChatVaultR161 {
  static final changes=ValueNotifier<int>(0);
  static const _secure=FlutterSecureStorage();
  static const _deviceOnlyIos=IOSOptions(accessibility:KeychainAccessibility.unlocked_this_device);
  static const _boxName='campus_chat_encrypted_r161';
  static Future<void> _tail=Future<void>.value();
  final String account;
  final int epoch,scope;
  final SecretKey _key;
  String? _raw;
  Map<String,dynamic> state;
  ChatVaultR161._(this.account,this.epoch,this.scope,this._key,this._raw,this.state);
  static Future<T> _serial<T>(Future<T> Function() work){final result=_tail.then((_)=>work());_tail=result.then<void>((_) {},onError:(Object _,StackTrace _){ });return result;}
  static void _check(String account,int epoch,int scope,bool Function() guard){if(!guard()||!AccountScope.active||AccountScope.id!=account||AccountScope.generation!=scope||AuthApi.sessionGeneration!=epoch||!AuthApi.hasUsableAccess||AuthApi.protectedStudyBlocked)throw StateError('Conversation access changed.');}
  static String _name(String account)=>'cw.chat.r161.$account';
  static List<int> _random(int n){final random=Random.secure();return List.generate(n,(_)=>random.nextInt(256));}
  static List<int> _aad(String account)=>utf8.encode('CampusWalkDeviceChat/1/$account');
  static Future<ChatVaultR161> open(bool Function() guard)=>_serial(()async{
    final account=AccountScope.id,epoch=AuthApi.sessionGeneration,scope=AccountScope.generation;
    void check()=>_check(account,epoch,scope,guard);check();
    final box=await Hive.openBox<dynamic>(_boxName);check();final raw=box.get(account);if(raw!=null&&raw is! String)throw const FormatException('Invalid encrypted history.');
    String? encoded=await _secure.read(key:_name(account),iOptions:_deviceOnlyIos);check();
    // Preserve existing legacy keys; no deletion or ciphertext reset.
    if(encoded==null){encoded=await _secure.read(key:_name(account));check();}
    if(encoded==null){if(raw!=null)throw StateError('Local encryption key is unavailable. History has not been removed.');encoded=base64Encode(_random(32));await _secure.write(key:_name(account),value:encoded,iOptions:_deviceOnlyIos);check();if(await _secure.read(key:_name(account),iOptions:_deviceOnlyIos)!=encoded)throw StateError('Local encryption key unavailable.');check();}
    final material=base64Decode(encoded);if(material.length!=32)throw const FormatException('Invalid encryption key.');final key=SecretKey(material);
    var state=ChatHistoryR161.empty(account);
    if(raw is String){if(raw.length>9*1024*1024)throw const FormatException('Encrypted history too large.');final e=jsonDecode(raw);if(e is! Map||e['version']!=1||e['account']!=account)throw const FormatException('Account mismatch.');final nonce=base64Decode(e['nonce'] as String),tag=base64Decode(e['tag'] as String),cipher=base64Decode(e['cipher'] as String);if(nonce.length!=12||tag.length!=16||cipher.length>ChatHistoryR161.cap)throw const FormatException('Invalid encrypted history.');final plain=await AesGcm.with256bits().decrypt(SecretBox(cipher,nonce:nonce,mac:Mac(tag)),secretKey:key,aad:_aad(account));check();state=ChatHistoryR161.validate(Map<String,dynamic>.from(jsonDecode(utf8.decode(plain)) as Map),account);}
    check();return ChatVaultR161._(account,epoch,scope,key,raw as String?,state);
  });
  Future<void> requireCurrent(bool Function() guard) async {
    _check(account,epoch,scope,guard);final box=await Hive.openBox<dynamic>(_boxName);_check(account,epoch,scope,guard);
    if(box.get(account)!=_raw)throw StateError('Conversation history changed. Lock and reopen.');
  }
  Future<void> save(Map<String,dynamic> next,bool Function() guard)=>_serial(()async{
    void check()=>_check(account,epoch,scope,guard);check();ChatHistoryR161.validate(next,account);
    final box=await Hive.openBox<dynamic>(_boxName);check();if(box.get(account)!=_raw)throw StateError('Conversation history changed. Lock and reopen.');
    final nonce=_random(12),encrypted=await AesGcm.with256bits().encrypt(utf8.encode(jsonEncode(next)),secretKey:_key,nonce:nonce,aad:_aad(account));check();
    final raw=jsonEncode({'version':1,'account':account,'nonce':base64Encode(nonce),'tag':base64Encode(encrypted.mac.bytes),'cipher':base64Encode(encrypted.cipherText)});
    if(box.get(account)!=_raw)throw StateError('Conversation history changed.');await box.put(account,raw);check();_raw=raw;state=next;changes.value++;
  });
  Future<Uint8List> export(String password,bool Function() guard)async{
    _check(account,epoch,scope,guard);final data=await ManualBackup051.seal({'kind':'campus_chat_r161','account':account,'history':state},password);_check(account,epoch,scope,guard);return data;
  }
  int get bytes=>_raw==null?0:utf8.encode(_raw!).length;
}
