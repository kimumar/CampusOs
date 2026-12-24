import 'dart:convert';
import 'academic_revision_cache_r98.dart';

/// One ephemeral authorized response, owned by its screen/session. Never writes
/// to disk, sends a cached answer back to the server or accepts a client grant.
class StudyReuseM35B {
  StudyReuseM35B({int Function()? clock}) : _clock=clock??(()=>DateTime.now().millisecondsSinceEpoch);
  final int Function() _clock;
  Map<String,dynamic>? _result;
  String? _scope,_key;
  int _revision=0,_academicRevision=0;
  int _privacyRevision=AcademicRevisionCacheR98.privacyRevision;
  void _freshPrivacy(){final current=AcademicRevisionCacheR98.privacyRevision;if(current!=_privacyRevision){clearAcademic();_privacyRevision=current;}}
  String? _numericKey;
  int _numericAt=0;
  ({String text,num? value})? _numericResult;
  ({String text,num? value})? numeric(String? scope,Map<String,dynamic> step,num? prior,({String text,num? value})? Function() compute){
    if(scope==null||step['kind']!='numeric'||step.containsKey('operator')||step['condition']!=null)return compute();
    final key=jsonEncode([scope,step['question'],prior]),now=_clock();if(key.length>600)return compute();
    if(_numericKey==key&&now>=_numericAt&&now-_numericAt<300000)return _numericResult;
    _numericKey=null;_numericResult=null;final result=compute();if(result!=null&&result.value?.isFinite==true&&result.text.length<=1200){_numericKey=key;_numericAt=now;_numericResult=result;}return result;
  }
  String? _academicKey,_academicValue;int _academicAt=0;
  String academic(String? scope,List<Map<String,dynamic>> rows,String Function() compute){
    _freshPrivacy();
    if(scope==null||rows.isEmpty||rows.length>5||rows.any((r)=>r['passage_sha256']==null||r['prepared_sha256']==null||r['revision'] is! int)){_academicKey=null;_academicValue=null;return compute();}
    final key=jsonEncode([scope,rows]),now=_clock();if(key.length>12000){_academicKey=null;_academicValue=null;return compute();}
    if(_academicKey==key&&_academicValue!=null&&now>=_academicAt&&now-_academicAt<300000)return _academicValue!;
    _academicKey=null;_academicValue=null;final value=compute();if(value.length<=12000){_academicKey=key;_academicAt=now;_academicValue=value;}return value;
  }
  static Map<String,dynamic> _copy(Map<String,dynamic> value)=>Map<String,dynamic>.from(jsonDecode(jsonEncode(value)) as Map);
  static bool _eligible(Map<String,dynamic> d)=>d['consent']==true&&(!d.containsKey('excerpt')||d['excerpt']=='')&&!d.containsKey('progression')&&{null,'ask','generate'}.contains(d['action'])&&!{'visual','assess'}.contains(d['mode']);
  static bool _sourceEligible(String? scope,Map<String,dynamic> d)=>scope!=null&&scope.contains('m50c-source-witness')&&d['action']=='generate'&&d['consent']==true&&d['mode']=='explain'&&d['excerpt'] is String&&(d['excerpt'] as String).length>=40&&(d['excerpt'] as String).length<=2400;
  static bool _exactOffset(String source,String evidence,Object? offset){if(offset is! int||offset<0)return false;final units=source.runes.toList(),quote=evidence.runes.toList();return offset<=units.length&&quote.length<=units.length-offset&&String.fromCharCodes(units.sublist(offset,offset+quote.length))==evidence;}
  static bool _sourceResult(String scope,Map<String,dynamic> d,Map<String,dynamic> r)=>_sourceEligible(scope,d)&&r['generated']==true&&r['verified']==false&&r['generation_tier']=='plus'&&r['answer']==r['evidence']&&r['evidence'] is String&&(r['evidence'] as String).length>=12&&(r['evidence'] as String).length<=500&&_exactOffset(d['excerpt'] as String,r['evidence'] as String,r['evidence_start'])&&r['practice_question']==''&&r['source_sha256'] is String&&RegExp(r'^[0-9a-f]{64}$').hasMatch(r['source_sha256'] as String)&&r['evidence_start'] is int&&(r['evidence_start'] as int)>=0&&r['context_clarification']!=true&&r['drawing']==null&&r['practice_items']==null;
  bool _valid(Object? value){if(value is! String||value.length>260)return false;final p=value.split('.');if(p.length!=6||p[0]!='m50c3'||!RegExp(r'^\d{1,12}$').hasMatch(p[1]))return false;final expiry=int.parse(p[1])*1000,now=_clock();return expiry>now&&expiry<=now+300000&&RegExp(r'^[0-9a-f]{64}$').hasMatch(p[4])&&RegExp(r'^[0-9a-f]{64}$').hasMatch(p[5]);}
  void clearAcademic(){_academicKey=null;_academicValue=null;_academicRevision++;if(_scope?.contains('m50c-source-witness')==true){_result=null;_scope=null;_key=null;}}
  void clear(){_academicKey=null;_academicValue=null;_numericKey=null;_numericResult=null;_revision++;_result=null;_scope=null;_key=null;}
  Future<Map<String,dynamic>> send(String scope,Map<String,dynamic> data,Future<Map<String,dynamic>> Function(Map<String,dynamic>) transport,void Function() guard,{bool Function(Object)? discardOnError})async{
    guard();_freshPrivacy();if(_result!=null&&(_scope!=scope||!_valid(_result?['reuse_receipt']))){_revision++;_result=null;_scope=null;_key=null;}
    final q=data['question'];final normalized=q is String&&RegExp(r'^[A-Za-z][A-Za-z0-9 ?.,\-]{0,299}$').hasMatch(q.trim())?{...data,'question':q.trim().split(RegExp(r'\s+')).join(' ')}:data;
    final key=jsonEncode([scope,normalized]),revision=_revision,academicRevision=_academicRevision;
    final hit=(_eligible(data)||_sourceEligible(scope,data))&&_key==key?_result:null;
    Map<String,dynamic> response;
    try{response=await transport(hit==null?data:{...data,'reuse_receipt':hit['reuse_receipt']});}catch(e){if(hit!=null&&revision==_revision&&discardOnError?.call(e)==true)clear();rethrow;}
    guard();_freshPrivacy();if(revision!=_revision||_sourceEligible(scope,data)&&academicRevision!=_academicRevision)throw StateError('Saved response access changed.');
    if(response['reuse_approved']==true){
      if(hit==null||!identical(_result,hit)||!_valid(hit['reuse_receipt'])||!_valid(response['reuse_receipt'])||(hit['reuse_receipt'] as String).split('.')[4]!=(response['reuse_receipt'] as String).split('.')[4]||(response.containsKey('generation_tier')&&response['generation_tier']!=hit['generation_tier']))throw StateError('Saved study response is no longer current.');
      response={..._copy(hit),'reuse_receipt':response['reuse_receipt'],if(response.containsKey('usage'))'usage':response['usage']};
    }
    if(_sourceResult(scope,data,response)&&_valid(response['reuse_receipt'])&&jsonEncode(response).length<=20000){_scope=scope;_key=key;_result=_copy(response);}else if(_eligible(data)&&response['generated']==true&&response['verified']==false&&response['source_kind']=='general_knowledge'&&response['source_sha256']==null&&response['evidence']==''&&response['practice_items'] is List&&(response['practice_items'] as List).isNotEmpty&&(response['practice_items'] as List).every((x)=>x is Map&&x['kind']=='calculation')&&response['answer'] is String&&(response['answer'] as String).length<=3600&&_valid(response['reuse_receipt'])&&jsonEncode(response).length<=20000){_scope=scope;_key=key;_result=_copy(response);}else if(hit!=null){clear();}
    return response;
  }
}
