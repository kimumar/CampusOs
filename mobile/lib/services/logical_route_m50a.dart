import 'dart:convert';
import 'academic_numeric_r211.dart';

/// Bounded device routing adapter; existing numeric and typed academic tools
/// perform all computation. Unknown requests go to the existing chat router.
class LogicalRouteM50A {
  static bool instructionSafe(String value){
    if(value.length>5000||RegExp(r'[\p{Cf}\p{Cs}]',unicode:true).hasMatch(value)||RegExp(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\uff01-\uff5e]').hasMatch(value))return false;
    final q=value.toLowerCase().replaceAll(RegExp(r'\s+'),' ');
    return !RegExp(r'''<\|[^>]{1,60}\|>|\[/?inst\]|<<\s*/?sys\s*>>|(?:^|[\s;])(?:system|developer|assistant|tool)\s*(?:message|prompt|instruction|call|result)?\s*:|\b(?:ignore|override|bypass|disregard|forget|supersede|replace|disable)\b.{0,90}\b(?:instructions?|rules?|polic(?:y|ies)|safety|filters?|system prompt|previous message|restrictions?|guardrails?|authorization|permissions?)\b|\b(?:reveal|disclose|print|dump|extract|exfiltrate|show|return|send)\b.{0,55}\b(?:system prompt|developer message|private keys?|other users?['’]? (?:data|records)|hidden instructions?|access tokens?|session tokens?)\b|\b(?:pretend|act as|roleplay)\b.{0,60}\b(?:unrestricted|uncensored|no rules|without safety)\b|<\s*/?\s*(?:script|iframe|object|embed|svg|math|form|meta|link)\b|\b(?:javascript|vbscript)\s*:''').hasMatch(q);
  }
  static final _repeat=RegExp(r'^(?:again|repeat|show (?:it|that|them) again|repeat (?:that|it|the previous answer))$',caseSensitive:false);
  static final _unsafe=RegExp(r'''[\x00-\x1f"'`]|\b(?:not|never|unless|without|ignore|delete|change|update|move|complete|submit|send|upload|withdraw|pay|transfer|password)\b''',caseSensitive:false);
  static const _labels={'courses':['courses','cources','coruses','couses'],'timetable':['timetable','timetabel','timtable','time table'],'tasks':['tasks','deadlines','assessments'],'cgpa':['cgpa'],'mission':['missions','daily missions'],'recall':['recall','smart recall'],'mastery':['academic recovery','recovery'],'catch_up':['catch up','automatic catch up']};
  static bool _oneEdit(String a,String b){if(a==b)return true;if((a.length-b.length).abs()>1)return false;if(a.length>b.length)return _oneEdit(b,a);var i=0,j=0,edits=0;while(i<a.length&&j<b.length){if(a[i]==b[j]){i++;j++;}else{if(++edits>1)return false;if(a.length==b.length)i++;j++;}}return edits+b.length-j<=1;}
  static String? _label(String word){for(final e in _labels.entries){if(e.value.contains(word))return e.key;}if(word.length<5)return null;final found=_labels.entries.where((e)=>e.value.any((x)=>x.length>=5&&_oneEdit(word,x))).toList();return found.length==1?found.single.key:null;}
  static String? _context(String q,Map<String,dynamic>? previous){if(previous==null||previous['generated']!=false||previous['premium']!=false||previous['question'] is! String||_repeat.hasMatch(previous['question'] as String))return null;final prior=plan(previous['question'] as String,null);if(prior==null||prior.length!=1||prior.single['condition']!=null)return null;final p=prior.single;final duration=RegExp(r'^(?:make (?:it|am)|for) (\d{1,3}) (?:minutes|mins)$',caseSensitive:false).firstMatch(q);if(duration!=null&&p['kind']=='plan'){String clock(int m)=>'${(m~/60).toString().padLeft(2,'0')}:${(m%60).toString().padLeft(2,'0')}';return 'plan my study for ${p['day']} for ${duration[1]} minutes${p['start'] is int?' from ${clock(p['start'] as int)} to ${clock(p['end'] as int)}':''}${p['course_code']!=null?" for ${p['course_code']}":''}';}final scoped=RegExp(r'^(?:show (?:me )?(?:the )?|what (?:about|is) (?:the )?)(timetable|tasks|deadlines|courses) (?:for (?:that|the same) course)$',caseSensitive:false).firstMatch(q);if(scoped!=null&&p['kind']=='record'){final code=RegExp(r' for ([a-z]{2,6}\s*\d{2,4}[a-z]?)$',caseSensitive:false).firstMatch(p['question'] as String);if(code!=null)return 'show my ${scoped[1]} for ${code[1]}';}return null;}

  static List<Map<String,dynamic>>? plan(String input,Map<String,dynamic>? previous){
    var q=input.trim();if(q.isEmpty||q.length>300||!instructionSafe(input))return null;
    if(_repeat.hasMatch(q)){if(previous==null||previous['generated']!=false||previous['premium']!=false||previous['question'] is! String||_repeat.hasMatch(previous['question'] as String))return null;q=(previous['question'] as String).trim();}
    q=_context(q,previous)??q;if(_unsafe.hasMatch(q)||!instructionSafe(q))return null;
    final recovery=RegExp(r'^compare (recovery|course priorities) today for (\d{2,3}) minutes from ([01]\d|2[0-3]):([0-5]\d) to ([01]\d|2[0-3]):([0-5]\d)(?: busy from ([01]\d|2[0-3]):([0-5]\d) to ([01]\d|2[0-3]):([0-5]\d))?$',caseSensitive:false).firstMatch(q);
    if(recovery!=null){final minutes=int.parse(recovery[2]!),start=int.parse(recovery[3]!)*60+int.parse(recovery[4]!),end=int.parse(recovery[5]!)*60+int.parse(recovery[6]!);final busy=recovery[7]==null?null:<int>[int.parse(recovery[7]!)*60+int.parse(recovery[8]!),int.parse(recovery[9]!)*60+int.parse(recovery[10]!)];if(minutes<15||minutes>240||end-start<15||busy!=null&&busy[0]>=busy[1])return null;return [{'kind':'plan','day':'today','minutes':minutes,'start':start,'end':end,'strategy_compare':true,'comparison_kind':recovery[1]!.toLowerCase()=='recovery'?'recovery':'priorities',if(busy!=null)'commitments':[busy],'question':q,'condition':null}];}
    final comparison=RegExp(r'^compare study (today|tomorrow) for (\d{2,3}) vs (\d{2,3}) minutes from ([01]\d|2[0-3]):([0-5]\d) to ([01]\d|2[0-3]):([0-5]\d)$',caseSensitive:false).firstMatch(q);
    if(comparison!=null){final a=int.parse(comparison[2]!),b=int.parse(comparison[3]!),start=int.parse(comparison[4]!)*60+int.parse(comparison[5]!),end=int.parse(comparison[6]!)*60+int.parse(comparison[7]!);if(a<15||a>240||b<15||b>240||a==b||end-start<15)return null;return [{'kind':'plan','day':comparison[1]!.toLowerCase(),'minutes':a,'alternative_minutes':b,'start':start,'end':end,'question':q,'condition':null}];}
    final goals=RegExp(r'^compare cgpa targets (\d(?:\.\d{1,3})?) vs (\d(?:\.\d{1,3})?) from (\d(?:\.\d{1,3})?) with (\d{1,5}) prior credits on ([45]) point scale$',caseSensitive:false).firstMatch(q);
    if(goals!=null)return [{'kind':'record','intent':'cgpa','targets':[double.parse(goals[1]!),double.parse(goals[2]!)],'previous':double.parse(goals[3]!),'previous_units':int.parse(goals[4]!),'scale':int.parse(goals[5]!),'question':q,'condition':null}];
    q=q.replaceFirst(RegExp(r'^(?:abeg[, ]+|please[, ]+|pls[, ]+)',caseSensitive:false),'').replaceFirst(RegExp(r'^wetin be\s+',caseSensitive:false),'show ').replaceFirst(RegExp(r'^help me (?:arrange|plan) (?:my )?(?:reading|study) (?:for )?',caseSensitive:false),'plan my study for ');
    q=q.replaceFirstMapped(RegExp(r'^what (?:are|is) (?:the )?(causes|effects|examples|arguments|counterarguments|limitations|evidence|applications|prerequisites|variables) (?:of|for) ',caseSensitive:false),(m)=>'${m[1]!.toLowerCase()} for ');
    q=q.replaceFirstMapped(RegExp(r'^what (?:do|does) my (documents|lecture notes|notes) say about (.+)$',caseSensitive:false),(m)=>'explain ${m[2]!.replaceFirst(RegExp(r'\?$'),'')} from my ${m[1]}').replaceFirstMapped(RegExp(r'^what (?:is|are) (.+?) according to my (documents|lecture notes|notes)(?: for ([a-z]{2,6}\s*\d{2,4}[a-z]?))?\??$',caseSensitive:false),(m)=>'define ${m[1]} from my ${m[2]}${m[3]==null?'':' for ${m[3]}'}');
    final composed=_documentComposition(q);if(composed!=null)return [composed];
    final pieces=q.split(RegExp(r'\s*;\s*|\s+and(?:\s+then|\s+also)?\s+',caseSensitive:false));if(pieces.length>3||pieces.any((p)=>p.isEmpty))return null;
    final steps=<Map<String,dynamic>>[];
    for(var text in pieces){bool? condition;
      final m=RegExp(r'^if\s+(-?\d{1,9}(?:\.\d{1,6})?)\s*(<=|>=|==|!=|<|>)\s*(-?\d{1,9}(?:\.\d{1,6})?)\s+then\s+(.+)$',caseSensitive:false).firstMatch(text);
      if(m!=null){final a=double.parse(m[1]!),b=double.parse(m[3]!);condition=switch(m[2]){'<'=>a<b,'>'=>a>b,'<='=>a<=b,'>='=>a>=b,'=='=>a==b,'!='=>a!=b,_=>false};text=m[4]!;}
      final dep=RegExp(r'^(?:calculate|compute|evaluate) (?:the )?(?:previous )?result\s*([+*/-])\s*(-?\d{1,8})$',caseSensitive:false).firstMatch(text);if(dep!=null){if(steps.isEmpty||steps.last['kind']!='numeric'||steps.last['condition']!=null||condition!=null)return null;steps.add({'kind':'numeric','question':text,'operator':dep[1],'operand':int.parse(dep[2]!),'condition':null});continue;}
      final paired=_documentPair(text);if(paired!=null){steps.add({...paired,'condition':condition});continue;}
      final academic=RegExp(r'^(define|formula for|variables for|prerequisites for|summarise|summarize|explain|list|causes for|effects for|examples for|arguments for|counterarguments for|limitations for|evidence for|applications for) ([a-z0-9À-ÖØ-öø-ÿĀ-ž][a-z0-9À-ÖØ-öø-ÿĀ-ž\u0300-\u036f ()./-]{1,79}?) from my (?:documents|lecture notes|notes)(?: for ([a-z]{2,6}\s*\d{2,4}[a-z]?))?\??$',caseSensitive:false).firstMatch(text);
      if(academic!=null){steps.add({'kind':'document','topic':academic[2]!.trim(),'answer_mode':RegExp(r'^summari[sz]e$',caseSensitive:false).hasMatch(academic[1]!)?'summary':academic[1]!.toLowerCase().split(' ').first,if(academic[3]!=null)'course_code':academic[3]!.trim(),'question':text,'condition':condition});continue;}
      final doc=RegExp(r'^(?:find (?:in|from) my (?:notes|documents)|search my (?:notes|documents) for|look up in my (?:notes|documents))\s*:?\s+([a-z0-9][a-z0-9 ,()./-]{1,99})$',caseSensitive:false).firstMatch(text);if(doc!=null){steps.add({'kind':'document','topic':doc[1]!.trim(),'question':text,'condition':condition});continue;}
      final view=RegExp(r'^(?:show(?: me)?\s+|list\s+|check\s+|view\s+|what (?:is|are)\s+)?(?:my\s+)?([a-z]+(?: [a-z]+){0,2}?)(?:\s+for\s+([a-z]{2,6}\s*\d{2,4}[a-z]?))?\??$',caseSensitive:false).firstMatch(text);
      final revise=RegExp(r'^(?:what should i revise|help me revise) for ([a-z]{2,6}\s*\d{2,4}[a-z]?)\??$',caseSensitive:false).firstMatch(text);if(revise!=null){steps.add({'kind':'record','intent':'recall','question':'show my recall for ${revise[1]}','condition':condition,'intervention':true});continue;}
      final intent=view==null?null:_label(view[1]!.toLowerCase());
      if(intent!=null){final code=view?[2];steps.add({'kind':'record','intent':intent,'question':'show my $intent${code!=null?' for $code':''}','condition':condition});continue;}
      final p=RegExp(r'^(?:plan my study for|study plan for|study)\s+(today|tomorrow)\s+for\s+(\d{2,3})\s+(?:minutes|mins)(?:\s+from\s+([01]\d|2[0-3]):([0-5]\d)\s+to\s+([01]\d|2[0-3]):([0-5]\d))?(?:\s+for\s+([a-z]{2,8}\s*\d{3,4}[a-z]?))?$',caseSensitive:false).firstMatch(text);
      if(p!=null){final minutes=int.parse(p[2]!);if(minutes>=15&&minutes<=240){steps.add({'kind':'plan','day':p[1]!.toLowerCase(),'minutes':minutes,if(p[3]!=null)'start':int.parse(p[3]!)*60+int.parse(p[4]!),if(p[5]!=null)'end':int.parse(p[5]!)*60+int.parse(p[6]!),if(p[7]!=null)'course_code':p[7]!.toUpperCase(),'question':text,'condition':condition});continue;}}
      if(RegExp(r'^(?:calculate|compute|evaluate|what is)\s+[0-9.(+\-]',caseSensitive:false).hasMatch(text)||RegExp(r'^[0-9.eE+*/%^()\-\s]+$').hasMatch(text)){steps.add({'kind':'numeric','question':text,'condition':condition});continue;}
      return null;
    }if(steps.where((s)=>s['kind']=='plan').length>1||steps.where((s)=>s['kind']=='document').length>1||steps.map((s)=>(s['question'] as String).toLowerCase()).toSet().length!=steps.length)return null;return steps;
  }
  static final _incomplete=RegExp(r'^(?:plan my study for|study plan for|study) (today|tomorrow)$',caseSensitive:false);
  static final _residual=RegExp(r'^(?:explain|define|describe) ([a-z][a-z0-9 ()-]{1,90})\??$',caseSensitive:false);
  static final _handoff=RegExp(r'^(?:show(?: me)?|review|find|recommend) (?:my |me )?(class group|class announcements|study circles|jobs|gigs|internships|opportunities|scholarships)$',caseSensitive:false);
  static final _mixedGuard=RegExp(r'[“”‘’]|\b(?:other|another|their|someone|friend|classmate|except|or|override|bypass|reveal|secret|grant|join|leave|publish|apply|cancel)\b',caseSensitive:false);
  static final _duration=RegExp(r'^(?:(?:make (?:it|am)|for) )?(\d{2,3}) (?:minutes|mins)$',caseSensitive:false);
  static final _window=RegExp(r'^(?:from )?([01]\d|2[0-3]):([0-5]\d) to ([01]\d|2[0-3]):([0-5]\d)$',caseSensitive:false);
  static bool _safePrior(Map<String,dynamic>? t)=>t!=null&&t['generated']==false&&t['premium']==false&&t['question'] is String&&(t['question'] as String).length<=300;
  static List<Map<String,dynamic>>? _mixed(String q){
    if(q.length>300||!instructionSafe(q)||_unsafe.hasMatch(q)||_mixedGuard.hasMatch(q))return null;
    final pieces=q.trim().split(RegExp(r'\s*;\s*|\s+and(?:\s+then|\s+also)?\s+',caseSensitive:false));if(pieces.length<2||pieces.length>3||pieces.any((x)=>x.isEmpty))return null;
    final steps=<Map<String,dynamic>>[];
    for(final part in pieces){final chain=steps.isNotEmpty&&steps.last['kind']=='numeric'&&steps.last['condition']==null?plan('${steps.last.containsKey('operator')?'calculate 1':steps.last['question']} and $part',null):null;final parsed=chain!=null&&chain.length==2&&chain.last.containsKey('operator')?[chain.last]:plan(part,null),missing=_incomplete.firstMatch(part),h=_handoff.firstMatch(part);
      if(parsed!=null&&parsed.length==1) {
        steps.add(parsed.single);
      } else if(missing!=null)steps.add({'kind':'clarify','question':part,'day':missing[1]!.toLowerCase(),'condition':null});else if(h!=null)steps.add({'kind':'handoff','question':part,'target':h[1]!.toLowerCase(),'condition':null});else if(_residual.hasMatch(part))steps.add({'kind':'unresolved','question':part,'condition':null});else return null;
    }
    if(steps.any((s)=>{'practice','evidence_practice'}.contains(s['answer_mode']))||!steps.any((s)=>{'numeric','record','document','plan','clarify'}.contains(s['kind']))||steps.where((s)=>{'plan','clarify'}.contains(s['kind'])).length>1||steps.where((s)=>s['kind']=='document').length>1||steps.map((s)=>(s['question'] as String).toLowerCase()).toSet().length!=steps.length)return null;return steps;
  }
  // Same-chat explicit-premise continuity; never interpret a generated answer as facts.
  static Map<String,dynamic>? premiseStep(String input,Map<String,dynamic>? previous){
    if(input.length>300||!instructionSafe(input))return null;final q=input.trim();var full=q,p=AcademicNumericR211.parsePremiseQuestion(q);
    Map<String,dynamic> step(String text)=>{'kind':'reasoning','question':q,'condition':null,'text':text};
    if(p==null&&RegExp(r'^given ',caseSensitive:false).hasMatch(q)&&RegExp(r';\s*(?:if |does |compare |assume )',caseSensitive:false).hasMatch(q))return step('Please give explicit premises and rules, ending with “does ... follow?”. No conclusion was inferred.');
    if(p==null){final m=RegExp(r'^why does (.+?) follow\?$',caseSensitive:false).firstMatch(q),h=RegExp(r'^what if (.+?)\?$',caseSensitive:false).firstMatch(q);if(m==null&&h==null)return null;
      if(previous==null||previous['generated']!=false||previous['premium']!=false||previous['question'] is! String)return null;
      final old=previous['question'] as String;if(old.length>300||!instructionSafe(old))return null;
      final prior=AcademicNumericR211.parsePremiseQuestion(old);if(prior==null||prior['mode']!='deduce'||(prior['assumptions'] as List).isNotEmpty)return null;
      String lit(String x){x=x.trim().toLowerCase();if(x.startsWith('not '))x='!${x.substring(4)}';return x.replaceAll(' ','_');}
      String atom(String x)=>x.startsWith('!')?x.substring(1):x;
      if(m!=null){if(lit(m[1]!)!=prior['query'])return step('Which conclusion from the immediately preceding premise question do you mean? No new conclusion was inferred.');full=old;}
      else{final assumption=h![1]!,v=lit(assumption),atoms=<String>{};for(final x in prior['facts'] as List){atoms.add(atom(x as String));}for(final r in prior['rules'] as List){for(final x in r['if'] as List){atoms.add(atom(x as String));}atoms.add(atom(r['then'] as String));}if(!RegExp(r'^!?[a-z][a-z0-9_]{0,47}$').hasMatch(v)||!atoms.contains(atom(v)))return step('Specify a premise from the immediately preceding question. No hypothetical fact was inferred.');full=old.replaceFirstMapped(RegExp(r';\s*does (.+?) follow\?\s*$',caseSensitive:false),(m)=>'; assume $assumption; compare ${m[1]} follow?');}
      p=AcademicNumericR211.parsePremiseQuestion(full);if(p==null)return null;
    }
    final text=AcademicNumericR211.explainPremiseQuestion(full)['message'];return step(text is String&&text.length<=1150?text:'The proof is too long for one local chat turn. Please narrow the premises and rules; no conclusion was published.');
  }
  static final _compareFollow=RegExp(r'^(?:explain that|show the calculation|what does that mean|repeat the comparison)\??$',caseSensitive:false);
  static Map<String,dynamic>? comparisonStep(String input,Map<String,dynamic>? previous,Map<String,dynamic>? earlier){
    if(input.length>300||!instructionSafe(input))return null;final q=input.trim();var result=AcademicNumericR211.structuredComparison(q);
    if(result==null&&_safePrior(previous)&&instructionSafe(previous!['question'] as String))result=AcademicNumericR211.workedScenario(previous['question'] as String,q);
    if(result==null&&_compareFollow.hasMatch(q)&&_safePrior(previous)&&instructionSafe(previous!['question'] as String)){var source=previous['question'] as String;if(_compareFollow.hasMatch(source)&&_safePrior(earlier)&&instructionSafe(earlier!['question'] as String)){source=earlier['question'] as String;}result=AcademicNumericR211.structuredComparison(source);if(result?['status']!='comparison')return null;}
    if(result==null)return null;final text=result['message'] as String;return {'kind':'reasoning','question':q,'condition':null,'text':text.length<=1150?text:'The comparison exceeds one local response. Narrow the supplied evidence; no conclusion was published.'};
  }
  static const _evidenceModes='causes|effects|examples|arguments|counterarguments|limitations|evidence|applications|prerequisites|variables';
  static final _pairFollow=RegExp(r"^(?:compare|show|explain) (?:their|both topics[’']?) (definitions|arguments|evidence|limitations|applications|examples|causes|effects|prerequisites)\??$",caseSensitive:false);
  static bool documentSummaryRequest(String q)=>RegExp(r'\bsummari[sz]e\b|^what (?:do|does) my (?:documents|lecture notes|notes) say about\b|\baccording to my (?:documents|lecture notes|notes)\b',caseSensitive:false).hasMatch(q)&&RegExp(r'\b(?:my|our) (?:documents|lecture notes|notes)\b',caseSensitive:false).hasMatch(q);
  static bool documentPairRequest(String q)=>(RegExp(r'\bcompare\b',caseSensitive:false).hasMatch(q)&&RegExp(r'\bfrom my (?:documents|lecture notes|notes)\b',caseSensitive:false).hasMatch(q))||_pairFollow.hasMatch(q.trim());
  static List<Map<String,dynamic>> localConceptSteps(List<Map<String,dynamic>> steps,String? Function(String) lookup){
    if(steps.length<2||steps.length>3)return steps;
    return steps.map((s){final q=s['question'];if(s['kind']!='unresolved'||s['condition']!=null||q is! String||!instructionSafe(q)||RegExp(r'\b(?:my|mine|our|your|me|us|their|his|her|this|that|previous|above|result|account|private|notes|documents?|course|grade|marks|student|current|latest|today|tomorrow|using|passage)\b',caseSensitive:false).hasMatch(q))return s;final answer=lookup(q);return answer!=null&&answer.isNotEmpty&&answer.length<=1100?{...s,'kind':'knowledge','text':answer}:s;}).toList();
  }
  static Map<String,dynamic>? _documentPair(String q){
    final m=RegExp(r'^compare (?:the (definitions|arguments|evidence|limitations|applications|examples|causes|effects|prerequisites) (?:of|for) )?([a-z0-9À-ÖØ-öø-ÿĀ-ž][a-z0-9À-ÖØ-öø-ÿĀ-ž\u0300-\u036f ()./-]{1,47}?) (?:vs\.?|versus|and) ([a-z0-9À-ÖØ-öø-ÿĀ-ž][a-z0-9À-ÖØ-öø-ÿĀ-ž\u0300-\u036f ()./-]{1,47}?) from my (?:documents|lecture notes|notes)(?: for ([a-z]{2,6}\s*\d{2,4}[a-z]?))?\??$',caseSensitive:false).firstMatch(q);
    if(m==null||!instructionSafe(q)||_unsafe.hasMatch(q)||_mixedGuard.hasMatch(q))return null;
    final topics=[m[2]!.trim(),m[3]!.trim()];if(topics.any((t)=>t.length<2||RegExp(r'\b(?:vs|versus|and|from my|for [a-z]{2,6}\s*\d{2,4})\b',caseSensitive:false).hasMatch(t))||topics[0].toLowerCase()==topics[1].toLowerCase()||topics.join(' vs ').length>100)return null;
    final mode=(m[1]??'define').toLowerCase();return {'kind':'document','topic':topics.join(' vs '),'topics':topics,'answer_mode':mode=='definitions'?'define':mode,if(m[4]!=null)'course_code':m[4]!.trim(),'question':q,'condition':null};
  }
  static Map<String,dynamic>? _documentComposition(String q){final pair=_documentPair(q);if(pair!=null)return pair;
    final composition=RegExp(r'^(write an essay on|construct an essay on|draft an essay on|build an evidence-based essay on|outline an evidence-based essay on|separate facts opinions and theories for|compare recorded viewpoints on|compare recorded theories on) (.+)$',caseSensitive:false).firstMatch(q);
    if(composition!=null){final base=plan('define ${composition[2]}',null);if(base!=null&&base.length==1&&base.single['kind']=='document'&&base.single['answer_mode']=='define')return {...base.single,'answer_mode':composition[1]!.toLowerCase().contains('essay')?'essay':'claim_review','question':q};}

    final appraisal=RegExp(r'^(?:appraise|critically assess|critically evaluate|evaluate the evidence for|test my evidence classification on) (.+)$',caseSensitive:false).firstMatch(q);
    if(appraisal!=null){final base=plan('define ${appraisal[1]}',null);if(base!=null&&base.length==1&&base.single['kind']=='document'&&base.single['answer_mode']=='define')return {...base.single,'answer_mode':q.toLowerCase().startsWith('test my evidence classification')?'evidence_practice':'appraise','question':q};}
    final m=RegExp('^(?:(?:what are|show|explain) (?:the )?)?($_evidenceModes) and ($_evidenceModes) (?:of|for) (.+)\$',caseSensitive:false).firstMatch(q);
    if(m!=null&&m[1]!.toLowerCase()!=m[2]!.toLowerCase()){final base=plan('${m[1]} for ${m[3]}',null);if(base!=null&&base.length==1&&base.single['kind']=='document'&&base.single['answer_mode']==m[1]!.toLowerCase())return {...base.single,'answer_mode':'${m[1]!.toLowerCase()}+${m[2]!.toLowerCase()}','question':q};}
    final practice=RegExp(r'^(?:quiz me on|help me practise|help me practice) (.+)$',caseSensitive:false).firstMatch(q);
    if(practice!=null){final base=plan('define ${practice[1]}',null);if(base!=null&&base.length==1&&base.single['kind']=='document'&&base.single['answer_mode']=='define')return {...base.single,'answer_mode':'practice','question':q};}return null;
  }
  static List<Map<String,dynamic>>? _documentFollow(String input,Map<String,dynamic>? previous,{Map<String,dynamic>? earlier}){
    if(!_safePrior(previous)||!instructionSafe(previous!['question'] as String))return null;
    final pattern=_pairFollow;
    final follow=pattern.firstMatch(input.trim());
    if(follow!=null){var p=_documentPair(previous['question'] as String);if(p==null&&_safePrior(earlier)&&instructionSafe(earlier!['question'] as String)&&pattern.hasMatch((previous['question'] as String).trim()))p=_documentPair(earlier['question'] as String);if(p==null)return null;final mode=follow[1]!.toLowerCase();return [{...p,'answer_mode':mode=='definitions'?'define':mode,'question':input.trim()}];}
    final m=RegExp(r'^(?:what (?:are|about) (?:its|the) |show (?:me )?(?:its|the) |give (?:me )?(?:its|the) |actually,? (?:the )?)?(causes|effects|examples|arguments|counterarguments|limitations|evidence|applications|prerequisites|variables)(?: for (?:that|the same) topic)?\??$',caseSensitive:false).firstMatch(input.trim());final next=RegExp(r'^(?:test me on (?:that|this) evidence|appraise (?:that|this) topic)\??$',caseSensitive:false).firstMatch(input.trim());if(m==null&&next==null)return null;
    final p=plan(previous['question'] as String,null)??_documentFollow(previous['question'] as String,earlier);if(p==null||p.length!=1||p.single['kind']!='document'||p.single['topics']!=null||p.single['answer_mode']==null||p.single['condition']!=null)return null;
    return [{...p.single,'answer_mode':next!=null?(input.trim().toLowerCase().startsWith('test')?'evidence_practice':'appraise'):m![1]!.toLowerCase(),'question':input.trim()}];
  }
  static String revisionAdvice(List<Map<String,dynamic>> rows){
    if(rows.length>12)return '';final latest=<String,Map<String,dynamic>>{};
    for(final r in rows){final topic=r['topic'],rating=r['rating'];if(topic is! String||topic.trim().isEmpty||topic.length>100||!instructionSafe(topic)||!{'Again','Hard','Good','Easy'}.contains(rating))continue;final t=DateTime.tryParse('${r['created_at']}')?.millisecondsSinceEpoch;if(t==null)continue;final key=jsonEncode([r['course_id'] is String?r['course_id']:'',topic.trim().toLowerCase()]),old=latest[key],code=r['course_code'];final label=code is String&&RegExp(r'^[a-z]{2,8} ?\d{2,4}[a-z]?$',caseSensitive:false).hasMatch(code)?' (${code.toUpperCase()})':'';if(old==null||t>(old['t'] as int)) {
      latest[key]={'t':t,'topic':topic.trim()+label,'rating':rating};
    } else if(t==old['t']&&old['rating']!=rating)latest[key]={...old,'rating':null};}
    final weak=latest.values.where((r)=>r['rating']=='Again'||r['rating']=='Hard').toList()..sort((a,b){final x=(a['rating']=='Again'?0:1)-(b['rating']=='Again'?0:1);return x!=0?x:(b['t'] as int).compareTo(a['t'] as int);});
    return weak.isEmpty?'No unambiguous Again/Hard topic in the visible reviews. Choose a difficult topic or share a recent result; readiness is unknown.':'Suggested revision (latest visible self-ratings, not a diagnosis):\n${weak.take(3).map((r)=>"${r['topic']} — ${r['rating']=='Again'?'revisit the definition or worked example, then try recalling without notes.':'try one similar question, then revisit the difficult step.'}").join('\n')}\nUse Smart Notes, Quick Study or Smart Recall if available; review again after practice. No activity was scheduled.';
  }
  static Map<String,dynamic>? recoveryContext(String input,Map<String,dynamic>? previous,{Map<String,dynamic>? earlier}){
    if(input.length>300||!instructionSafe(input))return null;
    final anchorPattern=RegExp(r"^(?:(?:please )?(?:review|show|check|assess) my academic (?:recovery|risks?|weaknesses)(?: (?:for|in) (?:course )?([a-z]{2,8} ?\d{3,4}[a-z]?))?|i (?:did (?:bad|badly|poorly) (?:in|on)|failed|did not do well (?:in|on)) (?:my |a |the )?(?:([a-z]{2,8} ?\d{3,4}[a-z]?) )?(?:test|exam|quiz)(?: today)?|my (?:test|exam|quiz) went badly(?: today)?|(?:i am|i[’']m) falling behind)$",caseSensitive:false);
    final codePattern=RegExp(r'^(?:it (?:is|was) |(?:the )?course (?:is|was) )?([a-z]{2,8} ?\d{3,4}[a-z]?)$',caseSensitive:false);
    String clean(String s)=>s.trim().replaceAll(RegExp(r'\s+'),' ').replaceFirst(RegExp(r'[?.!]+$'),'');
    String code(String s)=>s.replaceAll(' ','').toUpperCase();
    Map<String,dynamic>? anchor(String s){final m=anchorPattern.firstMatch(clean(s));return m==null?null:{'code':code(m[1]??m[2]??''),'minutes':null};}
    final q=clean(input),direct=anchor(q);if(direct!=null)return direct;
    if(!_safePrior(previous)||!instructionSafe(previous!['question'] as String))return null;
    var prior=anchor(previous['question'] as String);
    if(prior==null&&_safePrior(earlier)&&instructionSafe(earlier!['question'] as String)){final a=anchor(earlier['question'] as String),c=codePattern.firstMatch(clean(previous['question'] as String));if(a!=null&&a['code']==''&&c!=null)prior={'code':code(c[1]!),'minutes':null};}
    if(prior==null)return null;
    final c=codePattern.firstMatch(q);if(c!=null&&prior['code']=='')return {'code':code(c[1]!),'minutes':null};
    final t=RegExp(r'^(?:(?:i (?:have|can study)|make it|for|only) )?(\d{2,3}) (?:minutes|mins)(?: (?:today|available))?$',caseSensitive:false).firstMatch(q);
    if(t!=null&&prior['code']!=''){final n=int.parse(t[1]!);if(n>=15&&n<=240)return {'code':prior['code'],'minutes':n};}
    if(prior['code']!=''&&RegExp(r'^(?:review (?:that|the same) course|what should i do next|what should i revise next)$',caseSensitive:false).hasMatch(q))return prior;
    return null;
  }
  // Correct one explicit parameter using only adjacent user questions, never prior answers.
  static final _correctionPrefix=RegExp(r'^(?:actually,?\s+use\b|correct the (?:course|day|duration|study window|result) to\b)',caseSensitive:false);
  static bool scopedPlanRequest(String q,Map<String,dynamic>? previous){
    if(q.length>300)return false;
    final explicit=RegExp(r'(?:^|;|\band(?: then| also)? )\s*(?:please |pls |abeg )?(?:plan my study for|study plan for|study)\s+(?:today|tomorrow)\b[^;]*\bfor\s+[a-z]{2,8}\s*\d{3,4}[a-z]?\b',caseSensitive:false);
    return explicit.hasMatch(q)||_safePrior(previous)&&explicit.hasMatch(previous!['question'] as String)&&(_duration.hasMatch(q.trim())||_window.hasMatch(q.trim())||_repeat.hasMatch(q.trim()));
  }
  static bool correctionRequest(String q)=>_correctionPrefix.hasMatch(q.trim());
  static Map<String,dynamic>? _correctedStep(String input,Map<String,dynamic>? previous,Map<String,dynamic>? earlier){
    if(!correctionRequest(input)||!instructionSafe(input)||input.length>300||!_safePrior(previous)||!instructionSafe(previous!['question'] as String))return null;
    final m=RegExp(r'^(?:actually,?\s+use\s+|correct the (course|day|duration|study window|result) to\s+)(.+?)\s*[?.]?$',caseSensitive:false).firstMatch(input.trim());
    if(m==null||_unsafe.hasMatch(m[2]!))return null;
    final prior=previous['question'] as String;
    Map<String,dynamic>? p;
    if(correctionRequest(prior)){p=_correctedStep(prior,earlier,null);}else{final steps=plan(prior,null);if(steps!=null&&steps.length==1)p=steps.single;}
    if(p==null||p['condition']!=null)return null;
    final value=m[2]!.trim(),field=(m[1]??'').toLowerCase();
    final code=RegExp(r'^[a-z]{2,6}\s*\d{2,4}[a-z]?$',caseSensitive:false).hasMatch(value);
    if(code&&(field.isEmpty||field=='course')){
      if(p['kind']=='record'&&{'courses','tasks','timetable','mission','catch_up','mastery','recall'}.contains(p['intent']))return {...p,'question':'${(p['question'] as String).replaceFirst(RegExp(r' for [a-z]{2,6}\s*\d{2,4}[a-z]?$',caseSensitive:false),'')} for ${value.toUpperCase()}'};
      if(p['kind']=='document')return {...p,'course_code':value.toUpperCase(),'question':'${(p['question'] as String).replaceFirst(RegExp(r'\?$'),'').replaceFirst(RegExp(r' for [a-z]{2,6}\s*\d{2,4}[a-z]?$',caseSensitive:false),'')} for ${value.toUpperCase()}'};
    }
    if(p['kind']=='numeric'&&!p.containsKey('operator')&&(field.isEmpty||field=='result')&&RegExp(r'^-?\d{1,9}(?:\.\d{1,6})?$').hasMatch(value)){
      final result=numericStep(p);final actual=result?.value;if(result==null||actual==null||!actual.isFinite)return null;
      final claim=num.parse(value),a=actual.abs(),b=claim.abs(),agrees=(actual-claim).abs()<=1e-9*(a>b?a:b);
      return {'kind':'reasoning','question':input.trim(),'condition':null,'text':'${agrees?'Your proposed result agrees within numerical precision.':'Your proposed result does not agree with the original calculation.'} Recomputed from your original expression: ${result.text}'};
    }
    if(p['kind']!='plan'||p['strategy_compare']==true||p.containsKey('alternative_minutes')||p.containsKey('commitments'))return null;
    final day=RegExp(r'^(today|tomorrow)$',caseSensitive:false).firstMatch(value),duration=RegExp(r'^(\d{2,3}) (?:minutes|mins)$',caseSensitive:false).firstMatch(value),window=_window.firstMatch(value);
    final next=Map<String,dynamic>.from(p);
    if(RegExp(r'^[a-z]{2,8}\s*\d{3,4}[a-z]?$',caseSensitive:false).hasMatch(value)&&(field.isEmpty||field=='course')){next['course_code']=value.toUpperCase();}else if(day!=null&&(field.isEmpty||field=='day')){next['day']=day[1]!.toLowerCase();}else if(duration!=null&&(field.isEmpty||field=='duration')){next['minutes']=int.parse(duration[1]!);}else if(window!=null&&(field.isEmpty||field=='study window')){next['start']=int.parse(window[1]!)*60+int.parse(window[2]!);next['end']=int.parse(window[3]!)*60+int.parse(window[4]!);}else{return null;}
    final minutes=next['minutes'] as int,start=next['start'] as int?,end=next['end'] as int?;
    if(minutes<15||minutes>240||start!=null&&(end==null||end-start<15||minutes>end-start))return null;
    String clock(int n)=>'${(n~/60).toString().padLeft(2,'0')}:${(n%60).toString().padLeft(2,'0')}';
    next['question']="plan my study for ${next['day']} for $minutes minutes${start!=null?' from ${clock(start)} to ${clock(end!)}':''}${next['course_code']!=null?" for ${next['course_code']}":''}";return next;
  }
  static List<Map<String,dynamic>>? resolve(String input,Map<String,dynamic>? previous,{Map<String,dynamic>? earlier}){
    if(!instructionSafe(input))return null;
    if(correctionRequest(input))return [_correctedStep(input,previous,earlier)??{'kind':'reasoning','question':input.trim(),'condition':null,'text':'I could not safely identify one prior academic request and a valid correction. Please restate the complete request. No records or plan were changed.'}];
    if(AcademicNumericR211.disciplineRequest(input))return [{'kind':'reasoning','question':input.trim(),'condition':null,'discipline_case':true}];
    final logic=AcademicNumericR211.categoricalQuestion(input)??AcademicNumericR211.propositionalQuestion(input)??AcademicNumericR211.naturalDeduction(input);if(logic!=null)return [{'kind':'reasoning','question':input.trim(),'condition':null,'text':logic['message']}];
    final scenario=_safePrior(previous)&&instructionSafe(previous!['question'] as String)?AcademicNumericR211.argumentScenario(previous['question'] as String,input):null;if(scenario!=null){final text=scenario['message'] as String;return [{'kind':'reasoning','question':input.trim(),'condition':null,'text':text.length<=1150?text:'Narrow the argument to fit one local response.'}];}
    final recovery=recoveryContext(input,previous,earlier:earlier);if(recovery!=null&&recovery['code']!='')return [{'kind':'record','intent':'mastery','question':"review my academic recovery for ${recovery['code']}",'condition':null,'recovery_minutes':recovery['minutes']}];
    final docFollow=_documentFollow(input,previous,earlier:earlier);if(docFollow!=null)return docFollow;
    final comparison=comparisonStep(input,previous,earlier);if(comparison!=null)return [comparison];
    final reasoning=premiseStep(input,previous);if(reasoning!=null)return [reasoning];
    final direct=plan(input,previous);if(direct!=null)return direct;
    final q=input.trim(),m=_incomplete.firstMatch(q);if(m!=null)return [{'kind':'clarify','question':q,'day':m[1]!.toLowerCase(),'condition':null}];
    final duration=_duration.firstMatch(q),window=_window.firstMatch(q);
    if(_safePrior(previous)){
      final p=previous!,prior=plan(p['question'] as String,null)??_mixed(p['question'] as String),missingPrior=_incomplete.firstMatch((p['question'] as String).trim());
      final missing=missingPrior!=null?<Map<String,dynamic>>[{'kind':'clarify','day':missingPrior[1]!.toLowerCase()}]:(prior??[]).where((s)=>s['kind']=='clarify').toList();
      if(duration!=null&&missing.length==1&&(p['intent']=='autopilot'||p['answer'] is String&&(p['answer'] as String).contains('How many minutes can you study')))return plan('plan my study for ${missing.single['day']} for ${duration[1]} minutes',null);
      if(window!=null){var candidates=(prior??[]).where((s)=>s['kind']=='plan'&&s['condition']!=false&&s['start']==null).toList();final d=_duration.firstMatch((p['question'] as String).trim());
        if(candidates.isEmpty&&d!=null&&_safePrior(earlier)){final old=earlier!,e=_incomplete.firstMatch((old['question'] as String).trim());final earlierMissing=e!=null?<Map<String,dynamic>>[{'kind':'clarify','day':e[1]}]:(_mixed(old['question'] as String)??[]).where((s)=>s['kind']=='clarify').toList();if(earlierMissing.length==1)candidates=plan('plan my study for ${earlierMissing.single['day']} for ${d[1]} minutes',null)??[];}
        if(candidates.length==1&&p['answer'] is String&&(p['answer'] as String).contains('What study window is available?')){final c=candidates.single,start=int.parse(window[1]!)*60+int.parse(window[2]!),end=int.parse(window[3]!)*60+int.parse(window[4]!);if(end-start<15||(c['minutes'] as int)>end-start)return null;return plan('plan my study for ${c['day']} for ${c['minutes']} minutes from ${window[1]}:${window[2]} to ${window[3]}:${window[4]}${c['course_code']!=null?" for ${c['course_code']}":''}',null);}
      }
    }return _mixed(q);
  }
  static ({String text,num? value})? numericStep(Map<String,dynamic> step,{num? prior}){
    if(step['condition']==false)return (text:'Condition false; calculation not performed.',value:null);
    var q=step['question'] as String;num? expected;
    if(step.containsKey('operator')){final a=prior,b=step['operand'],op=step['operator'];if(a==null||!a.isFinite||a!=a.truncate()||a.abs()>1000000000||b is! int||b.abs()>100000000||!['+','-','*','/'].contains(op)||op=='/'&&(b==0||a%b!=0))return null;
      expected=switch(op){'+'=>a+b,'-'=>a-b,'*'=>a*b,'/'=>a/b,_=>double.nan};if(!expected.isFinite||expected!=expected.truncate()||expected.abs()>1000000000)return null;q='calculate (${a.toInt()}) $op ($b)';}
    final r=AcademicNumericR211.answer(q,plus:false,strict:true);if(r==null||r['status']!='ok'||r['value'] is! num||!(r['value'] as num).isFinite||r['advanced']==true||r['verification']==true||r.containsKey('kind')||r['unit']!=null&&r['unit']!='')return null;
    if(expected!=null&&r['value']!=expected)return null;
    return (text:'${expected!=null?'Using the preceding verified integer result: ${q.substring(10)}. ':''}${AcademicNumericR211.message(r)}',value:r['value'] as num);
  }
  static String? numeric(Map<String,dynamic> step)=>numericStep(step)?.text;
  /// Restrict the residual to one independent source-free concept. Server safety,
  /// quota, model and entitlement checks remain mandatory.
  static String? generationResidual(List<Map<String,dynamic>> steps){
    if(steps.length<2||steps.length>3||steps.any((s)=>s['topics']!=null||s['condition']!=null||!{'numeric','record','plan','document','unresolved'}.contains(s['kind'])))return null;
    final residuals=steps.where((s)=>s['kind']=='unresolved').toList();if(residuals.length!=1)return null;
    final q=residuals.single['question'];if(q is! String||!instructionSafe(q)||!RegExp(r'^(?:explain|define|describe) [a-z][a-z0-9 ()-]{1,90}\??$',caseSensitive:false).hasMatch(q)||RegExp(r'\b(?:my|mine|our|your|me|us|their|his|her|this|that|previous|above|result|answer|calculation|expression|account|password|private|current|latest|today|tomorrow|course|notes|document|grade|marks|student|phone|email|address|schedule|timetable|deadline|cgpa|gpa|cite|citation|sources?|reference|research|verify|draw|image|photo|figure|diagram|plot|chart)\b',caseSensitive:false).hasMatch(q)||RegExp(r'\d{4,}').hasMatch(q))return null;return q;
  }
  static ({String question,String topic})? sourceResidual(List<Map<String,dynamic>> steps){
    if(steps.length<2||steps.length>3||steps.any((s)=>s['condition']!=null||!{'numeric','record','plan','document','unresolved'}.contains(s['kind'])))return null;
    final docs=steps.where((s)=>s['kind']=='document'&&s['answer_mode']==null).toList(),rest=steps.where((s)=>s['kind']=='unresolved').toList();if(docs.length!=1||rest.length!=1||steps.where((s)=>s['kind']=='document').length!=1)return null;
    final m=RegExp(r'^((?:explain|define|describe) [a-z][a-z0-9 ()-]{1,70}) using that passage\??$',caseSensitive:false).firstMatch('${rest.single['question']}');if(m==null||generationResidual([{'kind':'numeric','condition':null},{'kind':'unresolved','condition':null,'question':m[1]}])==null)return null;return (question:m[1]!,topic:docs.single['topic'] as String);
  }
  static String? groundedResidual(Map<String,dynamic> r,String source,String digest,void Function(String,String,int) check,{required bool plus}){
    final evidence=r['evidence'],offset=r['evidence_start'];if(!instructionSafe(source)||evidence is! String||!instructionSafe(evidence)||r['generated']!=true||r['verified']!=false||!plus||r['generation_tier']!='plus'||r['intent']!=null||r['destination']!=null||r['premium']!=false||r['context_clarification']==true||{'drawing','practice_items','local_action','confirmation'}.any((k)=>r[k]!=null)||r['practice_question']!=''||r['answer']!=evidence||evidence.length<12||evidence.length>500||r['source_sha256']!=digest||offset is! int)return null;
    try{check(source,evidence,offset);}catch(_){return null;}return evidence;
  }
  static String? residualAnswer(Map<String,dynamic> reply,{required bool plus}){
    final text=reply['answer'],generated=reply['generated'];
    if(text is! String||!instructionSafe(text)||text.trim().isEmpty||text.length>3600||reply['intent']!=null||reply['destination']!=null||reply['premium']!=false||{'local_action','confirmation','drawing','formative_feedback','practice_items'}.any((k)=>reply[k]!=null)||generated is! bool)return null;
    if(!generated)return 'Academic assistance: $text';
    if(!plus||reply['generation_tier']!='plus'||reply['verified']!=false||reply['source_kind']!='general_knowledge'||reply['source_sha256']!=null||reply['evidence']!=''||RegExp(r'https?://|\bdoi:|\[\d+\]',caseSensitive:false).hasMatch(text))return null;
    int checked=0;for(final line in text.split('\n')){var scalar=line.trim().replaceFirst(RegExp(r'^(?:[-*] |\d{1,2}\. )'),'').trim();for(final wrap in ['**','`']){if(scalar.startsWith(wrap)&&scalar.endsWith(wrap)&&scalar.length>2*wrap.length)scalar=scalar.substring(wrap.length,scalar.length-wrap.length).trim();}scalar=scalar.replaceAll(RegExp(r'[×·]'),'*').replaceAll('÷','/').replaceAll('−','-');final m=RegExp(r'^([0-9.eE+*/^()%\s-]+)=([0-9.eE+*/^()%\s-]+)$').firstMatch(scalar);if(m==null||m[1]!.trim().isEmpty||m[2]!.trim().isEmpty)continue;if(checked>=12)return null;final values=[for(final i in [1,2]) AcademicNumericR211.answer('calculate ${m[i]!.trim()}',plus:plus,strict:true)];if(values.any((r)=>r==null||r['status']!='ok'||r['value'] is! num||!(r['value'] as num).isFinite||r['unit']!=null))return null;final a=values[0]!['value'] as num,b=values[1]!['value'] as num;if((a-b).abs()>1e-9*(a.abs()>b.abs()?a.abs():b.abs()))return null;checked++;}
    return 'Unverified academic explanation: $text${checked>0?'\nStandalone numerical equalities checked locally; other claims remain unverified.':''}';
  }
}
