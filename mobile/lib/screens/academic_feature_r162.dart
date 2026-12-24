import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/study_reuse_m35b.dart';
import '../services/account_scope.dart';
import '../widgets/feature_help_m01.dart';

/// Explicit selected text only; shares the existing model gateway and allowance.
class AcademicFeatureR162 extends StatefulWidget {
  const AcademicFeatureR162({super.key,required this.origin,this.selectedExcerpt='' });
  final String origin,selectedExcerpt;
  @override State<AcademicFeatureR162> createState()=>_AcademicFeatureR162State();
}
class _AcademicFeatureR162State extends State<AcademicFeatureR162> with WidgetsBindingObserver {
  final epoch=AuthApi.sessionGeneration,scope=AccountScope.generation;
  final excerpt=TextEditingController(),question=TextEditingController();
  bool busy=false,ready=false,consent=false;
  int revision=0;
  String _authority=AuthApi.remoteAccessFingerprint;
  Map<String,dynamic> draft={},sample={};
  String? status;
  String? pendingRequestId,pendingRequestFingerprint;
  final _studyReuse=StudyReuseM35B();
  AcademicRequestCancellation? _generationCancellation;
  late String mode;
  static const features={'coach':'academic_coach','smart_notes':'smart_notes','study_material':'smart_notes','mock':'questions','recall':'recall','exam_rescue':'exam_rescue'};
  bool get practiceOnly=>{'mock','recall'}.contains(widget.origin);
  bool get allowed=>mounted&&epoch==AuthApi.sessionGeneration&&scope==AccountScope.generation&&AccountScope.active&&AuthApi.hasUsableAccess&&!AuthApi.protectedStudyBlocked&&AuthApi.remoteFeatureEnabled('academic_coach')&&AuthApi.remoteFeatureEnabled('study')&&features.containsKey(widget.origin)&&AuthApi.remoteFeatureEnabled(features[widget.origin]!);
  void check(int n){if(!allowed||n!=revision)throw StateError('Access or draft changed');}
  @override void initState(){super.initState();mode=practiceOnly?'practice':'explain';final text=widget.selectedExcerpt.trim();if(text.length>=40&&text.length<=2400)excerpt.text=text;WidgetsBinding.instance.addObserver(this);AuthApi.sessionEnded.addListener(clear);AuthApi.remotePolicyChanges.addListener(policy);_status();}
  void clear(){_generationCancellation?.cancel();_studyReuse.clear();if(!mounted)return;setState((){revision++;ready=false;consent=false;draft={};sample={};pendingRequestId=null;pendingRequestFingerprint=null;excerpt.clear();question.clear();});}
  void policy(){if(!mounted)return;final current=AuthApi.remoteAccessFingerprint;if(!allowed){clear();return;}if(current!=_authority||!AuthApi.onlineAcademicTools){_authority=current;_generationCancellation?.cancel();_studyReuse.clear();setState((){revision++;ready=false;consent=false;draft={};sample={};});}}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state!=AppLifecycleState.resumed) {
    clear();
  } else if(allowed&&!busy)_status();}
  @override void dispose(){_generationCancellation?.cancel();_studyReuse.clear();WidgetsBinding.instance.removeObserver(this);AuthApi.sessionEnded.removeListener(clear);AuthApi.remotePolicyChanges.removeListener(policy);revision++;excerpt.dispose();question.dispose();super.dispose();}
  Future<void> _status() async{if(!allowed||busy)return;final n=revision;try{await AuthApi.requireProtectedStudyAccess();check(n);final result=await AuthApi.academicGenerationR90(origin:widget.origin);check(n);setState((){ready=result['enabled']==true;sample=result['sample'] is Map?Map<String,dynamic>.from(result['sample'] as Map):{};});}catch(_){if(mounted&&n==revision)setState((){ready=false;sample={};});}}
  void changed(){setState((){revision++;draft={};consent=false;});}
  Future<void> generate()async{
    if(!allowed||busy||!ready||!consent)return;final n=revision,source=excerpt.text.trim(),prompt=question.text.trim(),requested=mode;
    if((source.isNotEmpty&&source.length<40)||source.length>2400||prompt.isEmpty||prompt.length>300){setState(()=>status='Enter a question; optional excerpt must be 40–2400 characters.');return;}
    final cancellation=AcademicRequestCancellation();_generationCancellation=cancellation;setState((){busy=true;status=null;draft={};consent=false;});
    final fingerprint=jsonEncode({'account':AccountScope.id,'origin':widget.origin,'excerpt':source,'question':prompt,'mode':requested});
    if(pendingRequestFingerprint!=fingerprint){pendingRequestFingerprint=fingerprint;pendingRequestId=AuthApi.newIdempotencyKey();}
    try{await AuthApi.requireProtectedStudyAccess();check(n);final result=await AuthApi.academicGenerationR90(origin:widget.origin,excerpt:source,question:prompt,mode:requested,consent:true,idempotencyKey:pendingRequestId,reuse:_studyReuse,cancellation:cancellation,beforeSend:(){check(n);if(excerpt.text.trim()!=source||question.text.trim()!=prompt||mode!=requested)throw StateError('Reviewed input changed.');});await AuthApi.requireProtectedStudyAccess();final access=await AuthApi.academicGenerationR90(origin:widget.origin);check(n);
      if(access['eligible']!=true)throw StateError('Academic access changed');
      if(!AuthApi.onlineAcademicTools||result['generated']!=true||result['verified']!=false||result['answer'] is! String||result['evidence'] is! String||result['practice_question'] is! String||(source.isEmpty?(result['source_kind']!='general_knowledge'||result['evidence']!=''||result['source_sha256']!=null):((result['evidence'] as String).isEmpty||!source.contains(result['evidence'] as String)||sha256.convert(utf8.encode(source)).toString()!=result['source_sha256'])))throw const FormatException('Invalid source evidence');
      pendingRequestId=null;pendingRequestFingerprint=null;setState(()=>draft=result);
    }on CampusAuthHttpException catch(e){if(mounted&&revision==n)setState((){if(e.code=='core_request_replayed'||e.code=='generation_request_replayed'||e.code=='ai_request_replayed'){pendingRequestId=null;pendingRequestFingerprint=null;}status=e.message;});}catch(_){if(mounted&&revision==n)setState(()=>status='Generation unavailable or unsupported. Use your local study tools.');}finally{if(identical(_generationCancellation,cancellation))_generationCancellation=null;if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context){if(!allowed)return const Scaffold(body:Center(child:Text('Academic access unavailable. Reopen after the assessment.')));return Scaffold(appBar:AppBar(title:const Text('AI study helper'),actions:[IconButton(onPressed:busy?null:_status,icon:const Icon(Icons.refresh),tooltip:'Check availability'),const FeatureHelpM01(feature:'AI study helper',steps:['Try the authored sample without model use.','Enter a question, optionally select an excerpt and explicitly consent.','Review the unverified draft against its evidence.'])]),body:ListView(padding:const EdgeInsets.all(16),children:[
    if(sample.isNotEmpty)ExpansionTile(title:const Text('Try a free example (no inference)'),children:[Text(sample['excerpt'].toString()),Text(sample['question'].toString()),ExpansionTile(title:const Text('Reveal answer'),children:[Text(sample['answer'].toString())])]),
    if(!ready)const Text('Optional generation requires current tier eligibility, feature access and reviewed model capacity. Existing local study remains available.'),
    if(ready)...[TextField(controller:excerpt,maxLength:2400,maxLines:6,enabled:!busy,onChanged:(_)=>changed(),decoration:const InputDecoration(labelText:'Optional source excerpt')),TextField(controller:question,maxLength:300,enabled:!busy,onChanged:(_)=>changed(),decoration:const InputDecoration(labelText:'Question')),if(!practiceOnly)DropdownButton<String>(value:mode,items:const [DropdownMenuItem(value:'explain',child:Text('Explanation')),DropdownMenuItem(value:'practice',child:Text('Practice question'))],onChanged:busy?null:(v){if(v!=null){mode=v;changed();}}),CheckboxListTile(value:consent,onChanged:busy?null:(v)=>setState(()=>consent=v==true),title:const Text('I consent to sending only this excerpt and question once.')),FilledButton(onPressed:busy||!consent?null:generate,child:const Text('Generate unverified draft'))],
    if(busy&&_generationCancellation!=null)OutlinedButton(onPressed:(){_generationCancellation?.cancel();clear();setState(()=>status='Consent withdrawn; no result will be displayed. A submitted request may still count.');},child:const Text('Withdraw consent and cancel')),if(status!=null)Text(status!),if(draft.isNotEmpty)...[const Text('Unverified draft — verify independently'),if((draft['practice_question'] as String).isNotEmpty)SelectableText(draft['practice_question'] as String),SelectableText(draft['answer'] as String),Text('Source evidence: ${draft['evidence']}')],
  ]));}
}
