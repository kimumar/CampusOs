import 'dart:async';
import '../models/campus_course.dart';
import 'visual_preview_r182.dart';
import 'support_chat_r182.dart';
import 'focus_study_screen.dart';
import 'dart:convert';
import '../services/academic_image_m39a.dart';
import '../services/academic_numeric_r211.dart';
import '../services/logical_route_m50a.dart';
import '../services/academic_knowledge_r299.dart';
import '../services/academic_knowledge_r301.dart';
import '../services/grade_calculator.dart';
import '../services/academic_autopilot_m02.dart';
import '../services/study_mission_storage.dart';
import '../services/academic_visual_m40a.dart';
import '../services/photo_text_recognizer.dart';
import '../widgets/document_import_help_m36c.dart';
import '../core/image_memory_r108.dart';
import 'package:crypto/crypto.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/services.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import '../services/account_scope.dart';
import '../services/auth_api.dart';
import '../services/chat_vault_r161.dart';
import '../services/assistant_platform_m43c.dart';
import '../services/study_reuse_m35b.dart';
import '../services/academic_quota_m24.dart';
import '../services/academic_assistant_r90.dart';
import '../services/academic_insights_r88.dart';
import '../services/academic_context_m36a.dart';
import '../services/academic_actions_m36b.dart';
import '../services/academic_brain_r89.dart';
import '../services/academic_horizon_r103.dart';
import '../services/academic_m02_storage.dart';
import '../services/academic_m02_rules.dart';
import '../services/course_storage.dart';
import '../services/lecture_storage.dart';
import '../services/academic_task_storage.dart';
import '../services/study_session_storage.dart';
import '../services/recall_storage.dart';
import '../services/lesson_notes_storage.dart';
import '../services/academic_document_index_r214.dart';
import '../services/revision_m02.dart';
import 'courses_screen.dart';
import 'lecture_timetable_screen.dart';
import 'academic_planner_screen.dart';
import 'cgpa_simulator_screen.dart';
import 'academic_coach_m02.dart';
import 'academic_intelligence_m02.dart';
import 'academic_report_screen.dart';
import 'recall_history_screen.dart';
import 'smart_notes_screen.dart';
import 'shared_materials034e.dart';
import 'worklife_tools_screen056.dart';
import 'campus_career056.dart';
import 'sponsored_challenges_r70.dart';

class CampusAiR161 extends StatefulWidget {
  const CampusAiR161({super.key,required this.active});
  final bool active;
  @override State<CampusAiR161> createState()=>_CampusAiR161State();
}
class _CampusAiR161State extends State<CampusAiR161> with WidgetsBindingObserver {
  final Set<String> _classificationChecklist={};
  GuidedPracticeR228? guided;String? guidedChat;bool guidedPlus=false,guidedLocal=false,guidedTutorial=false;String? guidedTutorialLevel;void Function()? guidedSourceCheck;Map<String,Map<String,dynamic>>? guidedLocalSourceRefs;
  final guidedAnswer=TextEditingController();final guidedSaved=<int>{};final guidedReviewIds=<int,String>{};String guidedTopic='';int? guidedTurnIndex;bool guidedRecorded=false;Map<String,dynamic>? guidedStarter;List<String> guidedStarterPrior=[];
  void _clearGuided(){guidedStarter=null;guidedStarterPrior=[];_classificationChecklist.clear();guided=null;guidedChat=null;guidedPlus=false;guidedLocal=false;guidedTutorial=false;guidedTutorialLevel=null;guidedSourceCheck=null;guidedLocalSourceRefs=null;guidedAnswer.clear();guidedSaved.clear();guidedReviewIds.clear();guidedTopic='';guidedTurnIndex=null;guidedRecorded=false;}
  Future<void> _guidedAction(int n,void Function(GuidedPracticeR228) action) async {final g=guided;final id=guidedChat;if(g==null||selected!=id)throw StateError('Practice changed.');try{await AuthApi.requireProtectedStudyAccess();check(n);if(guidedPlus||guidedSourceCheck!=null){await _refresh(n);check(n);if(guidedPlus&&(!careerAccess||!AuthApi.canOpenAdvancedAiOnline))throw StateError('Practice access changed.');}if(guided!=g||selected!=id||vault==null)throw StateError('Practice changed.');await vault!.requireCurrent(()=>_guard(n));check(n);if(guided!=g||selected!=id)throw StateError('Practice changed.');guidedSourceCheck?.call();}catch(_){if(mounted&&guided==g)setState(_clearGuided);rethrow;}setState(()=>action(g));if(g.complete&&guidedSourceCheck==null&&!guidedLocal&&!guidedRecorded&&guidedTurnIndex!=null&&guidedStarter==null){await _save(ChatHistoryR161.saveLearning(vault!.state,id!,guidedTurnIndex!,guidedTopic,g.learning()),n);check(n);if(guided==g)setState(()=>guidedRecorded=true);}}
  Future<void> _saveGuidedReview(int n,String rating)async{final g=guided,id=guidedChat;if(g==null||guidedSourceCheck!=null||guidedLocal&&!guidedTutorial||guidedStarter!=null||selected!=id||g.complete||!g.revealed||g.lastAnswer.isEmpty||!{'Again','Hard','Good','Easy'}.contains(rating))throw StateError('Review unavailable.');final owner=AccountScope.id,index=g.queue[g.active],q=g.row['question'] as String,answer=g.lastAnswer,reference=guidedTutorial?'Original starter study notes R336 (not independently reviewed; self-review): ${g.row['answer']}':g.row['kind']=='calculation'?'Independently checked computation (not formula applicability): ${g.row['answer']}':'Unverified Campus AI draft: ${g.row['answer']}';
    if(guidedTutorial&&(g.row['options'] as List).isNotEmpty)throw StateError('Only open-answer tutorial review can be saved.');
    void current(){check(n);if(AccountScope.id!=owner||guided!=g||selected!=id||g.complete||g.queue[g.active]!=index||g.lastAnswer!=answer||!AuthApi.remoteFeatureEnabled('recall')||guidedSourceCheck!=null)throw StateError('Review access changed.');}
    current();if(guidedSaved.contains(index))return;await _refresh(n);current();if(guidedPlus&&!AuthApi.canOpenAdvancedAiOnline)throw StateError('Practice access changed.');
    if(!await _confirm('Save self-rated review?','Your answer and selected rating will be saved locally in Smart Recall. The reference is an unverified draft, not an official mark.'))return;
    await AuthApi.requireProtectedStudyAccess();current();await RecallStorage.initialize();current();final key=guidedReviewIds.putIfAbsent(index,()=>AcademicQuotaM24.operation());
    if(!RecallStorage.all().any((r)=>r['id']==key)){await RecallStorage.save(missionId:'campus-ai-guided',topic:guidedTopic.length>160?guidedTopic.substring(0,160):guidedTopic,question:q,answer:answer,rating:rating,referenceAnswer:reference,source:guidedTutorial?'Original starter notes R336; not independently reviewed':'Unverified generated study draft',recordId:key);}
    current();setState(()=>guidedSaved.add(index));}
  Future<void> _saveStarterProgress(int n)async{final g=guided,id=guidedChat,p=guidedStarter;await AuthApi.requireProtectedStudyAccess();check(n);await _refresh(n);check(n);final v=vault,owner=AccountScope.id,authority=AuthApi.remoteAccessFingerprint;bool current()=>guided==g&&guidedStarter==p&&selected==id&&vault==v&&AccountScope.id==owner&&AuthApi.remoteAccessFingerprint==authority&&careerAccess&&AuthApi.canOpenAdvancedAiOnline&&!guidedRecorded&&g?.complete==true;if(g==null||p==null||v==null||id==null||guidedTurnIndex==null||!current())throw StateError('Practice access changed.');await v.requireCurrent(()=>_guard(n)&&current());check(n);if(!current())throw StateError('Practice access changed.');await _save(ChatHistoryR161.saveStarter(v.state,id,guidedTurnIndex!,guidedTopic,g.starterReview()),n,extraGuard:current);check(n);if(guided==g)setState(()=>guidedRecorded=true);}
  void _draftStarter(String prompt){setState((){_clearGuided();question.text=prompt;excerpt.clear();consent=false;automaticConsent=false;useProgression=false;});}
  Widget _starterResults(GuidedPracticeR228 g){final p=AcademicKnowledgeR299.progress(guidedStarter!,g.starterReview(),guidedStarterPrior);final map=AcademicKnowledgeR299.reviewMap(guidedStarter!['id'] as String);return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text("${p['first']}/${p['total']} unaided first matches; ${p['assisted']} assisted; ${p['recovered']} recovered; ${p['review']} need review. Not mastery or official marks."),if(p['previousFirst']!=null)Text("Previous saved session: ${p['previousFirst']}/${p['total']} unaided first matches."),Text(p['advice'] as String),for(final x in p['items'] as List)Text("${x['label']} · ${x['outcome']}"),if(map!=null)...[AcademicVisualPreviewR182(drawing:map['drawing'] as Map<String,dynamic>,notice:'Recorded links only; not causes or prerequisites.'),Text(map['drawing']['description'] as String),for(final r in map['related'] as List)TextButton(onPressed:busy?null:()=>_run((n)async{await _guidedAction(n,(_)=>_draftStarter(r['prompt'] as String));}),child:Text('Draft practice: ${r['label']}'))],if(!guidedRecorded)FilledButton(onPressed:busy?null:()=>_run(_saveStarterProgress),child:const Text('Save progress locally'))else ...[const Text('Progress saved in this encrypted conversation.'),TextButton(onPressed:busy?null:()=>_run((n)async{await _guidedAction(n,(_)=>_draftStarter('review my starter practice'));}),child:const Text('Draft my starter revision review'))],TextButton(onPressed:busy?null:()=>_run((n)async{await _guidedAction(n,(_)=>_draftStarter(guidedStarter!['prompt'] as String));}),child:const Text('Draft another concept practice')),for(final k in ['activity','plan'])TextButton(onPressed:busy?null:()=>_run((n)async{final route=p[k] as String;await AuthApi.requireProtectedStudyAccess();check(n);await _refresh(n);check(n);if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline)throw StateError('Practice access changed.');setState(_clearGuided);await _destination(route,n,minutes:25);}),child:Text(k=='activity'?'Open suggested study activity':'Review suggested study plan'))]);}
  Widget _guidedPanel(){final g=guided!;final classification=g.sourceClassification;return Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('Guided study · local practice'),if(guidedTutorial)Text('Local guided lesson · $guidedTutorialLevel · original starter notes, not independently reviewed. Open answers are self-reviewed, not graded.'),if(guidedStarter!=null)...[Text(guidedStarter!['topic'] as String),const Text('Bundled starter notes · not independently reviewed. Earlier weak items are prioritised when saved progress exists.'),LinearProgressIndicator(value:g.complete?1.0:g.active/g.queue.length,semanticsLabel:'Concept practice progress including review')],if(classification)LinearProgressIndicator(value:g.complete?1.0:g.active/g.queue.length,semanticsLabel:'Evidence practice progress, including repeats'),if(guidedStarter==null||!g.complete)Text(g.complete?(classification?'${g.first.length}/${g.rows.length} source headings matched without assistance on the first attempt. Not factual verification or mastery.':(g.checkedTotal>0?'${g.checkedMatched}/${g.checkedTotal} first-attempt checked computations; ${g.first.length-g.checkedMatched}/${g.rows.length-g.checkedTotal} other draft-key matches or self-review. No official marks.':'${g.first.length}/${g.rows.length} first-attempt draft-key matches. Open answers are self-reviewed, not verified mastery.')):g.message),if(!g.complete)...[Text('Question ${g.active+1}/${g.queue.length}'),Text(g.row['question'] as String),if(!g.revealed)...[if((g.row['options'] as List).isEmpty)...[TextField(controller:guidedAnswer,maxLength:1200,enabled:!busy,decoration:const InputDecoration(labelText:'Your answer')),FilledButton(onPressed:busy?null:()=>_run((n)=>_guidedAction(n,(s)=>s.submit(guidedAnswer.text))),child:const Text('Check my answer'))]else for(final opt in (g.row['options'] as List).cast<String>())OutlinedButton(onPressed:busy?null:()=>_run((n)=>_guidedAction(n,(s)=>s.submit(opt))),child:Text(opt)),TextButton(onPressed:busy?null:()=>_run((n)=>_guidedAction(n,(s)=>s.hint())),child:const Text('Hint'))]else ...[Text("${guidedStarter!=null?'Recorded starter-note key (not independently reviewed)':guidedTutorial?'Starter-note self-review reference (not independently reviewed)':guidedLocal?'Checked calculation key':guidedLocalSourceRefs?[g.row['question']]!=null?'Recorded source heading':guidedLocalSourceRefs!=null?'Exact recorded statement (not independent verification)':'Draft reference'}: ${g.row['answer']}"),if(guidedStarter!=null&&AcademicKnowledgeR299.feedback(guidedStarter!['id'] as String,g.row['question'] as String,g.firstChoice)!=null)Text(AcademicKnowledgeR299.feedback(guidedStarter!['id'] as String,g.row['question'] as String,g.firstChoice)!),if(guidedLocalSourceRefs?[g.row['question']]!=null)Text("${guidedLocalSourceRefs![g.row['question']]!['text']} · ${guidedLocalSourceRefs![g.row['question']]!['title']} · revision ${guidedLocalSourceRefs![g.row['question']]!['revision']} · UTF-16 offsets ${guidedLocalSourceRefs![g.row['question']]!['start']}–${guidedLocalSourceRefs![g.row['question']]!['end']} · passage SHA-256 ${guidedLocalSourceRefs![g.row['question']]!['passage_sha256']}"),if(guidedLocalSourceRefs?[g.row['answer']]!=null)Text("${guidedLocalSourceRefs![g.row['answer']]!['title']} · revision ${guidedLocalSourceRefs![g.row['answer']]!['revision']} · UTF-16 offsets ${guidedLocalSourceRefs![g.row['answer']]!['start']}–${guidedLocalSourceRefs![g.row['answer']]!['end']} · passage SHA-256 ${guidedLocalSourceRefs![g.row['answer']]!['passage_sha256']}"),if(guidedSourceCheck==null&&(!guidedLocal||guidedTutorial&&(g.row['options'] as List).isEmpty)&&guidedStarter==null&&AuthApi.remoteFeatureEnabled('recall'))...[if(guidedSaved.contains(g.queue[g.active]))const Text('Self-rated review saved locally.')else ...[const Text('Optional: save your answer and self-rating to Smart Recall.'),Text('Suggested revision rating: ${g.reviewSuggestion()} (${RecallStorage.intervalDays(g.reviewSuggestion())} days). Choose your own rating before saving.'),for(final rating in const ['Again','Hard','Good','Easy'])TextButton(onPressed:busy?null:()=>_run((n)=>_saveGuidedReview(n,rating)),child:Text('Save review: $rating'))]],if(g.done)FilledButton(onPressed:busy?null:()=>_run((n)=>_guidedAction(n,(s){s.next();guidedAnswer.clear();})),child:const Text('Next question'))else for(final rating in const {'again':'Review again','developing':'Still learning','confident':'Understood'}.entries)TextButton(onPressed:busy?null:()=>_run((n)=>_guidedAction(n,(s){s.next(rating.key);guidedAnswer.clear();})),child:Text(rating.value))]],if(g.complete&&guidedStarter!=null)_starterResults(g) else if(g.complete)...[if(classification)...[const Text('Your next revision checklist'),for(final r in g.classificationReview())CheckboxListTile(value:_classificationChecklist.contains(r['label']),onChanged:busy?null:(value)=>_run((n)async{await _guidedAction(n,(_){if(value==true){_classificationChecklist.add(r['label'] as String);}else{_classificationChecklist.remove(r['label']);}});}),title:Text("${r['label']}: ${r['firstMatch']==true?'explain why the source labels it this way.':r['recovered']==true?'repeat classification without hints.':'re-read this heading in Smart Notes and try again.'}")),const Text('Checklist is temporary; checking a step does not save, schedule or certify it.')],Text(g.summary()['advice'] as String),if(g.summary()['recovered']!=0)Text('${g.summary()['recovered']} initially unmatched responses corrected during review; not counted as first-attempt evidence.'),if(guidedLocalSourceRefs!=null&&AuthApi.remoteFeatureEnabled('smart_notes'))TextButton(onPressed:busy?null:()=>_run((n)async{check(n);setState(_clearGuided);await _destination('notes',n);}),child:const Text('Review relevant Smart Notes')),if(guidedSourceCheck==null)TextButton(onPressed:busy?null:()=>_run((n)async{check(n);final route=g.summary()['activity'] as String;setState(_clearGuided);await _destination(route,n);}),child:const Text('Open suggested learning activity')),if(guidedSourceCheck==null)TextButton(onPressed:busy?null:()=>_run((n)async{check(n);final route=g.summary()['review']!=0?'catch_up':'mission';setState(_clearGuided);await _destination(route,n);}),child:const Text('Review study plan'))],TextButton(onPressed:busy?null:()=>setState(_clearGuided),child:const Text('End guided study')),if(g.complete&&guidedStarter==null&&AuthApi.remoteFeatureEnabled('recall'))TextButton(onPressed:busy?null:()=>_run((n)async{check(n);setState(_clearGuided);await _destination('recall',n);}),child:const Text('Continue with Smart Recall'))])));}
  final question=TextEditingController(),search=TextEditingController(),excerpt=TextEditingController(),memoryQuery=TextEditingController();
  String memoryResult="";int memoryRevision=0;String? _documentDraftKey,_documentDraftText;int _documentDraftExpiry=0;bool generationEligible=false;
  void _clearMemory(){_studyReuse.clearAcademic();_clearImage();if(guidedSourceCheck!=null)_clearGuided();_documentDraftKey=null;_documentDraftText=null;_documentDraftExpiry=0;memoryRevision++;memoryQuery.clear();memoryResult="";}
  void _memoryChanged(){if(mounted)setState((){_clearMemory();unsaved=null;});}
  // The image and any interpretation stay in this view only. In particular
  // they are not appended to the chat vault or to the shared document library.
  Uint8List? _imageOriginal;
  PreparedAcademicImageM39A? _imagePrepared;
  String? _imageChat;
  String _imageCrop='whole',_imageFeedback='',_imageResult='';
  int _imageRevision=0;
  final _imageText=TextEditingController();
  AcademicRequestCancellation? _imageCancellation;
  Object? _imagePickerTicket;
  void _clearImage(){_imagePickerTicket=null;final previous=_imagePrepared;if(previous!=null)campusPreviewProviderR108(previous.share,512).evict();_imageRevision++;_imageCancellation?.cancel();_imageOriginal=null;_imagePrepared=null;_imageChat=null;_imageCrop='whole';_imageFeedback='';_imageResult='';_imageText.clear();}
  void _imageGuard(int n,int version,String id){check(n);if(version!=_imageRevision||selected!=id||vault==null)throw StateError('Image or account changed.');}
  Future<void> _pickAcademicImage(int n) async {
    final id=selected;if(id==null)return;setState(_clearImage);
    final authority=AuthApi.remoteAccessFingerprint,ticket=Object();int active=n,version=_imageRevision;
    void guard()=>_imageGuard(active,version,id);
    try{
      await AuthApi.requireProtectedStudyAccess();guard();_imagePickerTicket=ticket;
      final picked=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['png','jpg','jpeg'],withData:false,withReadStream:true);
      if(picked==null||!permitted||!identical(_imagePickerTicket,ticket)||authority!=AuthApi.remoteAccessFingerprint)return;
      final lifecycle=WidgetsBinding.instance.lifecycleState;if(lifecycle!=null&&lifecycle!=AppLifecycleState.resumed&&lifecycle!=AppLifecycleState.inactive)return;
      _imagePickerTicket=null;
      if(revision!=n){active=revision;version=_imageRevision;await _refresh(active);check(active);if(authority!=AuthApi.remoteAccessFingerprint||version!=_imageRevision)return;
        final opened=await ChatVaultR161.open(()=>_guard(active)&&version==_imageRevision);check(active);if(version!=_imageRevision||authority!=AuthApi.remoteAccessFingerprint)return;
        final chat=ChatHistoryR161.chat(opened.state,id);if(chat['archived']==true)return;setState((){vault=opened;selected=id;_turnPage=0;_clearLocalVisual();});}
      guard();final f=picked.files.single,bytes=await AcademicImageM39A.read(AssistantPlatformM43C.selectedImageStream(f),f.size,guard:guard);guard();
      final prepared=await AcademicImageM39A.prepare(bytes,'whole',guard:guard);guard();
      setState((){_imageOriginal=bytes;_imagePrepared=prepared;_imageChat=id;_imageFeedback=prepared.poorQuality?'Low contrast or small image. Select a closer crop or a clearer image.':'Prepared locally. Review the crop before using it.';});
      await _ocrAcademicImage(active,version,id);
    }on FormatException catch(e){if(_guard(active)&&version==_imageRevision)setState(()=>_imageFeedback=e.message.toString());}
    finally{if(identical(_imagePickerTicket,ticket))_imagePickerTicket=null;}
  }
  Future<void> _cropAcademicImage(int n,String crop) async {
    final original=_imageOriginal,id=_imageChat;if(original==null||id==null)return;
    final version=++_imageRevision;final previous=_imagePrepared;if(previous!=null)campusPreviewProviderR108(previous.share,512).evict();setState((){_imagePrepared=null;_imageCrop=crop;_imageText.clear();_imageResult='';_imageFeedback='Preparing selected crop locally.';});
    void guard()=>_imageGuard(n,version,id);
    try{final prepared=await AcademicImageM39A.prepare(original,crop,guard:guard);guard();setState((){_imagePrepared=prepared;_imageFeedback=prepared.poorQuality?'This crop is too small or low contrast. Choose a clearer image.':'Crop prepared. Review the visible labels.';});await _ocrAcademicImage(n,version,id);}on FormatException catch(e){if(_guard(n)&&version==_imageRevision)setState(()=>_imageFeedback=e.message.toString());}
  }
  Future<void> _ocrAcademicImage(int n,int version,String id) async {
    final prepared=_imagePrepared;if(prepared==null||prepared.poorQuality)return;
    void guard(){_imageGuard(n,version,id);if(!AuthApi.remoteFeatureEnabled('smart_notes'))throw StateError('OCR access unavailable.');}
    if(!AuthApi.remoteFeatureEnabled('smart_notes')){setState(()=>_imageFeedback='Local OCR access unavailable. You can type the relevant words or equation instead.');return;}
    try{guard();final text=await PhotoTextRecognizer.extractFromBytes(prepared.local,'png',guard:guard);guard();await AcademicQuotaM24.use('ocr');guard();setState((){_imageText.text=text.length>2400?text.substring(0,2400):text;_imageFeedback='Local OCR draft. Review all words, symbols, signs and units. ${text.length>2400?'Showing the first 2,400 characters; crop the relevant section.':''}';});}
    on CampusAuthHttpException catch(e){if(_guard(n)&&version==_imageRevision)setState(()=>_imageFeedback=e.message);}
    catch(_){if(_guard(n)&&version==_imageRevision)setState(()=>_imageFeedback='No reliable local transcription is available. Type the exact words or equation, or select a clearer crop. Optional Plus image interpretation is separate.');}
  }
  Future<void> _useReviewedImageText(int n) async {
    final id=selected,version=_imageRevision,t=_imageText.text.trim();if(id==null||t.isEmpty||t.length>2400)return;
    await AuthApi.requireProtectedStudyAccess();_imageGuard(n,version,id);
    if(t!=_imageText.text.trim())throw StateError('Transcription changed.');
    // Only explicit supported syntax is evaluated. The student has to review
    // the transcription first; we cannot independently verify what OCR read.
    if(AcademicNumericR211.advancedRequest(t)&&AuthApi.onlineSessionVerified){await _refresh(n);_imageGuard(n,version,id);}
    final result=AcademicNumericR211.answer(t,plus:careerAccess&&AuthApi.canOpenAdvancedAiOnline);
    if(result!=null&&result['status']!='unsupported'){
      setState(()=>_imageResult='Reviewed transcription (not independently verified against the image):\n${AcademicNumericR211.message(result)}');return;
    }
    setState((){if(t.length<=300){question.text=t;}else{excerpt.text=t;}automaticConsent=false;consent=false;_imageResult='Reviewed text copied into the ${t.length<=300?'question':'optional excerpt'} field. Edit it and submit only when ready; nothing has been sent.';});
  }
  Future<void> _interpretAcademicImage(int n) async {
    final id=_imageChat,prepared=_imagePrepared,version=_imageRevision,q=question.text.trim();
    if(id==null||prepared==null||prepared.poorQuality||q.isEmpty||q.length>300)throw const FormatException('Choose a readable crop and enter your academic question.');
    void current(){_imageGuard(n,version,id);if(_imagePrepared!=prepared||question.text.trim()!=q||!AuthApi.canOpenAdvancedAiOnline)throw StateError('Image authorization changed.');}
    await _refresh(n);current();final status=await AuthApi.campusAiImageM39A();current();
    if(status['enabled']!=true){setState(()=>_imageFeedback='Central image interpretation is not currently accepted. Use reviewed OCR, type the question, or provide the missing labels.');return;}
    if(!await _confirm('Authorize this image crop?','Only the prepared crop displayed above and the following question will be sent for optional Plus image interpretation. The original file, filename, local notes and history stay on this device. This uses your existing generation allowance. Review the crop for sensitive content.\n\n$q'))return;
    current();final cancellation=AcademicRequestCancellation();setState(()=>_imageCancellation=cancellation);
    try{
      final result=await AuthApi.campusAiImageM39A(prepared:prepared.share,question:q,consent:true,idempotencyKey:AuthApi.newIdempotencyKey(),beforeSend:current,cancellation:cancellation);current();
      if(result['verified']!=false||result['source_kind']!='student_image_unverified'||result['generation_tier']!='plus'||result['answer'] is! String||(result['answer'] as String).trim().isEmpty||(result['answer'] as String).length>3600||result['notice'] is! String||(result['notice'] as String).length>600||result['generated'] is! bool)throw const FormatException('Invalid image interpretation.');
      setState(()=>_imageResult='${result['generated']==true?'Unverified interpretation of the selected crop':'Image quality check'}\n${result['answer']}\n${result['notice']??'Review the original labels and transcription.'}');
    }finally{if(mounted&&identical(_imageCancellation,cancellation))setState(()=>_imageCancellation=null);}
  }
  Widget _imagePanel()=>ExpansionTile(title:const Text('Study an image or handwritten question'),children:[
    const Text('Choose a relevant academic image (JPEG or PNG, up to 3 MiB). Local OCR comes first. Check the text or choose a closer crop; a school PDF or image is optional. Private originals are not uploaded.'),
    Wrap(children:[TextButton.icon(onPressed:busy?null:()=>_run(_pickAcademicImage),icon:const Icon(Icons.add_photo_alternate_outlined),label:const Text('Choose image')),TextButton(onPressed:()=>setState(_clearImage),child:const Text('Clear / cancel image'))]),
    if(_imageFeedback.isNotEmpty)Text(_imageFeedback),if(_imagePrepared!=null&&_imageChat==selected)...[
      CampusStudyPreviewR108(bytes:_imagePrepared!.share,edge:512,height:240),
      DropdownButton<String>(value:_imageCrop,items:[for(final item in AcademicImageM39A.crops.entries)DropdownMenuItem(value:item.key,child:Text(item.value))],onChanged:busy?null:(value){if(value!=null)_run((n)=>_cropAcademicImage(n,value));}),
      TextField(controller:_imageText,maxLength:2400,maxLines:5,enabled:!busy,onChanged:(_)=>setState(()=>_imageResult=''),decoration:const InputDecoration(labelText:'Review or type the transcription')),
      TextButton(onPressed:busy?null:()=>_run(_useReviewedImageText),child:const Text('Use reviewed text / check calculation locally')),
      if(careerAccess&&AuthApi.canOpenAdvancedAiOnline&&!_imagePrepared!.poorQuality)FilledButton(onPressed:busy?null:()=>_run(_interpretAcademicImage),child:const Text('Interpret this crop (Plus)')),
      if(_imageResult.isNotEmpty)SelectableText(_imageResult),
    ],const DocumentImportHelpM36C()]);
  final session=AuthApi.sessionGeneration,scope=AccountScope.generation;
  ChatVaultR161? vault;
  String? selected,error,unsaved;
  int _turnPage=0, _activePage=0, _archivePage=0;
  void _resetPages(){_turnPage=0;_activePage=0;_archivePage=0;}
  Widget _pageControls<T>(AssistantPageM43C<T> page,void Function(int) change,{required String label,bool newestFirst=false}) => Wrap(spacing:8,crossAxisAlignment:WrapCrossAlignment.center,children:[
    Text('$label ${page.page+1}/${page.pageCount}'),
    TextButton(onPressed:busy||page.page==0?null:()=>setState(()=>change(page.page-1)),child:Text(newestFirst?'Newer turns':'Previous page')),
    TextButton(onPressed:busy||page.page+1>=page.pageCount?null:()=>setState(()=>change(page.page+1)),child:Text(newestFirst?'Older turns':'Next page')),
  ]);

  String? _pendingRequestId,_pendingRequestFingerprint;
  final _studyReuse=StudyReuseM35B();
  int? _m50cCorePolicyRevision;
  AcademicRequestCancellation? _requestCancellation;
  int _receivedParts=0;
  Future<void> _cancelRequest() async {
    final pending=_requestCancellation,id=_pendingRequestId;
    if(pending==null)return;
    pending.cancel();_studyReuse.clear();if(!mounted)return;if(unsaved?.startsWith('Local read-only results · remaining explanation pending;')==true)unsaved=unsaved!.replaceFirst('remaining explanation pending','remaining explanation cancelled');
    setState((){revision++;_receivedParts=0;usage={};error='Response cancelled on this device. A submitted request may still count toward your allowance.';});
    final n=revision;
    if(id==null||session!=AuthApi.sessionGeneration)return;
    try{final accepted=await AuthApi.cancelCampusAiInferenceR218(id,session);if(mounted&&revision==n&&session==AuthApi.sessionGeneration&&accepted)setState(()=>error='Response cancelled on this device. Server cancellation requested; any reserved allowance remains charged.');}catch(_){}
  }
  Future<Map<String,dynamic>> _chatTurn(int n,{required Map<String,dynamic> turn,void Function()? beforeSend,String? sourceReuseScope})async{
    check(n);final memoryAtSend=memoryRevision;final cancellation=AcademicRequestCancellation();void current(){check(n);if(turn['excerpt'] is String&&(turn['excerpt'] as String).isNotEmpty&&memoryAtSend!=memoryRevision)throw StateError('Private source changed.');beforeSend?.call();}setState((){_requestCancellation=cancellation;_receivedParts=0;});
    try{final result=await AuthApi.campusAiChatR161(turn:turn,idempotencyKey:_pendingRequestId,beforeSend:current,cancellation:cancellation,reuse:_studyReuse,reuseScope:sourceReuseScope??selected??'',chatProgress:(parts){check(n);setState(()=>_receivedParts=parts);});current();return result;}
    finally{if(mounted&&identical(_requestCancellation,cancellation))setState((){_requestCancellation=null;_receivedParts=0;});}
  }

  Map<String,dynamic>? localAcademicVisual;
  String? localVisualChat,localVisualInput; int _simulationIndex=40;
  void _clearLocalVisual(){localAcademicVisual=null;localVisualChat=null;localVisualInput=null;_simulationIndex=40;}
  Future<void> _selectSimulation(int n,int index)async{final r=localAcademicVisual,id=selected,q=question.text.trim(),v=vault;if(r==null||v==null||localVisualChat!=id||localVisualInput!=q)throw StateError('Simulation changed.');try{await AuthApi.requireProtectedStudyAccess();check(n);await v.requireCurrent(()=>_guard(n));check(n);await _refresh(n);check(n);if(vault!=v||selected!=id||question.text.trim()!=q||!identical(localAcademicVisual,r)||!careerAccess||!AuthApi.canOpenAdvancedAiOnline||AcademicVisualM40A.simulationValue(r,index)==null)throw StateError('Simulation access changed.');setState(()=>_simulationIndex=index);}catch(_){if(mounted&&identical(localAcademicVisual,r))setState(_clearLocalVisual);rethrow;}}
  Future<void> _selectConceptNode(int n,String name,String discipline)async{
    final r=localAcademicVisual,id=selected,q=question.text.trim(),v=vault;
    if(r==null||r['kind']!='concept graph'||v==null||id==null||localVisualChat!=id||localVisualInput!=q)throw StateError('Concept map changed.');
    try{await AuthApi.requireProtectedStudyAccess();check(n);await v.requireCurrent(()=>_guard(n));check(n);await _refresh(n);check(n);
      if(vault!=v||selected!=id||question.text.trim()!=q||!identical(localAcademicVisual,r)||!careerAccess||!AuthApi.canOpenAdvancedAiOnline||!(r['graph']['nodes'] as List).any((node)=>node['name']==name&&node['discipline']==discipline))throw StateError('Concept map access changed.');
      question.text='concept map: $name in $discipline';await _renderLocalAcademicVisual(n);
    }catch(_){if(mounted&&identical(localAcademicVisual,r))setState(_clearLocalVisual);rethrow;}
  }
  Future<void> _renderLocalAcademicVisual(int n)async{
    final v=vault,id=selected,q=question.text.trim();
    if(v==null||id==null||!AcademicVisualM40A.request(q))throw StateError('Use equation:, plot:, chart:, diagram:, timeline: or concept map: syntax.');
    setState(_clearLocalVisual);
    void current(){check(n);if(vault!=v||selected!=id||question.text.trim()!=q)throw StateError('Visual input or access changed.');}
    await AuthApi.requireProtectedStudyAccess();current();await v.requireCurrent(()=>_guard(n));current();
    if(!AuthApi.onlineSessionVerified)throw StateError('Connect to verify current Plus access. The drawing runs locally.');
    await _refresh(n);current();
    if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline)throw StateError('Academic visual previews require current Plus access.');
    final r=AcademicVisualM40A.build(q,plus:true)!;current();
    setState((){localAcademicVisual=r;localVisualChat=id;localVisualInput=q;});
  }
  Map<String,dynamic>? liveCareer,liveDrawing;
  String? visualChat;
  bool busy=false,consent=false,automaticConsent=false,useProgression=false,generationReady=false,careerAccess=false,unsavedPremium=false;
  Map<String,dynamic> usage={},chatPolicy={};
  int _bounded(String key,int minimum,int maximum,int fallback){final value=chatPolicy[key];return value is int&&value>=minimum&&value<=maximum?value:fallback;}
  int get historyLimit=>_bounded('mobile_history_bytes',65536,ChatHistoryR161.cap,ChatHistoryR161.cap);
  int get archiveDays=>_bounded('archive_days',1,365,30);
  int get contextLimit=>careerAccess?_bounded('context_plus',1,3,3):1;
  int revision=0;
  final _liveReviewRevision=ValueNotifier<int>(0);
  StreamSubscription<dynamic>? _documentCourseChanges;
  String _authority=AuthApi.remoteAccessFingerprint;
  bool get permitted=>mounted&&widget.active&&session==AuthApi.sessionGeneration&&scope==AccountScope.generation&&AccountScope.active&&AuthApi.hasUsableAccess&&AuthApi.remoteFeatureEnabled('study')&&AuthApi.remoteFeatureEnabled('academic_coach')&&!AuthApi.protectedStudyBlocked;
  bool _guard(int n)=>permitted&&revision==n;
  void check(int n){if(!_guard(n))throw StateError('Conversation access changed.');}
  int get now=>DateTime.now().millisecondsSinceEpoch;
  bool _careerAllowed(String? intent)=>careerAccess&&AuthApi.onlineSessionVerified&&(intent=='opportunities'?AuthApi.canOpenCwic('opportunities/'):AuthApi.canOpenPaidOnline);
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.sessionEnded.addListener(_policy);AuthApi.remotePolicyChanges.addListener(_policy);LessonNotesStorage.changes.addListener(_memoryChanged);ChatVaultR161.changes.addListener(_memoryChanged);}
  @override void didUpdateWidget(covariant CampusAiR161 oldWidget){super.didUpdateWidget(oldWidget);if(!widget.active&&oldWidget.active)_lock();}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.paused||state==AppLifecycleState.hidden||state==AppLifecycleState.detached){if(mounted)_lock(pickerReturn:state!=AppLifecycleState.detached);}}
  @override void didHaveMemoryPressure(){
    if(!mounted)return;
    // Discard transient attachments, previews, plaintext view and active delivery.
    // Do not delete or rewrite any encrypted history or academic records.
    _lock();
    PaintingBinding.instance.imageCache.clear();
    setState(()=>error='Memory is limited. Reopen local conversations to continue. Saved records were not deleted. Unsaved previews and drafts were cleared. A submitted request may still count toward your allowance.');
  }
  void _policy(){if(!mounted)return;if(!permitted){_lock();return;}final current=AuthApi.remoteAccessFingerprint;if(current==_authority)return;_authority=current;_clearGuided();_studyReuse.clear();_requestCancellation?.cancel();setState((){_clearMemory();revision++;_liveReviewRevision.value++;_receivedParts=0;liveCareer=null;liveDrawing=null;visualChat=null;_clearLocalVisual();careerAccess=false;generationReady=false;generationEligible=false;unsaved=null;usage={};chatPolicy={};consent=false;automaticConsent=false;useProgression=false;});}
  void _clear(){_resetPages();_clearGuided();_studyReuse.clear();_requestCancellation?.cancel();_clearMemory();revision++;_liveReviewRevision.value++;_receivedParts=0;vault=null;selected=null;liveCareer=null;liveDrawing=null;visualChat=null;_clearLocalVisual();_pendingRequestId=null;_pendingRequestFingerprint=null;question.clear();search.clear();excerpt.clear();unsaved=null;consent=false;automaticConsent=false;useProgression=false;generationReady=false;generationEligible=false;careerAccess=false;usage={};chatPolicy={};error=null;}
  void _lock({bool pickerReturn=false}){if(mounted){final ticket=pickerReturn?_imagePickerTicket:null;setState(_clear);_imagePickerTicket=ticket;}}
  @override void dispose(){_documentCourseChanges?.cancel();_imageCancellation?.cancel();_imageOriginal=null;_imagePrepared=null;_imageText.dispose();guidedAnswer.dispose();_studyReuse.clear();_requestCancellation?.cancel();WidgetsBinding.instance.removeObserver(this);AuthApi.sessionEnded.removeListener(_policy);AuthApi.remotePolicyChanges.removeListener(_policy);LessonNotesStorage.changes.removeListener(_memoryChanged);ChatVaultR161.changes.removeListener(_memoryChanged);revision++;_liveReviewRevision.dispose();vault=null;unsaved=null;question.dispose();search.dispose();excerpt.dispose();memoryQuery.dispose();super.dispose();}
  Future<void> _run(Future<void> Function(int) action)async{
    if(busy||!permitted)return;final n=revision;setState((){busy=true;error=null;});
    try{await action(n);}on CampusAuthHttpException catch(e){if(_guard(n))setState((){error=e.message;usage={};if(const {'core_request_replayed','generation_request_replayed','ai_request_replayed'}.contains(e.code)){_pendingRequestId=null;_pendingRequestFingerprint=null;}});}on FormatException catch(e){if(_guard(n))setState((){error=e.message.toString();usage={};});}catch(_){if(_guard(n))setState((){usage={};error='Unable to complete this action. Check access, connection, passphrase or local storage. Existing history has not been intentionally removed.';});}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _refresh(int n,{bool generation=false})async{
    check(n);await AuthApi.requireProtectedStudyAccess();check(n);
    if(!AuthApi.onlineSessionVerified){setState((){if(_imageCancellation!=null||_imageResult.startsWith('Unverified interpretation'))_clearImage();usage={};careerAccess=false;generationReady=false;generationEligible=false;});return;}
    final info=await AuthApi.campusAiChatR161();check(n);
    if(info['account']!=AccountScope.id)throw StateError('Account changed.');
    if(info['usage'] is! Map)throw StateError('Usage unavailable.');
    _m50cCorePolicyRevision=info['core_policy_revision'] is int?info['core_policy_revision'] as int:null;
    if(info['core_policy_revision'] is int){await AcademicQuotaM24.observeCorePolicy(info['core_policy_revision']);check(n);}
    setState((){usage=Map<String,dynamic>.from(info['usage'] as Map);chatPolicy=info['chat_policy'] is Map?Map<String,dynamic>.from(info['chat_policy'] as Map):{};careerAccess=info['paid']==true&&AuthApi.currentPremiumAccess;if(!careerAccess){if(_imageCancellation!=null||_imageResult.startsWith('Unverified interpretation'))_clearImage();if(guidedPlus)_clearGuided();liveDrawing=null;visualChat=null;_clearLocalVisual();useProgression=false;}});
    setState((){generationReady=careerAccess&&info['generation_ready']==true;generationEligible=careerAccess&&info['generation_eligible']==true;});
  }
  Future<void> _open(int n)async{
    await _refresh(n,generation:true);check(n);
    final opened=await ChatVaultR161.open(()=>_guard(n));check(n);
    final next=ChatHistoryR161.archiveInactive(opened.state,now,days:archiveDays);
    if(!identical(next,opened.state)){
      try{await opened.save(next,()=>_guard(n));}
      catch(_){check(n);await opened.requireCurrent(()=>_guard(n));check(n);setState((){vault=opened;error='History opened without automatic archiving because local storage is unavailable. You can read or export it; try again when space is available.';});return;}
    }
    check(n);setState(()=>vault=opened);
  }
  Future<void> _save(Map<String,dynamic> next,int n,{bool Function()? extraGuard})async{check(n);final v=vault;if(v==null)throw StateError('History locked.');if(ChatHistoryR161.size(next)>historyLimit&&ChatHistoryR161.size(next)>ChatHistoryR161.size(v.state))throw StateError('Configured local storage limit reached; existing history remains readable.');await v.save(next,()=>_guard(n)&&(extraGuard?.call()??true));check(n);setState(_clearMemory);}
  Future<String?> _input(String title,String initial,{bool password=false})async{
    final text=TextEditingController(text:initial);
    try{return await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:Text(title),content:TextField(controller:text,obscureText:password,autofocus:true,maxLength:password?256:100,enableSuggestions:!password,autocorrect:!password),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,text.text),child:const Text('Continue'))]));}finally{text.dispose();}
  }
  Future<bool> _confirm(String title,String detail)async=>await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(title),content:SingleChildScrollView(child:Text(detail)),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirm'))]))==true;
  Future<void> _new(int n)async{_clearGuided();final name=await _input('Name your conversation','New chat');check(n);if(name==null)return;final id=AcademicQuotaM24.operation();await _save(ChatHistoryR161.create(vault!.state,id,name.trim().isEmpty?'New chat':name,now),n);setState((){selected=id;unsaved=null;_turnPage=0;liveCareer=null;_clearLocalVisual();automaticConsent=false;});}
  Future<void> _reopen(String id,int n)async{_clearGuided();await _refresh(n);check(n);await _save(ChatHistoryR161.archive(vault!.state,id,false,now),n);setState((){selected=id;unsaved=null;_turnPage=0;liveCareer=null;_clearLocalVisual();automaticConsent=false;});}
  Future<void> _manage(String id,String action,int n)async{
    final v=vault!,c=ChatHistoryR161.chat(v.state,id);Map<String,dynamic>? next;
    if(action=='rename'){final name=await _input('Rename conversation',c['title'] as String);check(n);if(name!=null&&name.trim().isNotEmpty)next=ChatHistoryR161.rename(v.state,id,name);}
    else if(action=='pin'){next=ChatHistoryR161.pin(v.state,id,c['pinned']!=true);}
    else if(action=='archive'){next=ChatHistoryR161.archive(v.state,id,c['archived']!=true,now);}
    else if(action=='delete'){if(await _confirm('Delete conversation?','Permanently delete “${c['title']}” on this device? Export first if you want to keep it. Other academic records remain unchanged.')){check(n);_studyReuse.clear();next=ChatHistoryR161.remove(v.state,id);}}
    if(next!=null){await _save(next,n);if(selected==id&&(action=='delete'||action=='archive'&&c['archived']!=true))setState((){selected=null;unsaved=null;_clearLocalVisual();});}
  }
  Future<void> _export(int n)async{final pass=await _input('Encrypted export passphrase (12+ characters)','',password:true);check(n);if(pass==null)return;final bytes=await vault!.export(pass,()=>_guard(n));check(n);final path=await FilePicker.platform.saveFile(fileName:'CampusWalk_Chat_$now.cwchat',type:FileType.custom,allowedExtensions:['cwchat'],bytes:bytes);if(path!=null&&_guard(n))setState(()=>error='Encrypted export saved. Keep the file and passphrase safe.');}
  Future<void> _generateFromDocument(int n) async {
    _clearGuided();final q=question.text.trim(),topic=memoryQuery.text.trim(),rev=memoryRevision,v=vault;final documentMode=GuidedPracticeR228.wants(q)?'practice':'explain';
    if(v==null||selected==null||q.isEmpty||q.length>300||topic.length<2||topic.length>100)throw const FormatException('Enter a question and a specific document topic.');
    await _refresh(n);check(n);
    if(!generationEligible||!AuthApi.remoteFeatureEnabled('smart_notes'))throw StateError('Current academic generation and Smart Notes access required.');
    final box=await LessonNotesStorage.openMaterials();check(n);
    await CourseStorage.initialize();check(n);
    Set<String> currentCourseIds()=>AuthApi.remoteFeatureEnabled('courses')?CourseStorage.getCourses().map((c)=>c.id).toSet():<String>{};
    final hit=LessonNotesStorage.materialGenerationPassage(box,AccountScope.id,scope,topic,allowedCourseIds:currentCourseIds());
    if(hit==null){setState(()=>memoryResult='No complete authorized passage found. Try the exact course title or topic, prepare an optional lecture PDF or notes, or ask without a document.');return;}
    final owner=AccountScope.id,source=hit['text'] as String,courseStamp=jsonEncode(CourseStorage.getCourses().map((c)=>c.toMap()).toList());
    void current(){check(n);if(vault!=v||memoryRevision!=rev||memoryQuery.text.trim()!=topic||question.text.trim()!=q||AccountScope.id!=owner||!AuthApi.remoteFeatureEnabled('smart_notes')||(hit['course_id']!=''&&!currentCourseIds().contains(hit['course_id']))||jsonEncode(CourseStorage.getCourses().map((c)=>c.toMap()).toList())!=courseStamp||!LessonNotesStorage.generationPassageCurrent(box,owner,scope,hit))throw StateError('Document or access changed.');}
    current();final reference="${hit['title']} · revision ${hit['revision']} · ${hit['page']==0?'page unavailable':'page ${hit['page']}'} · UTF-16 offsets ${hit['start']}–${hit['end']} · passage SHA-256 ${hit['passage_sha256']}";
    if(!generationReady)throw StateError('Generation unavailable.');
    if(!await _confirm('Authorize one document passage?',"$reference\n\n$source\n\nQuestion: $q\n\nOnly the displayed passage and question will be sent for academic generation; your original, index and history stay local. The draft is temporary and uses your existing allowance."))return;
    current();await v.requireCurrent(()=>_guard(n));current();
    final fingerprint=sha256.convert(utf8.encode(jsonEncode([owner,hit['document_key'],hit['revision'],hit['course_id'],hit['page'],hit['start'],hit['end'],hit['prepared_sha256'],hit['original_sha256'],hit['passage_sha256'],source,q,documentMode]))).toString();
    if(_pendingRequestFingerprint!=fingerprint){_pendingRequestFingerprint=fingerprint;_pendingRequestId=AuthApi.newIdempotencyKey();}
    final result=await _chatTurn(n,turn:{'action':'generate','excerpt':source,'question':q,'mode':documentMode,'consent':true},sourceReuseScope:jsonEncode(['m50c-source-witness',selected,fingerprint,courseStamp]),beforeSend:(){current();if(!generationReady)throw StateError('Generation unavailable.');});
    current();await _refresh(n);current();
    if(result['generated']!=true||result['verified']!=false||!careerAccess||result['generation_tier']!='plus'||result['answer'] is! String||result['evidence'] is! String||!source.contains(result['evidence'] as String)||result['source_sha256']!=sha256.convert(utf8.encode(source)).toString())throw const FormatException('Invalid document draft.');
    final evidenceLocation=AcademicDocumentIndexR214.evidenceLocation(source,result['evidence'] as String,result['evidence_start']);final evidenceRef='Reviewed text offsets ${(hit['start'] as int)+evidenceLocation.start}–${(hit['start'] as int)+evidenceLocation.end}';
    current();_pendingRequestId=null;_pendingRequestFingerprint=null;if(result['context_clarification']==true){setState(()=>memoryResult='$reference\n\n${result['answer']}');return;}if(documentMode=='practice'){if(result['practice_question'] is! String||!(result['practice_question'] as String).contains('____')||!(result['evidence'] as String).contains(result['answer'] as String))throw const FormatException('Invalid source practice.');final g=GuidedPracticeR228([{'kind':'recall','question':result['practice_question'],'answer':result['answer'],'options':<String>[]}],plus:careerAccess);setState((){guided=g;guidedChat=selected;guidedPlus=careerAccess;final expiry=DateTime.now().millisecondsSinceEpoch+300000;guidedSourceCheck=(){current();if(DateTime.now().millisecondsSinceEpoch>=expiry)throw StateError('Source practice expired; select the passage again.');};memoryResult='$reference · Guided practice below. Review original for accuracy.';});return;}setState((){memoryResult="$reference\n\n${result['answer']==result['evidence']?'Exact source extract (not independent factual verification)':'Unverified draft'}: ${result['answer']}\nSource evidence ($evidenceRef): ${result['evidence']}";});
  }
  Future<void> _recallMemory(int n,{bool notesOnly=false,bool smartRecall=false}) async {
    final q=memoryQuery.text.trim(),rev=memoryRevision,v=vault;if(v==null)return;
    void current(){check(n);if(rev!=memoryRevision||memoryQuery.text.trim()!=q||vault!=v||(notesOnly&&!AuthApi.remoteFeatureEnabled('smart_notes'))||(smartRecall&&!AuthApi.remoteFeatureEnabled('recall')))throw StateError('Local recall changed.');}
    setState(()=>memoryResult='');await AuthApi.requireProtectedStudyAccess();current();await v.requireCurrent(()=>_guard(n));current();
    if(q.length<2||q.length>100)throw const FormatException('Enter 2–100 characters.');
    final notesAllowed=AuthApi.remoteFeatureEnabled('smart_notes');
    bool notesReady=false,materialsReady=false,coursesReady=false,recallReady=false;
    if(smartRecall){try{await RecallStorage.initialize();recallReady=true;}catch(_){}current();}
    if((notesAllowed||smartRecall)&&AuthApi.remoteFeatureEnabled('courses')){try{await CourseStorage.initialize();coursesReady=true;}catch(_){}current();}
    if(notesAllowed){try{await LessonNotesStorage.initialize();notesReady=true;}catch(_){/* Keep other local recall available. */}current();}
    // Only text is retrieved; raw document bytes never enter the AI context.
    Box<dynamic>? materials;
    if(notesAllowed){try{final box=await LessonNotesStorage.openMaterials();current();materials=box;materialsReady=true;}catch(_){/* Existing library remains unchanged. */}current();}
    await AuthApi.requireProtectedStudyAccess();current();await v.requireCurrent(()=>_guard(n));current();
    final include=notesAllowed&&AuthApi.remoteFeatureEnabled('smart_notes');
    bool courseAllowed(Map r)=>(r['course_id']??'')==''||(coursesReady&&AuthApi.remoteFeatureEnabled('courses')&&CourseStorage.getCourses().any((c)=>c.id==r['course_id']));
    final library=<Map<String,dynamic>>[if(include&&materialsReady&&materials!=null)...LessonNotesStorage.materialExcerpts(materials,AccountScope.id,scope,query:q,allowedCourseIds:coursesReady&&AuthApi.remoteFeatureEnabled('courses')?CourseStorage.getCourses().map((c)=>c.id).toSet():<String>{}),if(include&&notesReady)...LessonNotesStorage.all().where(courseAllowed).take(500)];
    final recallDays=AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),now=DateTime.now();
    bool inWindow(Map r){final at=DateTime.tryParse('${r['created_at']}');return at!=null&&!at.isAfter(now)&&(recallDays==null||recallDays>0&&!at.isBefore(now.subtract(Duration(days:recallDays))));}
    final reviewed=smartRecall&&recallReady?RecallStorage.all().where((r)=>courseAllowed(r)&&inWindow(r)&&('${r['topic']} ${r['question']}'.toLowerCase().contains(q.toLowerCase()))).take(3).map((r)=>'Smart Recall · ${r['topic']} · self-reported review: ${r['rating']}').toList():<String>[];
    final rows=ChatHistoryR161.recall(v.state,AccountScope.id,q,notes:library,includeHistory:!notesOnly);
    current();setState(()=>memoryResult=[...reviewed,...rows.take(5-reviewed.length),if(reviewed.isEmpty&&rows.isEmpty)'No matching saved local material in the bounded view. You can name the course title or exact topic, or optionally provide a relevant school PDF, notes or equation image. Nothing is uploaded automatically.',if(include&&(!notesReady||!materialsReady))'Some local materials could not be opened securely. Other matches are shown.'].join('\n\n'));

  }
  Future<String?> _localAnswer(String intent,String q,Map<String,dynamic>? last,int n,{bool recovery=false})async{
    final feature=switch(intent){'courses'=>'courses','timetable'=>'timetable','tasks'=>'planner','cgpa'=>'cgpa','mission'||'autopilot'||'tomorrow'||'mastery'=>'academic_coach','forecast'=>'academic_report','rescue'||'catch_up'||'mistakes'=>'exam_rescue','recall'=>'recall',_=>null};
    if(feature==null||!AuthApi.remoteFeatureEnabled(feature))return null;
    bool Function()? selectionCurrent;
    void current(){check(n);if(!AuthApi.remoteFeatureEnabled(feature)||!AuthApi.remoteFeatureEnabled('courses')||(selectionCurrent!=null&&!selectionCurrent()))throw StateError('Academic access changed.');}
    if(!AuthApi.remoteFeatureEnabled('courses'))return null;
    await CourseStorage.initialize();current();
    final courses=CourseStorage.getCourses();
    // A repeated named record view keeps the original scope, not a wider list.
    final scopeQuestion=last?['question'] is String&&RegExp(r'^(?:again|repeat|show again|show (?:it|that|them|those) again|repeat (?:that|it|the previous answer))$',caseSensitive:false).hasMatch(q.trim())?last!['question'] as String:q;
    final selection=AcademicContextM36A.select(scopeQuestion,courses),ids=selection.courses.map((c)=>c.id).toSet();
    String witness(({List<CampusCourse> courses,bool scoped,String? error}) value)=>jsonEncode([value.error,value.scoped,value.courses.map((c)=>c.toMap()).toList()]);
    final originalWitness=witness(selection);selectionCurrent=()=>witness(AcademicContextM36A.select(scopeQuestion,CourseStorage.getCourses()))==originalWitness;
    if(selection.error!=null){
      if(recovery)return '${selection.error} Tell me the exact course title and difficult topic; no weakness has been inferred.';
      final codes=AcademicContextM36A.requestedCodes(scopeQuestion);
      if(intent=='timetable'&&codes.length==1&&!courses.any((c)=>codes.contains(AcademicContextM36A.compact(c.code)))){
        await LectureStorage.initialize();current();
        final rows=LectureStorage.getLectures().where((r)=>r.isManual&&r.courseId.isEmpty&&codes.contains(AcademicContextM36A.compact(r.manualCourseCode))).toList();
        if(rows.isNotEmpty)return AcademicAssistantR90.composeRecords(q,'independent recorded lecture',rows.take(20).map((r)=>'${r.manualCourseCode} · day ${r.day} · ${r.startMinute~/60}:${(r.startMinute%60).toString().padLeft(2,"0")}').toList(),more:rows.length>20,nextStep:'These are independent recurring entries, not registered courses.');
      }
      return selection.error;
    }
    if(recovery&&AcademicAssistantR90.recoveryReport(q)&&!selection.scoped)return 'I’m sorry the assessment was difficult. Which course and topic, when is the next assessment, and how much time can you study? Your report is not a recorded grade. Nothing was changed.';
    if(intent=='courses')return AcademicAssistantR90.composeRecords(q,'course',selection.courses.take(20).map((c)=>'${c.code} — ${c.title} (${c.units} units)').toList(),more:selection.courses.length>20);
    if(intent=='timetable'){
      await LectureStorage.initialize();current();
      final rows=LectureStorage.getLectures().where((r)=>ids.contains(r.courseId)||(!selection.scoped&&r.courseId.isEmpty&&r.isManual)).toList();
      final labels={for(final c in selection.courses)c.id:c.code};String clock(int m)=>'${(m~/60).toString().padLeft(2,'0')}:${(m%60).toString().padLeft(2,'0')}';
      return AcademicAssistantR90.composeRecords(q,'lecture',rows.take(20).map((r)=>'${labels[r.courseId]??r.manualCourseCode} · day ${r.day} · ${clock(r.startMinute)}–${clock(r.endMinute)}').toList(),more:rows.length>20,nextStep:'This is your recurring recorded timetable, not a confirmed dated calendar.');
    }
    if(intent=='cgpa'){
      final scenarios=await AcademicM02Storage.read('cgpa_scenarios_m24',session);current();
      return AcademicContextM36A.projections(scenarios,selection.courses,scoped:selection.scoped);
    }
    final preference=RegExp(r'\b(?:preferences?|study[- ]time targets?|study goals?|daily goals?)\b',caseSensitive:false).hasMatch(scopeQuestion);
    if(intent=='forecast'&&RegExp(r'\b(?:enrolled (?:study )?(?:goals?|challenges?)|challenge goals?)\b',caseSensitive:false).hasMatch(scopeQuestion))return null; // already permission-checked by the existing server read
    if(intent=='forecast'&&preference){
      if(selection.scoped)return 'Your saved study-time target is account-wide, not a recorded course-specific goal.';
      if(!AuthApi.remoteFeatureEnabled('academic_coach'))return 'Your saved study preferences are unavailable under current access.';
      final settings=await AcademicM02Storage.read('coach_settings',session);current();
      if(!AuthApi.remoteFeatureEnabled('academic_coach'))throw StateError('Academic access changed.');
      return AcademicContextM36A.preferences(settings);
    }
    if(intent=='tasks'){
      await AcademicTaskStorage.initialize();current();return AcademicContextM36A.assessments(scopeQuestion,AcademicTaskStorage.all(),ids,scoped:selection.scoped);
    }
    if(intent=='forecast'&&RegExp(r'\b(?:study history|study sessions?|study minutes|study time)\b',caseSensitive:false).hasMatch(scopeQuestion)){
      await StudySessionStorage.initialize();current();return AcademicContextM36A.history(q,StudySessionStorage.all(),ids,DateTime.now(),AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),scoped:selection.scoped);
    }
    if(intent=='forecast'&&RegExp(r'\b(?:weekly report|academic progress)\b',caseSensitive:false).hasMatch(scopeQuestion)){
      await StudySessionStorage.initialize();current();await AcademicTaskStorage.initialize();current();
      final recallAllowed=AuthApi.remoteFeatureEnabled('recall'),questionsAllowed=AuthApi.remoteFeatureEnabled('questions'),tasksAllowed=AuthApi.remoteFeatureEnabled('planner');
      if(recallAllowed){await RecallStorage.initialize();current();}
      final practice=questionsAllowed?await AcademicM02Storage.read('practice',session):<String,dynamic>{};current();
      if(!AuthApi.remoteFeatureEnabled('academic_report')||(recallAllowed&&!AuthApi.remoteFeatureEnabled('recall'))||(questionsAllowed&&!AuthApi.remoteFeatureEnabled('questions'))||(tasksAllowed&&!AuthApi.remoteFeatureEnabled('planner')))throw StateError('Academic report access changed.');
      final report=AcademicInsightsR88.weeklyEvidence(sessions:StudySessionStorage.all(),recall:recallAllowed?RecallStorage.all():[],attempts:RevisionM02.attempts(practice),tasks:tasksAllowed?AcademicTaskStorage.all():[],active:ids,now:DateTime.now(),historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),scoped:selection.scoped);
      return '${AcademicInsightsR88.weeklyEvidenceText(report)} Open Weekly Academic Report to review your next priorities.';
    }
    if(!AuthApi.remoteFeatureEnabled('academic_coach'))return null;
    await AcademicTaskStorage.initialize();current();
    final tasks=AuthApi.remoteFeatureEnabled('planner')?AcademicTaskStorage.all():<Map<String,dynamic>>[];
    await StudySessionStorage.initialize();current();
    final recallAllowed=AuthApi.remoteFeatureEnabled('recall'),notesAllowed=AuthApi.remoteFeatureEnabled('smart_notes'),questionsAllowed=AuthApi.remoteFeatureEnabled('questions');
    if(recallAllowed){await RecallStorage.initialize();current();}if(notesAllowed){await LessonNotesStorage.initialize();current();}
    final practice=questionsAllowed?await AcademicM02Storage.read('practice',session):<String,dynamic>{},bank=recallAllowed?await AcademicM02Storage.read('bank',session):<String,dynamic>{},links=await AcademicM02Storage.read('brain_links',session),feedback=await AcademicM02Storage.read('brain_interventions_r90',session),plan=await AcademicM02Storage.read(AcademicHorizonR103.record,session);current();
    if(recallAllowed&&!AuthApi.remoteFeatureEnabled('recall')||notesAllowed&&!AuthApi.remoteFeatureEnabled('smart_notes')||questionsAllowed&&!AuthApi.remoteFeatureEnabled('questions')||tasks.isNotEmpty&&!AuthApi.remoteFeatureEnabled('planner')||!AuthApi.remoteFeatureEnabled('academic_coach'))throw StateError('Academic access changed.');
    final policyDays=AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),at=DateTime.now();
    final days=recovery?(policyDays==null?14:policyDays.clamp(0,14).toInt()):policyDays;
    if(recovery&&days==0)return 'Current history allowance does not permit an evidence review. Tell me the topic and next assessment date. Nothing was changed.';
    final memory=AcademicAssistantR90.withFeedback(AcademicBrainR89.memory(courses:selection.courses.map((c)=>c.toMap()).toList(),tasks:tasks,sessions:StudySessionStorage.all(),recall:recallAllowed?RecallStorage.all():[],attempts:RevisionM02.adaptiveAttempts(practice),bank:bank,now:at,historyDays:days,notes:notesAllowed?LessonNotesStorage.all():[],questions:AcademicM02Rules.maps(practice['questions']),links:AcademicM02Rules.maps(links['links'])),feedback,at,days,attempts:RevisionM02.adaptiveAttempts(practice),sessions:StudySessionStorage.all(),recall:recallAllowed?RecallStorage.all():[]);
    if(recovery){final comparisons=AcademicInsightsR88.recoveryComparisons(RevisionM02.attempts(practice),ids,at,days,includeDiagnosis:true);current();return AcademicAssistantR90.recoveryReview(q,memory,comparisons,at,days!);}
    final result=AcademicAssistantR90.answer(q,memory,selectedCourse:selection.scoped?selection.courses.single.id:null,previousQuestion:last?['question'] as String?,savedPlan:plan,now:at,plus:AuthApi.currentPremiumAccess,historyDays:days);current();
    return result['message'] is String?result['message'] as String:null;
  }
  Future<String> _executeLocalAction(Map<String,dynamic> a,int n)async{
    a=AcademicActionsM36B.validate(a);
    final kind=a['kind'],feature=AcademicActionsM36B.features[kind]!,owner=AccountScope.id;
    final initialAuthority=AuthApi.remoteAccessFingerprint,ownerGeneration=AccountScope.generation;
    void current(){check(n);AcademicActionsM36B.requireMutationAuthority(online:AuthApi.onlineSessionVerified,feature:AuthApi.remoteFeatureEnabled(feature),sameAccount:AccountScope.id==owner,sameGeneration:AccountScope.generation==ownerGeneration,sameAuthority:AuthApi.remoteAccessFingerprint==initialAuthority);}
    await AuthApi.requireProtectedStudyAccess();current();
    if(kind=='task_complete'||kind=='task_reschedule'){
      await AcademicTaskStorage.initialize();current();final shown=AcademicActionsM36B.task(a,AcademicTaskStorage.all());
      if(shown==null)return 'No unique current task matches. Open your planner to select one.';
      if(kind=='task_complete'&&shown['done']==true)return 'This task is already marked complete.';
      if(kind=='task_reschedule'&&DateTime.tryParse('${shown['due_at']}')==DateTime.parse(a['due_at'] as String))return 'This task already has that deadline.';
      final cid=shown['course_id']??'';Map<String,dynamic>? course;
      if(cid!=''){if(!AuthApi.remoteFeatureEnabled('courses'))throw StateError('Course access unavailable.');await CourseStorage.initialize();current();course=CourseStorage.forRecovery(cid as String)?.toMap();if(course==null||!CourseStorage.getCourses().any((c)=>c.id==cid))throw StateError('Course changed.');}
      void taskCurrent(){current();if(cid!=''&&(!AuthApi.remoteFeatureEnabled('courses')||!CourseStorage.getCourses().any((c)=>c.id==cid)||!AcademicActionsM36B.same(course!,CourseStorage.forRecovery(cid as String)?.toMap()??{})))throw StateError('Course changed.');}
      final description=kind=='task_complete'?'Mark “${shown['title']}” (due ${shown['due_at']}) complete?':'Move “${shown['title']}” from ${shown['due_at']} to ${a['due_at']}? Times include timezone.';
      if(!await _confirm('Confirm academic change',description))return 'Cancelled. Nothing was changed.';
      current();await _refresh(n);current();
      await AcademicTaskStorage.applyConfirmedAction(shown,a,confirmed:true,guard:taskCurrent);taskCurrent();return 'Your task was updated on this device.';
    }
    if(kind=='lecture_move'){
      if(!AuthApi.remoteFeatureEnabled('courses'))throw StateError('Course access unavailable.');
      await CourseStorage.initialize();await LectureStorage.initialize();current();
      final shown=AcademicActionsM36B.lecture(a,CourseStorage.getCourses(),LectureStorage.getLectures());if(shown==null)return 'No unique current lecture matches. Open the timetable to select one.';
      final course=shown.courseId.isEmpty?null:CourseStorage.forRecovery(shown.courseId)?.toMap();
      void lectureCurrent(){current();if(!AuthApi.remoteFeatureEnabled('courses')||(shown.courseId.isNotEmpty&&(course==null||!AcademicActionsM36B.same(course,CourseStorage.forRecovery(shown.courseId)?.toMap()??{}))))throw StateError('Course changed; review again.');}
      final days=AcademicActionsM36B.days,clock=AcademicActionsM36B.clock;
      if(shown.day==a['day']&&shown.startMinute==a['start_minute']&&shown.endMinute==a['end_minute'])return 'This lecture already has that time.';
      final description="Move ${a['code']} from ${days[shown.day-1]} ${clock(shown.startMinute)}–${clock(shown.endMinute)} to ${days[(a['day'] as int)-1]} ${clock(a['start_minute'] as int)}–${clock(a['end_minute'] as int)}? This changes the recurring timetable.";
      if(!await _confirm('Confirm timetable change',description))return 'Cancelled. Nothing was changed.';
      lectureCurrent();await _refresh(n);lectureCurrent();await LectureStorage.applyConfirmedMove(shown,a,confirmed:true,guard:lectureCurrent);lectureCurrent();return 'Your recurring timetable was updated on this device.';
    }
    throw const FormatException('Unsupported academic action.');
  }
  Future<bool> _confirmLiveM50A(int n,String detail,bool Function() eligible)async=>await showDialog<bool>(context:context,builder:(ctx)=>ValueListenableBuilder<int>(valueListenable:_liveReviewRevision,builder:(_,_,_){final allowed=_guard(n)&&AuthApi.onlineSessionVerified&&eligible();return AlertDialog(title:const Text('Review current temporary previews'),content:SingleChildScrollView(child:Text(allowed?'$detail\n\nConfirm only to save the local response. Live records are not saved and nothing will be changed.':'Access changed. Reopen the conversation to review current records.')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Close')),if(allowed)FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirm'))]);}))==true;
  Future<bool> _tryLocalM50A(int n,String q,String id,Map<String,dynamic>? last)async{
    final history=ChatHistoryR161.chat(vault!.state,id)['turns'] as List;
    final earlier=history.length>=2?Map<String,dynamic>.from(history[history.length-2] as Map):null;
    final initialVault=vault,initialAccount=AccountScope.id,initialAuthority=AuthApi.remoteAccessFingerprint;
    void knowledgeGuard(){check(n);if(vault!=initialVault||selected!=id||question.text.trim()!=q||AccountScope.id!=initialAccount||AuthApi.remoteAccessFingerprint!=initialAuthority)throw StateError('Knowledge access changed.');}
    var practice=AcademicNumericR211.checkedPractice(q,plus:AuthApi.onlineSessionVerified&&AuthApi.currentPremiumAccess);if(practice!=null&&practice['status']!='ok')throw StateError(practice['status']=='restricted'?'Current Plus access is required for checked calculation practice.':'Use practice calculations: x*2; x=1,2,3 with distinct values and a supported expression.');
    var tutorial=AcademicKnowledgeR299.tutorial(q);if(tutorial!=null){if(!AuthApi.onlineSessionVerified||!AuthApi.currentPremiumAccess)throw StateError("Current online Plus access required for guided lessons.");if(tutorial['status']!='ok')throw StateError(tutorial['message'] as String);tutorial=AcademicKnowledgeR299.tutorial(q,ChatHistoryR161.priorStarter(vault!.state,AccountScope.id,id,tutorial['prompt'] as String,true,DateTime.now().millisecondsSinceEpoch));practice=tutorial;}final starter=AcademicKnowledgeR299.practice(q);if(starter!=null){if(!AuthApi.onlineSessionVerified||!AuthApi.currentPremiumAccess)throw StateError('Current online Plus access required for starter concept practice.');if(starter['status']!='ok')throw StateError(starter['message'] as String);}final starterPrior=starter==null?<String>[]:ChatHistoryR161.priorStarter(vault!.state,AccountScope.id,id,q,true,DateTime.now().millisecondsSinceEpoch);
    final pairedRequest=LogicalRouteM50A.documentPairRequest(q)||LogicalRouteM50A.documentSummaryRequest(q)||LogicalRouteM50A.correctionRequest(q);
    final preference=AcademicKnowledgeR299.preferenceRequest(q);final reviewed=!pairedRequest&&preference==null&&!AcademicKnowledgeR299.depthRequest(q)&&practice==null&&starter==null?await ReviewedKnowledgeR301.lookup(q,knowledgeGuard,previous:last):null;knowledgeGuard();
    if(!pairedRequest&&!AcademicKnowledgeR299.depthRequest(q)&&practice==null&&starter==null&&ReviewedKnowledgeR301.evidenceQuery(q)!=null&&reviewed==null)throw StateError('Current reviewed evidence unavailable. No answer was inferred.');
    final savedDepth=ChatHistoryR161.explanationPreference(vault!.state,AccountScope.id,DateTime.now().millisecondsSinceEpoch);final knowledge=pairedRequest?null:preference!=null?AcademicKnowledgeR299.preferenceAnswer(preference):AcademicKnowledgeR299.depthRequest(q)?(AcademicKnowledgeR299.composition(q,last)?['answer'] as String?):reviewed?.answer??(savedDepth!=null&&savedDepth!='default'?AcademicKnowledgeR299.preferredLookup(q,savedDepth):AcademicKnowledgeR299.lookup(q))??(AcademicKnowledgeR299.composition(q,last)?['answer'] as String?);
    final resolvedSteps=starter!=null?<Map<String,dynamic>>[{'kind':'reasoning','question':q,'condition':null,'text':'Prepared ${(starter['items'] as List).length} objective questions from bundled starter notes on ${starter['topic']}. These keys are not independently reviewed, and results are not official grades or mastery.'}]:practice!=null?<Map<String,dynamic>>[{'kind':'reasoning','question':q,'condition':null,'text':tutorial!=null?'Prepared ${(tutorial['items'] as List).length} local guided exercises on ${tutorial['topic']}. ${tutorial['source']}':'Prepared ${(practice['items'] as List).length} checked calculation exercises from your supplied expression and values. Guided review is temporary, not an official assessment.'}]:knowledge==null?LogicalRouteM50A.resolve(q,last,earlier:earlier):<Map<String,dynamic>>[{'kind':'knowledge','question':q,'condition':null}];if(resolvedSteps==null){if(LogicalRouteM50A.documentPairRequest(q))throw StateError('Specify two distinct academic topics from your own notes, optionally one current course. Nothing was sent.');return false;}
    final steps=LogicalRouteM50A.localConceptSteps(resolvedSteps,AcademicKnowledgeR299.lookup);
    final v=vault!,account=AccountScope.id,authority=AuthApi.remoteAccessFingerprint;
    final online=AuthApi.onlineSessionVerified,paid=AuthApi.currentPremiumAccess;
    final features=<String>{},numericAnswers=<int,String>{};num? prior;
    for(final (index,step) in steps.indexed){if(step['condition']==false){prior=null;continue;}
      if(step['kind']=='numeric'){final scope=online&&_m50cCorePolicyRevision!=null?jsonEncode([account,authority,paid,_m50cCorePolicyRevision,'r211']):null;final result=_studyReuse.numeric(scope,step,prior,()=>LogicalRouteM50A.numericStep(step,prior:prior));if(result==null)return false;numericAnswers[index]=result.text;prior=result.value;continue;}
      prior=null;
      if(step['kind']=='record'){features.add('courses');features.add(switch(step['intent']){'tasks'=>'planner','cgpa'=>'cgpa','timetable'=>'timetable','mission'=>'academic_coach','mastery'=>'academic_coach','recall'=>'recall','catch_up'=>'exam_rescue',_=>'courses'});}
      else if(step['kind']=='document'){features.addAll({'courses','smart_notes'});}
      else if(step['kind']=='clarify'){features.addAll({'planner','academic_coach'});}
      else if(step['kind']=='plan'){features.addAll({'courses','timetable','planner','academic_coach'});if(step['strategy_compare']==true&&step['comparison_kind']!='priorities')features.add('exam_rescue');}
      else if(!{'unresolved','handoff','knowledge','reasoning'}.contains(step['kind'])){return false;}
    }
    void current(){check(n);if(vault!=v||selected!=id||question.text.trim()!=q||AccountScope.id!=account||AuthApi.remoteAccessFingerprint!=authority||AuthApi.onlineSessionVerified!=online||AuthApi.currentPremiumAccess!=paid||features.any((f)=>!AuthApi.remoteFeatureEnabled(f)))throw StateError('Local task access or input changed. Nothing was changed.');}
    final live=steps.where((s)=>s['kind']=='handoff'&&s['condition']!=false).map((s)=>s['target'] as String).toList();if(live.length>2||live.toSet().length!=live.length)return false;
    final previews=<Map<String,dynamic>>[];
    current();await v.requireCurrent(()=>_guard(n));current();
    Map<String,dynamic>? mixedReply,mixedData,sourceHit;String? mixedText,sourceRef,consentedCourseStamp;
    final residual=LogicalRouteM50A.generationResidual(steps),sourceResidual=LogicalRouteM50A.sourceResidual(steps);
    // Source-dependent consent is reviewed before choosing the charge path.
    if(online&&paid&&sourceResidual!=null&&generationReady){
      await CourseStorage.initialize();current();_documentCourseChanges??=CourseStorage.watchChanges().listen((_)=>_memoryChanged());final materials=await LessonNotesStorage.openMaterials();current();
      final courseIds=CourseStorage.getCourses().map((c)=>c.id).toSet(),sourceCourseStamp=jsonEncode(CourseStorage.getCourses().map((c)=>c.toMap()).toList());
      final hit=LessonNotesStorage.materialGenerationPassage(materials,account,scope,sourceResidual.topic,allowedCourseIds:courseIds);
      if(hit!=null){final source=hit['text'] as String,ref="${hit['title']} · revision ${hit['revision']} · offsets ${hit['start']}–${hit['end']} · SHA-256 ${hit['passage_sha256']}";
        if(await _confirm('Authorize one reviewed passage?', '$ref\n\n$source\n\nQuestion: ${sourceResidual.question}\nOnly this passage and remaining question are sent. Existing allowance applies.')){
          current();if(sourceCourseStamp!=jsonEncode(CourseStorage.getCourses().map((c)=>c.toMap()).toList())||!LessonNotesStorage.generationPassageCurrent(materials,account,scope,hit))throw StateError('Source changed.');sourceHit=hit;sourceRef=ref;consentedCourseStamp=sourceCourseStamp;mixedData={'action':'generate','excerpt':source,'question':sourceResidual.question,'mode':'explain','consent':true};
        }
      }
    }else if(online&&paid&&residual!=null&&generationReady&&await _confirm('Use academic generation only for the remaining concept?', '$residual\n\nResolved calculations and academic records stay on this device. No notes or conversation history are sent.')){mixedData={'action':'ask','question':residual,'previous':null,'consent':true};}
    current();
    // Do not debit both lanes for one request. A native offline pack is prepaid
    // from the account core bucket; online receipts contain no private prompt.
    String? offlineOperation;
    if(online&&mixedData==null){
      final fingerprint=jsonEncode({'account':account,'chat':id,'local_turn':q,'steps':steps});
      if(_pendingRequestFingerprint!=fingerprint){_pendingRequestFingerprint=fingerprint;_pendingRequestId=AuthApi.newIdempotencyKey();}
      final r=live.isEmpty?await _chatTurn(n,turn:{'action':'local_turn',if(reviewed!=null)'knowledge_digest':reviewed.digest},beforeSend:current):await _chatTurn(n,turn:{'action':'local_turn','live':live},beforeSend:current);current();
      final received=r['live_previews']??[];if(received is! List||received.length!=live.length)throw StateError('Invalid live preview.');for(final (i,x) in received.indexed){if(x is! Map||x['target']!=live[i]||x['available'] is! bool||x['text'] is! String||(x['text'] as String).isEmpty||(x['text'] as String).length>3900)throw StateError('Invalid live preview.');previews.add(Map<String,dynamic>.from(x));}
      if(reviewed!=null&&r['knowledge_digest']!=reviewed.digest)throw StateError('Reviewed knowledge changed.');
      if(r['local_authorized']!=true||r['account']!=account||r['paid']!=paid||r['core_policy_revision'] is! int||r['usage'] is! Map)throw StateError('Local turn authorization unavailable.');
      await AcademicQuotaM24.observeCorePolicy(r['core_policy_revision']);current();
      setState(()=>usage=Map<String,dynamic>.from(r['usage'] as Map));
    }else if(!online){
      await AuthApi.requireProtectedStudyAccess();current();
      offlineOperation=AcademicQuotaM24.operation();
      if(!await AcademicQuotaM24.spendCoreOffline(offlineOperation))throw StateError('No valid prepaid chat turn. Connect to prepare offline chat turns; local tools remain available.');
      current();
    }
    final answers=<String>[];var sourceClassification=false;List<Map<String,dynamic>>? sourcePracticeItems;Map<String,Map<String,dynamic>>? sourcePracticeRefs;String? documentOutput,documentTopic;int? notesWitness;String? courseWitness;
    String courseSnapshot()=>jsonEncode(CourseStorage.getCourses().map((c)=>c.toMap()).toList());
    final witnesses=<bool Function()>[];
    void verifyWitnesses(){if(witnesses.any((f)=>!f()))throw StateError('Local records changed; review again.');}
    bool documentsCurrent()=>notesWitness==null||(LessonNotesStorage.changes.value==notesWitness&&courseSnapshot()==courseWitness);
    for(final (index,step) in steps.indexed){current();String? answer;
      if(step['condition']==false){answer='Condition false; task not performed.';}
      else if(step['kind']=='numeric'){answer=numericAnswers[index];}
      else if(step['kind']=='knowledge'){answer=step['text'] as String? ?? knowledge;}
      else if(step['kind']=='reasoning'){if(step['discipline_case']==true){final result=AcademicNumericR211.disciplineCase(step['question'] as String,plus:online&&paid);if(result?['status']=='restricted')throw StateError(result!['message'] as String);answer=result?['message'] as String? ?? 'Unsupported academic case.';}else{answer=step['text'] as String;}}
      else if(step['kind']=='unresolved'){answer="Not resolved locally: ${step['question']}. Ask this separately for authorized academic assistance; no generation was requested.";}
      else if(step['kind']=='handoff'){final target=step['target'] as String;final available=previews.any((p)=>p['target']==target&&p['available']==true);answer=available?'Current $target preview is available in the temporary review. Live records are not saved in chat.':'Current $target access or records are unavailable; this step was not resolved.';}
      else if(step['kind']=='clarify'){answer='How many minutes can you study ${step['day']}? Give an available duration between 15 and 240 minutes. No plan has been created.';}
      else if(step['kind']=='record'){
        final intent=step['intent'] as String;
        if(intent=='cgpa'&&step['targets'] is List){
          await CourseStorage.initialize();current();final stamp=courseSnapshot();witnesses.add(()=>courseSnapshot()==stamp);
          final courses=CourseStorage.getCourses().where((c)=>!c.isDeleted).toList();
          final units=courses.fold<int>(0,(n,c)=>n+c.units);
          final goals=(step['targets'] as List).cast<double>();
          final scenarios=goals.map((target)=>GradeCalculator.goalRequirement(scale:step['scale'] as int,previous:step['previous'] as double,previousUnits:step['previous_units'] as int,currentUnits:units,target:target)).toList();
          if(courses.isEmpty||courses.any((c)=>c.units<=0||c.units>100)||scenarios.any((r)=>r==null)) {
            answer='Review your current registered credit load and supplied prior CGPA, credits and targets. No projection was inferred.';
          } else {
            answer='Conditional CGPA comparison using $units current registered credits and your supplied prior results (not official grades):\n${List.generate(goals.length,(i){final r=scenarios[i]!;return 'Target ${goals[i]}: ${r['feasible']==true?'required semester average ${(r['required_average'] as num).toStringAsFixed(2)}':'not feasible on this credit load; maximum ${(r['maximum_cgpa'] as num).toStringAsFixed(2)}'}';}).join('\n')}\nAssumes all current credits count and supplied results are correct. No grades or plans were changed.';
          }
        }else if({'mission','recall','catch_up'}.contains(intent)){
          await CourseStorage.initialize();current();final chosen=AcademicContextM36A.select(step['question'] as String,CourseStorage.getCourses()),ids=chosen.courses.map((c)=>c.id).toSet();final courseAt=courseSnapshot();witnesses.add(()=>courseSnapshot()==courseAt);
          if(chosen.error!=null){answer=chosen.error;}
          else if(intent=='recall'){
            await RecallStorage.initialize();current();final at=DateTime.now(),days=AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14);
            List<Map<String,dynamic>> rows()=>AcademicInsightsR88.distinct(RecallStorage.all(),'created_at',at,days==null?DateTime(1970):at.subtract(Duration(days:days)),strictIdentity:true).where((r)=>AcademicBrainR89.live(r)&&{'Again','Hard','Good','Easy'}.contains(r['rating'])&&(ids.contains(r['course_id'])||!chosen.scoped&&(r['course_id']??'')=='')).take(days==null?12:3).map((r)=><String,dynamic>{...r,'course_code':{for(final c in chosen.courses)c.id:c.code}[r['course_id']]}).toList();
            final list=days==0?<Map<String,dynamic>>[]:rows(),stamp=jsonEncode(list);if(days!=0)witnesses.add(()=>jsonEncode(rows())==stamp);answer=step['intervention']==true?LogicalRouteM50A.revisionAdvice(list):list.isEmpty?'No eligible saved Recall evidence in the permitted local history window.':'Recent permitted local Recall evidence (self-rated, not scored):\n${list.map((r)=>'${r['topic']} · ${r['rating']}').join('\n')}';
          }else{
          await StudyMissionStorage.initialize();current();final at=DateTime.now(),today=StudyMissionStorage.dayKey(at);
          List<Map<String,dynamic>> rows()=>StudyMissionStorage.planningHistory(at).where((r)=>ids.contains(r['course_id'])||!chosen.scoped&&(r['course_id']??'')=='').toList();
          final list=rows(),stamp=jsonEncode(list);witnesses.add(()=>jsonEncode(rows())==stamp);
          if(intent=='catch_up'){final missed=list.where((r)=>r['done']!=true&&(r['id'] as String).substring(0,10).compareTo(today)<0).length;answer='$missed saved prior-day missions lack a completion mark in the last 14 days. This is recorded activity, not missed lectures. Open Automatic Catch-Up to review a recovery proposal.';}
          else{final todayRows=list.where((r)=>(r['id'] as String).startsWith('$today::')).toList();answer="Today’s saved local Daily Missions: ${todayRows.where((r)=>r['done']==true).length} of ${todayRows.length} marked complete. Completion is self-reported activity, not a grade. Open Daily Missions to review.";}
          }
        }else{
          await CourseStorage.initialize();current();final cstamp=courseSnapshot();witnesses.add(()=>courseSnapshot()==cstamp);
          if(intent=='tasks'||intent=='mastery'){await AcademicTaskStorage.initialize();current();final stamp=jsonEncode(AcademicTaskStorage.all());witnesses.add(()=>jsonEncode(AcademicTaskStorage.all())==stamp);}
          if(intent=='timetable'){await LectureStorage.initialize();current();final stamp=jsonEncode(LectureStorage.getLectures().map((l)=>l.toMap()).toList());witnesses.add(()=>jsonEncode(LectureStorage.getLectures().map((l)=>l.toMap()).toList())==stamp);}
          if(intent=='cgpa'){final data=await AcademicM02Storage.read('cgpa_scenarios_m24',session);current();final stamp=jsonEncode(data);witnesses.add(()=>jsonEncode(AcademicM02Storage.cached('cgpa_scenarios_m24',session))==stamp);}
          if(intent=='mastery'){await StudySessionStorage.initialize();current();final stamp=jsonEncode(StudySessionStorage.all());witnesses.add(()=>jsonEncode(StudySessionStorage.all())==stamp);if(AuthApi.remoteFeatureEnabled('recall')){await RecallStorage.initialize();current();final r=jsonEncode(RecallStorage.all());witnesses.add(()=>jsonEncode(RecallStorage.all())==r);}if(AuthApi.remoteFeatureEnabled('smart_notes')){await LessonNotesStorage.initialize();current();final r=LessonNotesStorage.changes.value;witnesses.add(()=>LessonNotesStorage.changes.value==r);}for(final record in ['practice','bank','brain_links','brain_interventions_r90',AcademicHorizonR103.record]){if(record=='practice'&&!AuthApi.remoteFeatureEnabled('questions')||record=='bank'&&!AuthApi.remoteFeatureEnabled('recall'))continue;final value=await AcademicM02Storage.read(record,session);current();final r=jsonEncode(value);witnesses.add(()=>jsonEncode(AcademicM02Storage.cached(record,session))==r);}}
          final scoped=(step['question'] as String).replaceFirst('show my mastery','review my academic recovery');
          answer=await _localAnswer(intent,scoped,null,n,recovery:intent=='mastery');
        }
      }
      else if(step['kind']=='document'){
        final topic=step['topic'] as String;await CourseStorage.initialize();current();_documentCourseChanges??=CourseStorage.watchChanges().listen((_)=>_memoryChanged());await LessonNotesStorage.initialize();current();
        final materials=await LessonNotesStorage.openMaterials();current();notesWitness=LessonNotesStorage.changes.value;courseWitness=courseSnapshot();
        final allowed=CourseStorage.getCourses().map((c)=>c.id).toSet();
        final mode=step['answer_mode'] as String?;final code=step['course_code'] as String?;
        final chosen=code==null?null:AcademicContextM36A.select('for $code',CourseStorage.getCourses());
        final paired=(step['topics'] as List?)?.cast<String>();
        var hits=paired!=null||chosen?.error!=null||chosen!=null&&!chosen.scoped?<Map<String,dynamic>>[]:LessonNotesStorage.materialExcerpts(materials,account,scope,query:topic,allowedCourseIds:allowed,courseId:chosen?.courses.single.id,answerMode:mode);
        final notes=LessonNotesStorage.all().where((r)=>(r['course_id']??'')==''||allowed.contains(r['course_id'])).take(500).toList();
        if(paired==null&&mode!=null&&chosen?.error==null&&(chosen==null||chosen.scoped)){hits=AcademicDocumentIndexR214.combineAcademicSources(hits,AcademicDocumentIndexR214.lectureStatements(notes,topic,mode,allowed,courseId:chosen?.courses.single.id),mode);}
        final materialLines=hits.take(3).map((h)=>'${h['title']} · revision ${h['revision']} · ${h['page']==0?'page unavailable':'page ${h['page']}'} · reviewed text offsets ${h['start']}–${h['end']}\n${h['text']}').toList();
        final noteLines=mode==null?ChatHistoryR161.recall(v.state,account,topic,notes:notes,includeHistory:false).take(2).toList():<String>[];
        current();if(!documentsCurrent())throw StateError('Local material changed; search again.');
        documentTopic=topic;documentOutput=paired!=null?(chosen?.error??'No eligible current course scope.'):mode==null?[...materialLines,...noteLines].join('\n\n'):chosen?.error??_studyReuse.academic(online&&_m50cCorePolicyRevision!=null?jsonEncode([account,authority,paid,_m50cCorePolicyRevision,'r261-academic',topic,mode,courseWitness]):null,hits,()=>AcademicDocumentIndexR214.academicAnswer(hits,topic,mode:mode));
        if(paired!=null&&chosen?.error==null&&(chosen==null||chosen.scoped)){
          final pairMode=mode!,sets=<List<Map<String,dynamic>>>[];
          for(final t in paired){current();if(!documentsCurrent())throw StateError('Local material changed; search again.');
            final docs=LessonNotesStorage.materialExcerpts(materials,account,scope,query:t,allowedCourseIds:allowed,courseId:chosen?.courses.single.id,answerMode:pairMode);
            sets.add(AcademicDocumentIndexR214.combineAcademicSources(docs,AcademicDocumentIndexR214.lectureStatements(notes,t,pairMode,allowed,courseId:chosen?.courses.single.id),pairMode));}
          current();if(!documentsCurrent())throw StateError('Local material changed; search again.');
          documentOutput=AcademicDocumentIndexR214.compareAcademicSources(paired,sets,pairMode);
        }
        if({'practice','evidence_practice'}.contains(mode)){final classification=mode=='evidence_practice';sourceClassification=classification;final assessment=online&&paid&&chosen?.error==null&&classification?AcademicDocumentIndexR214.sourceAssessment(hits,topic):null;sourcePracticeRefs=assessment!=null?assessment['refs'] as Map<String,Map<String,dynamic>>:{for(final hit in hits)(hit['text'] as String):hit};sourcePracticeItems=assessment!=null?assessment['items'] as List<Map<String,dynamic>>:online&&paid&&chosen?.error==null?AcademicDocumentIndexR214.sourcePractice(hits,topic):null;documentOutput=!online||!paid?'Current online Plus access is required for guided source practice.':sourcePracticeItems?.isNotEmpty==true?(classification?'Evidence classification: match the heading recorded in your notes. Not a test of factual truth; nothing saved or uploaded.':'Guided source practice: compare your response with the exact recorded statement. Self-review only; nothing saved or uploaded.'):'No eligible prepared source statement for practice. Prepare relevant notes and try again.';}
        if(documentOutput.isEmpty)documentOutput='No matching authorized prepared passage in this local view. Give the exact topic or optionally prepare relevant notes or a lecture PDF.';
        answer=mode==null?'Reviewed local study-material lookup for $topic. See temporary source excerpts below the local study material panel. No excerpt is uploaded or saved in chat; the matches are not a generated explanation.':'Local academic source review for $topic. See the temporary source panel for exact supported statements or an explicit evidence gap. No excerpt is uploaded or saved in chat.';
      }
      else if(step['kind']=='plan'){
        await StudyMissionStorage.initialize();current();final settings=await AcademicM02Storage.read('coach_settings',session);current();final settingsStamp=jsonEncode(settings),courseStamp=courseSnapshot(),lectureStamp=jsonEncode(LectureStorage.getLectures().map((l)=>l.toMap()).toList()),taskStamp=jsonEncode(AcademicTaskStorage.all()),missionStamp=jsonEncode(StudyMissionStorage.planningHistory(DateTime.now()));witnesses.add(()=>jsonEncode(AcademicM02Storage.cached('coach_settings',session))==settingsStamp&&courseSnapshot()==courseStamp&&jsonEncode(LectureStorage.getLectures().map((l)=>l.toMap()).toList())==lectureStamp&&jsonEncode(AcademicTaskStorage.all())==taskStamp&&jsonEncode(StudyMissionStorage.planningHistory(DateTime.now()))==missionStamp);
        final start=step['start']??settings['available_start'],end=step['end']??settings['available_end'],cs=settings['commitment_start'],ce=settings['commitment_end'];
        final code=step['course_code'] as String?;final scoped=code==null?null:AcademicContextM36A.select('for $code',CourseStorage.getCourses());
        if(scoped!=null&&(scoped.error!=null||!scoped.scoped||scoped.courses.length!=1)){answer='That course is missing or ambiguous in the current authorized view. No all-course plan was substituted.';}
        else if(start is! int||end is! int||start<0||end>1440||end-start<15||(cs==null)!=(ce==null)||(cs!=null&&(cs is! int||ce is! int||cs<0||ce>1440||cs>=ce))){answer='What study window is available? Specify from HH:MM to HH:MM, or review your saved commitments in Academic Planner.';}
        else{
          final at=DateTime.now(),tomorrow=step['day']=='tomorrow',day=DateTime(at.year,at.month,at.day+(tomorrow?1:0));
          final done=tomorrow?<String>{}:StudyMissionStorage.today().where((r)=>r['done']==true).map((r)=>r['id'].toString()).toSet();
          final courseFilter=scoped?.courses.single.id;
          List<Map<String,dynamic>> currentSuggestions()=>StudyMissionStorage.suggestionsFor(day,advancedPlan:true,max:32,observedAt:at,selectedCourseId:courseFilter).where((r)=>!done.contains(r['id'].toString())&&(courseFilter==null||r['course_id']==courseFilter)).take(16).toList();
          final suggestions=currentSuggestions(),suggestionStamp=jsonEncode(suggestions);witnesses.add(()=>jsonEncode(currentSuggestions())==suggestionStamp);
          final lectures=LectureStorage.getLectures().map((l)=>l.toMap()).toList();final commitments=<List<int>>[if(cs is int&&ce is int)[cs,ce],if(step['commitments'] is List)for(final x in step['commitments'] as List)List<int>.from(x as List)];
          final preview=AcademicAutopilotM02.schedule(suggestions,lectures,day,at,step['minutes'] as int,availableStart:start,availableEnd:end,commitments:commitments);
          final blocks=AcademicM02Rules.maps(preview['blocks']);
          final alternative=step['alternative_minutes'];
          if(step['strategy_compare']==true||alternative is int){
            final comparison=step['strategy_compare']==true,recovery=comparison&&step['comparison_kind']!='priorities',budget=comparison?step['minutes'] as int:alternative as int;
            final deadlineRows=[...suggestions]..sort((a,b){final pa=(a['priority'] as int?)??0,pb=(b['priority'] as int?)??0;if(pa>=90||pb>=90)return pb.compareTo(pa);final da=DateTime.tryParse('${a['deadline_at']??''}'),db=DateTime.tryParse('${b['deadline_at']??''}');if(da==null&&db!=null)return 1;if(db==null&&da!=null)return -1;return da!=null&&db!=null?da.compareTo(db):pb.compareTo(pa);});final other=AcademicAutopilotM02.schedule(recovery?suggestions.where((r)=>r['catch_up']==true||r['task_kind']=='assignment'&&(DateTime.tryParse('${r['deadline_at']??''}')?.isBefore(at)??false)).toList():comparison?deadlineRows:suggestions,lectures,day,at,budget,availableStart:start,availableEnd:end,commitments:commitments);
            String describe(int budget,List<Map<String,dynamic>> rows){final scheduled=rows.fold<int>(0,(n,b)=>n+(b['end_minute'] as int)-(b['start_minute'] as int));return '$budget requested minutes: $scheduled scheduled; ${budget-scheduled} unscheduled. ${rows.isEmpty?'No feasible blocks.':rows.take(2).map((b){final t='${b['title']}';return t.length>60?t.substring(0,60):t;}).join('; ')+(rows.length>2?' +${rows.length-2} blocks':'')}';}
            final creditRows=[...suggestions];final units={for(final c in CourseStorage.getCourses())c.id:c.toMap()['units']};int weight(Map<String,dynamic> r){final u=units[r['course_id']];return u is int&&u>0?u:0;}creditRows.sort((a,b){final pa=(a['priority'] as int?)??0,pb=(b['priority'] as int?)??0;if(pa>=90||pb>=90)return pb.compareTo(pa);final x=weight(b).compareTo(weight(a));return x!=0?x:pb.compareTo(pa);});final credit=AcademicAutopilotM02.schedule(creditRows,lectures,day,at,budget,availableStart:start,availableEnd:end,commitments:commitments);final revisionRows=[...suggestions]..sort((a,b){final pa=(a['priority'] as int?)??0,pb=(b['priority'] as int?)??0;if(pa>=90||pb>=90)return pb.compareTo(pa);final ra=a['kind']=='m02_review'||a['kind']=='recall',rb=b['kind']=='m02_review'||b['kind']=='recall';return ra==rb?pb.compareTo(pa):ra?-1:1;});final revisionPlan=AcademicAutopilotM02.schedule(revisionRows,lectures,day,at,budget,availableStart:start,availableEnd:end,commitments:commitments);final creditLine=comparison?'\nCredit-priority (urgent deadlines retained): ${describe(budget,AcademicM02Rules.maps(credit['blocks']))}\nRecorded revision priority: ${describe(budget,AcademicM02Rules.maps(revisionPlan['blocks']))}':'';
            answer='Review-only alternatives in the same saved timetable, availability and commitments:\n${comparison?'Current priorities: ':''}${describe(step['minutes'] as int,blocks)}\n${recovery?'Recorded missed missions / overdue assignments: ':comparison?'Deadline-first: ':''}${describe(budget,AcademicM02Rules.maps(other['blocks']))}$creditLine\nMore scheduled time does not imply higher grades. Choose a feasible option in Academic Planner; no plan was saved.';
          }else {
            answer=blocks.isEmpty?'No feasible study blocks from the current local records. ${AcademicAutopilotM02.reviewCoverage(preview,step['minutes'] as int)} Adjust your available time or add tasks.':'${code!=null?"Course-scoped preview for $code; all saved timetable entries still apply.\n":""}Review only — based on saved availability and local records:\n${AcademicAutopilotM02.reviewCoverage(preview,step['minutes'] as int)}\n${blocks.take(10).map((b)=>'${AcademicActionsM36B.clock(b['start_minute'] as int)}–${AcademicActionsM36B.clock(b['end_minute'] as int)} · ${b['title']}').join('\n')}\nOpen Academic Planner to review and confirm changes.';
          }
        }
      }
      current();if(answer==null||answer.isEmpty)throw StateError('Local task could not be verified. No combined response was saved.');
      answers.add(reviewed==null&&answer.length>1250?'${answer.substring(0,1250)}… Open the feature for more.':answer);
    }
    if(mixedData!=null){
      await v.requireCurrent(()=>_guard(n));current();verifyWitnesses();if(!documentsCurrent())throw StateError('Local material changed.');
      final payload=mixedData,hit=sourceHit;final fingerprint=jsonEncode({'account':account,'chat':id,'mixed':q,'residual':payload});
      if(_pendingRequestFingerprint!=fingerprint){_pendingRequestFingerprint=fingerprint;_pendingRequestId=AuthApi.newIdempotencyKey();}
      void sourceCurrent(){current();verifyWitnesses();if(!documentsCurrent()||consentedCourseStamp!=null&&courseSnapshot()!=consentedCourseStamp)throw StateError('Local material changed.');}
      final preview=[...answers.indexed.where((r)=>steps[r.$1]['kind']!='unresolved').map((r)=>r.$2),?documentOutput].join('\n\n');
      setState((){unsaved='Local read-only results · remaining explanation pending; not saved.\n\n$preview';unsavedPremium=false;});
      try{final sourceBox=hit==null?null:await LessonNotesStorage.openMaterials();sourceCurrent();void checkSource(){sourceCurrent();if(hit!=null&&!LessonNotesStorage.generationPassageCurrent(sourceBox!,account,scope,hit))throw StateError('Source changed.');}
        checkSource();final reply=await _chatTurn(n,turn:payload,beforeSend:checkSource,sourceReuseScope:hit==null?null:jsonEncode(['m50c-source-witness',id,hit,courseWitness]));current();await _refresh(n);checkSource();if(reply['usage'] is! Map)throw StateError('Invalid remaining response authorization.');mixedReply=reply;
        mixedText=hit==null?LogicalRouteM50A.residualAnswer(reply,plus:paid):LogicalRouteM50A.groundedResidual(reply,hit['text'] as String,hit['passage_sha256'] as String,(s,e,o){AcademicDocumentIndexR214.evidenceLocation(s,e,o);},plus:paid);
        setState(()=>usage=Map<String,dynamic>.from(reply['usage'] as Map));
      }catch(_){if(_guard(n)){try{sourceCurrent();setState(()=>unsaved='Local read-only results · remaining explanation unavailable; no additional turn submitted.\n\n$preview');}catch(_){setState(()=>unsaved=null);}}rethrow;}
      final index=steps.indexWhere((s)=>s['kind']=='unresolved');answers[index]=hit==null?(mixedText??'Remaining explanation rejected: unsupported evidence or inconsistent numerical claim.'):(mixedText==null?'Remaining source explanation rejected: no independently supported complete extract.':'Exact supported source extract is shown in the temporary source panel. No excerpt is saved in chat.');
      if(hit!=null&&mixedText!=null){final response=mixedReply;final loc=AcademicDocumentIndexR214.evidenceLocation(hit['text'] as String,response['evidence'] as String,response['evidence_start']);documentOutput='$sourceRef\nExact source extract (not independent factual verification; reviewed offsets ${(hit['start'] as int)+loc.start}–${(hit['start'] as int)+loc.end}): $mixedText';}
    }
    final answer=preference!=null?AcademicKnowledgeR299.preferenceAnswer(preference)!:'${List.generate(answers.length,(i)=>'${i+1}. ${answers[i]}').join('\n\n')}\n\n${mixedReply!=null?(sourceHit!=null?'Only the reviewed passage and remaining question were sent.':'Local records and calculations stayed on this device. Remaining explanation was handled separately.'):steps.any((s)=>{'unresolved','clarify'}.contains(s['kind'])||s['kind']=='handoff'&&!previews.any((p)=>p['target']==s['target']&&p['available']==true))?'Supported steps processed on this device. Unresolved steps were not executed.':'Processed on this device.'} Nothing was changed.';
    final single=steps.length==1&&steps.single['condition']!=false?steps.single:null;
    final intent=single?['kind']=='record'?single!['intent']:{'plan','clarify'}.contains(single?['kind'])?'autopilot':single?['kind']=='document'?'notes':null;
    final turn=<String,dynamic>{'question':q,'answer':answer,'intent':intent,'destination':intent,'premium':false,'generated':mixedReply?['generated']==true&&mixedText!=null,'minutes':single?['kind']=='plan'?single!['minutes']:null,'created':now};
    bool eligible(Map<String,dynamic> p){final target=p['target'];return {'jobs','gigs','internships','opportunities','scholarships'}.contains(target)?online&&paid&&_careerAllowed({'jobs','gigs','internships'}.contains(target)?'gigs':'opportunities'):online&&AuthApi.remoteFeatureEnabled(target=='study circles'?'circles':'connect');}
    if(previews.any((p)=>p['available']==true)){await _refresh(n);current();if(previews.any((p)=>p['available']==true&&!eligible(p)))throw StateError('Live career access changed.');final detail=[...answers,for(final p in previews.where((p)=>p['available']==true))'${p['target']}:\n${p['text']}'].join('\n\n');if(!await _confirmLiveM50A(n,detail,()=>previews.where((p)=>p['available']==true).every(eligible)))throw StateError('Review cancelled. A submitted turn may count toward your allowance.');current();await _refresh(n);current();if(previews.any((p)=>p['available']==true&&!eligible(p)))throw StateError('Live access changed.');}
    await v.requireCurrent(()=>_guard(n));current();verifyWitnesses();if(!documentsCurrent())throw StateError('Local material changed; search again.');
    final offlineExpiry=offlineOperation==null?null:await AcademicQuotaM24.requireCoreOffline(offlineOperation);current();verifyWitnesses();if(!documentsCurrent())throw StateError('Local material changed.');
    bool publishCurrent(){try{current();verifyWitnesses();return documentsCurrent()&&(reviewed==null||reviewed.expires>ReviewedKnowledgeR301.now())&&(offlineExpiry==null||offlineExpiry.isAfter(AuthApi.academicTrustedNow));}catch(_){return false;}}
    await _save(ChatHistoryR161.append(v.state,id,turn,now),n,extraGuard:publishCurrent);current();
    _pendingRequestId=null;_pendingRequestFingerprint=null;
    setState((){_turnPage=0;liveCareer=null;liveDrawing=null;visualChat=null;_clearLocalVisual();question.clear();excerpt.clear();consent=false;automaticConsent=false;useProgression=false;unsaved=null;if(practice!=null&&AuthApi.onlineSessionVerified&&AuthApi.currentPremiumAccess){guided=GuidedPracticeR228(practice['items'],plus:true,tutorialMode:tutorial!=null);guidedChat=id;guidedPlus=true;guidedLocal=true;guidedTutorial=tutorial!=null;guidedTutorialLevel=tutorial?['level'] as String?;if(tutorial!=null)guidedTopic=tutorial['topic'] as String;}if(starter!=null&&AuthApi.onlineSessionVerified&&AuthApi.currentPremiumAccess){guided=GuidedPracticeR228(starter['items'],plus:true,starterPrior:starterPrior);guidedChat=id;guidedPlus=true;guidedStarter=starter;guidedStarterPrior=starterPrior;guidedTopic=q;guidedTurnIndex=(ChatHistoryR161.chat(v.state,id)['turns'] as List).length-1;}if(documentTopic!=null&&documentsCurrent()){memoryQuery.text=documentTopic;memoryResult=documentOutput??'';if(sourcePracticeItems?.isNotEmpty==true&&AuthApi.onlineSessionVerified&&AuthApi.currentPremiumAccess){guided=GuidedPracticeR228(sourcePracticeItems!,plus:true,sourceClassification:sourceClassification);guidedLocalSourceRefs=sourcePracticeRefs;guidedChat=id;guidedPlus=true;final expiry=DateTime.now().millisecondsSinceEpoch+300000;guidedSourceCheck=(){if(vault!=v||selected!=id||AccountScope.id!=account||AuthApi.remoteAccessFingerprint!=authority||!AuthApi.onlineSessionVerified||!AuthApi.currentPremiumAccess||features.any((f)=>!AuthApi.remoteFeatureEnabled(f))||!documentsCurrent()||DateTime.now().millisecondsSinceEpoch>=expiry)throw StateError('Source practice access changed.');};}}});return true;
  }
  Future<void> _reviewStarterRevision(int n,String id,String q,Map<String,dynamic> review)async{
    if(review['valid']!=true)throw const FormatException('Use review my starter practice or plan my starter revision for 30 minutes (15–120 minutes), separately. Nothing was sent.');
    await AuthApi.requireProtectedStudyAccess();check(n);await _refresh(n);check(n);if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline||!AuthApi.onlineSessionVerified)throw const FormatException('Current online Plus access required for starter revision. Nothing was sent.');
    final v=vault!,snapshot=v.state,account=AccountScope.id,authority=AuthApi.remoteAccessFingerprint;
    bool allowed()=>_guard(n)&&vault==v&&selected==id&&AccountScope.id==account&&AuthApi.remoteAccessFingerprint==authority&&careerAccess&&AuthApi.onlineSessionVerified&&AuthApi.canOpenAdvancedAiOnline;
    void current(){if(!allowed()||!identical(v.state,snapshot)||question.text.trim()!=q)throw StateError('Starter revision access changed.');}
    current();await v.requireCurrent(()=>allowed());current();final fingerprint=jsonEncode({'account':account,'chat':id,'starter_revision':q,'revision':snapshot['revision']});if(_pendingRequestFingerprint!=fingerprint){_pendingRequestFingerprint=fingerprint;_pendingRequestId=AuthApi.newIdempotencyKey();}
    final result=await _chatTurn(n,turn:{'action':'local_turn'},beforeSend:current);current();await _refresh(n);current();
    if(result['local_authorized']!=true||result['account']!=account||result['paid']!=true||result['core_policy_revision'] is! int||result['usage'] is! Map)throw StateError('Invalid local turn authorization.');
    await AcademicQuotaM24.observeCorePolicy(result['core_policy_revision']);current();await v.requireCurrent(()=>allowed());current();
    final plan=ChatHistoryR161.starterRevision(snapshot,account,id,true,DateTime.now().millisecondsSinceEpoch,review['minutes'] as int?);final stamp=DateTime.now().millisecondsSinceEpoch;
    await _save(ChatHistoryR161.append(snapshot,id,{'question':q,'answer':ChatHistoryR161.starterRevisionPlaceholder,'intent':null,'destination':null,'premium':false,'generated':false,'minutes':null,'created':stamp},stamp),n,extraGuard:(){try{current();return true;}catch(_){return false;}});if(!allowed())throw StateError('Revision access changed.');
    _pendingRequestId=null;_pendingRequestFingerprint=null;setState((){question.clear();excerpt.clear();consent=false;automaticConsent=false;useProgression=false;_turnPage=0;unsaved=plan['text'] as String;unsavedPremium=true;usage=Map<String,dynamic>.from(result['usage'] as Map);});
  }
  Future<void> _send(int n,{bool generated=false,String mode='explain'})async{
    _clearGuided();unsaved=null;final v=vault!,id=selected,q=question.text.trim();if(id==null||q.isEmpty||q.length>300)return;
    if(!LogicalRouteM50A.instructionSafe(q))throw StateError('Unsupported academic instruction. Nothing was sent.');
    if(generated&&LogicalRouteM50A.correctionRequest(q))throw StateError('Use Logical AI for a local academic correction. Nothing was sent.');
    if(generated&&(LogicalRouteM50A.documentSummaryRequest(q)||AcademicKnowledgeR299.depthRequest(q)||AcademicKnowledgeR299.preferenceRequest(q)!=null))throw StateError('Use Logical AI for local summary or explanation depth. Nothing was sent.');
    if(generated&&LogicalRouteM50A.documentPairRequest(q))throw StateError('Use Logical AI for a local document comparison. Nothing was sent.');
    if(generated&&AcademicKnowledgeR299.practiceRequest(q))throw StateError('Use the local starter practice action. Nothing was sent.');if(generated&&AcademicKnowledgeR299.tutorialRequest(q))throw StateError('Use the local guided lesson. Nothing was sent.');if(generated&&AcademicNumericR211.practiceRequest(q))throw StateError('Use the local checked practice action. Nothing was sent.');
    if(generated&&AcademicNumericR211.disciplineRequest(q))throw StateError('Use the local Logical AI action for academic cases. Nothing was sent.');
    if(generated&&RegExp(r'^logic\s*:',caseSensitive:false).hasMatch(q))throw StateError('Use the local Logical AI action for explicit propositional logic. Nothing was sent.');
    if(AcademicVisualM40A.request(q)){if(generated)throw StateError('Use the local equation / plot / chart / diagram / timeline / concept map action. Nothing was sent.');await _renderLocalAcademicVisual(n);return;}
    if(ChatHistoryR161.size(v.state)>historyLimit-20000){setState(()=>error='Device history is nearly full. Export and explicitly delete conversations to free space.');return;}
    final last=ChatHistoryR161.last(v.state,id);final scopedPlan=LogicalRouteM50A.scopedPlanRequest(q,last);if(generated&&scopedPlan)throw StateError('Use Logical AI for a course-scoped study plan. Nothing was sent.');final starterRevision=ChatHistoryR161.starterRevisionRequest(q,last);
    if(starterRevision!=null){if(generated)throw const FormatException('Use Logical AI for private starter revision. Nothing was sent.');await _reviewStarterRevision(n,id,q,starterRevision);return;}
    if(!generated&&await _tryLocalM50A(n,q,id,last))return;
    if(LogicalRouteM50A.documentSummaryRequest(q)||AcademicKnowledgeR299.depthRequest(q)||AcademicKnowledgeR299.preferenceRequest(q)!=null)throw StateError('Local summary or explanation unavailable. Nothing was sent.');
    if(LogicalRouteM50A.correctionRequest(q))throw StateError('Local correction unavailable. Nothing was sent.');
    if(scopedPlan)throw StateError('Restate one course, study day and 15–240 minutes with a valid window. Nothing was sent.');
    if(!AuthApi.onlineSessionVerified){setState(()=>error='Connect to send unsupported local questions. Your saved local history remains available.');return;}
    final previous=ChatHistoryR161.requestContext(v.state,id,q,limit:contextLimit);
    var data=<String,dynamic>{'action':'ask','question':q,'previous':previous,if(automaticConsent&&!AcademicAssistantR90.recoveryRequest(q)) 'consent':true};
    if(generated&&AcademicAssistantR90.recoveryRequest(q))throw StateError('Use the local recovery review instead of generation.');
    if(generated){final source=excerpt.text.trim();if(!LogicalRouteM50A.instructionSafe(source))throw StateError('Unsupported reference instruction. Nothing was sent.');if({'visual','assess'}.contains(mode)&&(!careerAccess||!AuthApi.canOpenAdvancedAiOnline||source.isNotEmpty)){setState(()=>error='Current Plus access and a blank excerpt required.');return;}if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline||!generationReady||!consent||(source.isNotEmpty&&source.length<40)||source.length>2400){setState(()=>error='Check generation availability, optional excerpt and consent.');return;}if(!await _confirm('Send question?','Only your question and optional excerpt will be sent for safety screening and an unverified academic draft. No full conversation is uploaded.'))return;check(n);data={'action':'generate','excerpt':source,'question':q,'mode':mode,'consent':true};if(useProgression){if(mode!='assess'||!careerAccess||source.isNotEmpty)throw StateError('Practice history is for Plus formative assessment only.');final ratings=ChatHistoryR161.learningHistory(v.state,id,DateTime.now().millisecondsSinceEpoch);if(ratings.isEmpty)throw StateError('Rate at least one previous formative response first.');if(!await _confirm('Use recent self-ratings?','Only these self-ratings will be sent, not prior messages: ${ratings.join(", ")}'))return;check(n);if(selected!=id)throw StateError('Conversation changed.');data['progression']=ratings;}}
    if(!generated&&RegExp(r'^(?:research public sources|find public academic sources|verify citation)\s*:',caseSensitive:false).hasMatch(q)){
      await _refresh(n);check(n);
      if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline){setState(()=>error='Public academic research requires Plus.');return;}
      if(!await _confirm('Public academic research','Send only public search keywords or the DOI to the approved academic source provider (Crossref)? Do not include private student data. Claim text, documents and conversation are not sent to Crossref.'))return;
      check(n);if(selected!=id||question.text.trim()!=q)throw StateError('Conversation changed.');data['research_consent']=true;
    }
    final identity=data['action']=='ask'?{'action':'ask','question':q,'previous':previous,if(data['research_consent']==true)'research_consent':true}:data;
    final fingerprint=jsonEncode({'account':AccountScope.id,'chat':id,'turn':identity});
    if(_pendingRequestFingerprint!=fingerprint){_pendingRequestFingerprint=fingerprint;_pendingRequestId=AuthApi.newIdempotencyKey();}
    var result=await _chatTurn(n,turn:data);check(n);
    if(data['research_consent']==true){await _refresh(n);check(n);if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline)throw StateError('Research access changed; response not saved.');}
    if(!generated&&!AcademicAssistantR90.recoveryRequest(q)&&result['generation_offer']==true){
      await _refresh(n);check(n);
      if(generationReady&&await _confirm('Use academic generation?','Only this question is sent using your available allowance. No conversation history or excerpt is uploaded.')){
        check(n);if(selected!=id||question.text.trim()!=q)throw StateError('Conversation changed.');
        setState(()=>automaticConsent=true);data={...data,'consent':true};
        result=await _chatTurn(n,turn:data);check(n);
        if(result['generated']!=true)throw const FormatException('Academic generation unavailable.');
      }
    }
    if(generated&&result['generated']==false&&data['excerpt']==''&&{'explain','auto','practice'}.contains(mode)&&!data.containsKey('progression'))generated=false;
    if(!generated&&result['generated']==true){if(data['consent']!=true)throw const FormatException('Unexpected generation.');generated=true;mode='auto';data={...data,'excerpt':'','mode':mode};}
    if(selected!=id||question.text.trim()!=q)throw StateError('Conversation changed.');
    if(result['answer'] is! String||result['generated']!=generated)throw const FormatException('Invalid response.');
    if(generated){await _refresh(n);check(n);if(!AuthApi.onlineSessionVerified||!careerAccess||result['generation_tier']!='plus'||(careerAccess&&!AuthApi.canOpenAdvancedAiOnline))throw StateError('Academic generation access changed.');}
    liveDrawing=null;visualChat=null;_clearLocalVisual();if(result.containsKey('drawing')){if(!generated||!{'visual','auto'}.contains(mode))throw const FormatException('Unexpected visual response.');await _refresh(n);check(n);if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline)throw StateError('Visual access changed.');liveDrawing=AcademicVisualR182.validate(result['drawing']);visualChat=id;}else if(generated&&mode=='visual'){throw const FormatException('Drawing unavailable.');}
    var answer=result['answer'] as String;
    Map<String,dynamic>? localLookup;
    if(result.containsKey('local_action')){
      if(generated||data['action']!='ask'&&!(data['excerpt']==''&&{'explain','auto','practice'}.contains(mode)&&result['local_action'] is Map&&result['local_action']['kind']=='notes_find')||result['premium']==true)throw const FormatException('Unexpected action.');
      final a=AcademicActionsM36B.validate(result['local_action']);
      if({'notes_find','recall_find'}.contains(a['kind'])){localLookup=a;answer='Local study material lookup. Matching excerpts are shown separately and are not saved to chat. If no relevant passage is available, name the course title or exact topic, or optionally provide notes, a school PDF or an equation image.';}else{answer=await _executeLocalAction(a,n);check(n);}
    }
    if(generated&&data['excerpt']==''){if(result['verified']!=false||result['source_kind']!='general_knowledge'||result['source_sha256']!=null||result['evidence']!='')throw const FormatException('Invalid general knowledge response.');answer+='\nGeneral subject knowledge, not a verified syllabus or source.';}else if(generated){if(result['verified']!=false||result['evidence'] is! String||result['practice_question'] is! String||!(data['excerpt'] as String).contains(result['evidence'])||sha256.convert(utf8.encode(data['excerpt'] as String)).toString()!=result['source_sha256'])throw const FormatException('Invalid source evidence.');answer+='\nSource evidence: ${result['evidence']}${(result['practice_question'] as String).isEmpty?'':'\nPractice: ${result['practice_question']}'}';}
    else if(AcademicAssistantR90.recoveryRequest(q)&&!result.containsKey('local_action')&&result['premium']!=true&&({'mastery','catch_up'}.contains(result['intent'])||AcademicAssistantR90.recoveryReport(q)&&result['intent']==null)){
      await AuthApi.requireProtectedStudyAccess();check(n);await v.requireCurrent(()=>_guard(n));check(n);final authority=AuthApi.remoteAccessFingerprint;final local=await _localAnswer('mastery',q,null,n,recovery:true);check(n);if(authority!=AuthApi.remoteAccessFingerprint||selected!=id||question.text.trim()!=q)throw StateError('Recovery access changed.');if(local!=null)answer=local;
    }
    else if(!result.containsKey('local_action')&&result['destination']!=null&&result['intent'] is String&&result['premium']!=true){final intent=result['intent'] as String;final prior=previous==intent?last:null;final local=await _localAnswer(intent,q,prior,n);check(n);if(local!=null)answer=result['minutes']!=null?'$answer\n$local':local;}
    if(answer.isEmpty)throw const FormatException('Empty response.');if(answer.length>5000)answer=answer.substring(0,5000);
    if(result['premium']==true&&!_careerAllowed(result['intent'] as String?))throw StateError('Career access changed.');
    final nextGuided=generated&&result['practice_items']!=null&&data['excerpt']==''?GuidedPracticeR228(result['practice_items'],plus:careerAccess,prior:ChatHistoryR161.priorLearning(v.state,AccountScope.id,id,q,careerAccess,now)):null;
    final turnIndex=(ChatHistoryR161.chat(v.state,id)['turns'] as List).length;final turn=<String,dynamic>{'question':q,'answer':result['premium']==true?ChatHistoryR161.careerPlaceholder:answer,'intent':result['intent'],'destination':result['destination'],'premium':result['premium']==true,'generated':generated,'minutes':result['minutes'],'created':now};
    liveCareer=turn['premium']==true?{'id':id,'created':turn['created'],'answer':answer}:null;
    try{await _save(ChatHistoryR161.append(v.state,id,turn,now),n);_pendingRequestId=null;_pendingRequestFingerprint=null;}catch(_){if(_guard(n))setState((){unsaved=turn['premium']==true?ChatHistoryR161.careerPlaceholder:answer;unsavedPremium=turn['premium']==true;error='Response not saved here. Copy it before locking. Saved records were not intentionally removed. Reopen history if storage changed.';});return;}
    check(n);setState((){_turnPage=0;guided=nextGuided;guidedChat=id;guidedPlus=careerAccess;guidedTopic=q;guidedTurnIndex=turnIndex;if(localLookup?['kind']=='notes_find'||result['context_clarification']==true){question.text=q;}else{question.clear();}excerpt.clear();consent=false;automaticConsent=false;useProgression=false;unsaved=null;if(result['usage'] is Map)usage=Map<String,dynamic>.from(result['usage'] as Map);});
    if(localLookup!=null){final lookup=localLookup;check(n);setState(()=>memoryQuery.text=lookup['query'] as String);await _recallMemory(n,notesOnly:lookup['kind']=='notes_find',smartRecall:lookup['kind']=='recall_find');}
  }
  Future<void> _copy(String text,bool premium,String? intent,int n)async{await _refresh(n);check(n);if(premium&&!_careerAllowed(intent))return;await Clipboard.setData(ClipboardData(text:text));}
  Future<void> _report(Map t,int n)async{await _refresh(n);check(n);if(t['premium']==true&&!_careerAllowed(t['intent'] as String?))return;var message='AI response report:\n${t['answer']}';if(message.length>1500)message=message.substring(0,1500);if(!await _confirm('Report response to support?',message))return;check(n);await AuthApi.submitSupportTicket('ai_response',message);check(n);setState(()=>error='Report sent to authorised support reviewers.');}
  Future<void> _saveNote(Map<String,dynamic> turn,int n,{required bool study})async{
    if(turn['premium']==true||!AuthApi.remoteFeatureEnabled('smart_notes')||!AuthApi.remoteFeatureEnabled('courses')||(study&&!AuthApi.remoteFeatureEnabled('study')))return;
    await _refresh(n);check(n);await CourseStorage.initialize();await LessonNotesStorage.initialize();check(n);
    if(!AuthApi.onlineSessionVerified||!AuthApi.remoteFeatureEnabled('smart_notes')||!AuthApi.remoteFeatureEnabled('courses')||(study&&!AuthApi.remoteFeatureEnabled('study')))throw StateError('Smart Notes access changed.');
    final courses=CourseStorage.getCourses();if(courses.isEmpty){setState(()=>error='Add a course before saving a response.');return;}
    String? chosen;
    final q=turn['question'] as String,a=turn['answer'] as String;
    final content="${turn['generated']==true?'Campus AI · unverified draft. Review against your material.':'Campus AI · saved response'}\nQuestion: $q\n\n$a";
    if(!mounted)return;check(n);final accepted=await showDialog<bool>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:const Text('Save independent Smart Note'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[const Text('Choose the relevant course. This creates a separate local note; deleting this chat will not delete it.'),DropdownButtonFormField<String>(value:chosen,isExpanded:true,items:[for(final c in courses)DropdownMenuItem(value:c.id,child:Text('${c.code} · ${c.title}',overflow:TextOverflow.ellipsis))],onChanged:(v)=>update(()=>chosen=v)),SelectableText(content)])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:chosen==null?null:()=>Navigator.pop(ctx,true),child:Text(study?'Save and study':'Confirm local save'))])));
    if(accepted!=true)return;check(n);await _refresh(n);check(n);
    final matches=CourseStorage.getCourses().where((c)=>c.id==chosen).toList();if(matches.length!=1||!AuthApi.onlineSessionVerified||!AuthApi.remoteFeatureEnabled('smart_notes')||!AuthApi.remoteFeatureEnabled('courses')||(study&&!AuthApi.remoteFeatureEnabled('study')))throw StateError('Course or access changed.');final c=matches.single;
    final title='Campus AI: $q';
    final id=await LessonNotesStorage.save(title:title.length>120?title.substring(0,120):title,text:content,courseId:c.id,courseName:c.title,courseCode:c.code,beforeWrite:(){check(n);if(!AuthApi.onlineSessionVerified||!AuthApi.remoteFeatureEnabled('smart_notes')||!AuthApi.remoteFeatureEnabled('courses')||(study&&!AuthApi.remoteFeatureEnabled('study'))||!CourseStorage.getCourses().any((x)=>x.id==c.id))throw StateError('Course or access changed.');});
    check(n);setState(()=>error='Independent note saved on this device.');
    if(study&&mounted)await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>FocusStudyScreen(missionId:'notes::$id',title:c.title,courseId:c.id,initialNotes:content,initialTopic:title.length>120?title.substring(0,120):title)));
  }
  List<Widget> _recoveryActions(Map c,Map t){
    final turns=c['turns'] as List,index=turns.indexOf(t);if(index<0||t['generated']!=false||t['premium']!=false||c['archived']==true)return [];
    Map<String,dynamic>? prior(int i)=>i<0?null:Map<String,dynamic>.from(turns[i] as Map);
    final target=LogicalRouteM50A.recoveryContext(t['question'] as String,prior(index-1),earlier:prior(index-2));
    if(t['intent']=='mastery'&&target!=null&&target['code']!=''){
      final code=target['code'] as String,minutes=target['minutes'] as int? ??25;
      return [if(AuthApi.remoteFeatureEnabled('academic_coach'))TextButton(onPressed:busy?null:()=>_run((n)=>_openRecoveryCourse(code,minutes,0,n)),child:Text('Review $code study plan · $minutes min')),if(AuthApi.remoteFeatureEnabled('academic_coach'))TextButton(onPressed:busy?null:()=>_run((n)=>_openRecoveryCourse(code,minutes,1,n)),child:Text('Review $code learning evidence')),if(AuthApi.remoteFeatureEnabled('recall'))TextButton(onPressed:busy?null:()=>_run((n)=>_openRecoveryCourse(code,minutes,2,n)),child:Text('Open $code Smart Recall'))];
    }
    if(!AcademicAssistantR90.recoveryRequest(t['question'] as String))return [];
    return [if(AuthApi.remoteFeatureEnabled('academic_coach'))TextButton(onPressed:busy?null:()=>_run((n)=>_destination('mission',n,minutes:25)),child:const Text('Review Daily Missions')),if(AuthApi.remoteFeatureEnabled('exam_rescue'))TextButton(onPressed:busy?null:()=>_run((n)=>_destination('catch_up',n,minutes:25)),child:const Text('Review Catch-Up')),if(AuthApi.remoteFeatureEnabled('recall'))TextButton(onPressed:busy?null:()=>_run((n)=>_destination('recall',n)),child:const Text('Open Smart Recall'))];
  }
  Future<void> _openRecoveryCourse(String code,int minutes,int view,int n)async{
    final owner=AccountScope.id,chat=selected;await _refresh(n);check(n);
    if(AccountScope.id!=owner||selected!=chat||!AuthApi.remoteFeatureEnabled('courses')||!AuthApi.remoteFeatureEnabled(view==2?'recall':'academic_coach')||(view==0&&(!AuthApi.remoteFeatureEnabled('planner')||!AuthApi.remoteFeatureEnabled('timetable'))))throw StateError('Course or study access changed.');
    await CourseStorage.initialize();check(n);final selection=AcademicContextM36A.select('review my academic recovery for $code',CourseStorage.getCourses());
    if(AccountScope.id!=owner||selected!=chat||selection.error!=null||!selection.scoped||selection.courses.length!=1)throw StateError('Select one current course before continuing.');
    final id=selection.courses.single.id;final Widget page=view==2?RecallHistoryScreen(initialCourseId:id):AcademicCoachM02(initialCourseId:id,initialTab:view,confirmAssistantPlan:true,initialMinutes:minutes);
    _lock();if(mounted)await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>page));
  }
  Future<void> _destination(String intent,int n,{int minutes=60})async{
    await _refresh(n);check(n);if({'gigs','opportunities'}.contains(intent)&&!_careerAllowed(intent))return;
    final feature=switch(intent){'courses'=>'courses','timetable'=>'timetable','tasks'=>'planner','cgpa'=>'cgpa','mission'||'autopilot'||'tomorrow'||'mastery'||'forecast'=>'academic_coach','rescue'||'catch_up'||'mistakes'=>'exam_rescue','recall'=>'recall','practice'=>'questions','notes'=>'smart_notes','worklife'=>'worklife','competitions'||'events'=>'connect','gigs'=>'gigs','opportunities'=>'opportunities',_=>null};
    if(feature==null||!AuthApi.remoteFeatureEnabled(feature))return;
    final Widget page=switch(intent){'courses'=>const CoursesScreen(),'timetable'=>const LectureTimetableScreen(),'tasks'=>const AcademicPlannerScreen(),'cgpa'=>const CgpaSimulatorScreen(),'mission'||'autopilot'=>AcademicCoachM02(confirmAssistantPlan:true,initialMinutes:minutes),'tomorrow'=>AcademicCoachM02(initialTomorrow:true,confirmAssistantPlan:true,initialMinutes:minutes),'catch_up'=>AcademicIntelligenceM02(openRecovery:true,confirmAssistantPlan:true,initialMinutes:minutes),'rescue'=>AcademicIntelligenceM02(confirmAssistantPlan:true,initialMinutes:minutes),'mastery'=>const AcademicCoachM02(initialTab:1),'practice'=>const AcademicCoachM02(initialTab:2),'recall'=>const RecallHistoryScreen(),'mistakes'=>const AcademicIntelligenceM02(initialSection:1),'notes'=>const SmartNotesScreen(),'worklife'=>const WorkLifeToolsScreen056(),'competitions'=>const SponsoredChallengesR70(),'events'=>const CampusPromotedEventsR70(),'gigs'||'opportunities'=>const CampusCareer056(),'forecast'=>const AcademicReportScreen(),_=>throw StateError('Unknown destination')};
    _lock();if(mounted)await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>page));
  }
  String _generationUsageLabel(Map<String,dynamic> value){
    if(value['tier']=='plus'&&value['enabled']==true){
      return 'Generative AI: ${value['daily_remaining']}/${value['daily_limit']} today · ${value['monthly_remaining']}/${value['monthly_limit']} this month.';
    }
    if(value['tier']=='free'&&value['enabled']==true){
      return 'Free promotional generation: ${value['daily_remaining']}/${value['daily_limit']} today · ${value['monthly_remaining']}/${value['monthly_limit']} this month.';
    }
    if(value['tier']=='free')return 'Free promotional generation is currently disabled. Core academic tools remain available.';
    return 'Generative AI is not included in the current access entitlement.';
  }
  @override Widget build(BuildContext context){
    final v=vault;
    if(!permitted)return const Scaffold(body:Center(child:Text('Campus AI is unavailable under current access or competition restrictions.')));
    if(v==null)return Scaffold(appBar:AppBar(title:const Text('Campus AI'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Campus AI',steps:['Open a local encrypted conversation.','Ask an academic question or choose an authorized source.','Review any proposed feature change before confirming.','Archive older chats or export an encrypted copy to your storage. Lock history when finished. Clearing the view does not delete history.'])))),body:ListView(padding:EdgeInsets.fromLTRB(20,20,20,20+MediaQuery.paddingOf(context).bottom),children:[const Text('Your academic conversations stay encrypted on this device. Unpinned chats archive after the configured inactivity threshold (30 days by default), never automatically delete. Keep your own encrypted export; losing this device or uninstalling without a backup can erase your history.'),const SizedBox(height:16),FilledButton(onPressed:busy?null:()=>_run(_open),child:const Text('Open local conversations')),if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!)]));
    final matches=ChatHistoryR161.chats(v.state).where((c)=>c['id']==selected&&c['archived']!=true).toList();final c=matches.isEmpty?null:matches.first;
    final rows=ChatHistoryR161.search(v.state,search.text,premium:careerAccess&&(AuthApi.canOpenPaidOnline||AuthApi.canOpenCwic('opportunities/')));
    final chatPages={for(final archived in [false,true]) archived:AssistantPageM43C.window(rows.where((r)=>r['archived']==archived).toList(),archived?_archivePage:_activePage,pageSize:30)};
    final turns=c==null?null:AssistantPageM43C.window((c['turns'] as List).cast<Map<String,dynamic>>(),_turnPage,pageSize:20,newestFirst:true);
    final historyBytes=ChatHistoryR161.size(v.state);
    return Scaffold(appBar:AppBar(title:const Text('Campus AI'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Campus AI',steps:['Open a local encrypted conversation.','Ask an academic question or choose an authorized source.','Review any proposed feature change before confirming.','Archive older chats or export an encrypted copy to your storage. Lock history when finished. Clearing the view does not delete history.']))),actions:[IconButton(tooltip:'Private customer support',onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const SupportChatR182())),icon:const Icon(Icons.support_agent)),IconButton(tooltip:'Lock history',onPressed:_lock,icon:const Icon(Icons.lock_outline))]),body:ListView(padding:EdgeInsets.fromLTRB(16,16,16,16+MediaQuery.paddingOf(context).bottom),children:[
      Text(usage.isEmpty?'Offline or allowance status unavailable · history remains on this device.':'${usage['remaining']}/${usage['limit']} core messages remaining · resets ${usage['reset_date']} (Lagos time).'),
      if(usage['generation'] is Map)...[Text(_generationUsageLabel(Map<String,dynamic>.from(usage['generation'] as Map)))],
      Text('Local history: ${(historyBytes/1024).ceil()} KiB / ${historyLimit~/1024} KiB. ${historyBytes>historyLimit*.8?'Export before storage fills.':''}'),
      Wrap(spacing:8,children:[FilledButton.icon(onPressed:busy?null:()=>_run(_new),icon:const Icon(Icons.add),label:const Text('New Chat')),OutlinedButton.icon(onPressed:busy?null:()=>_run(_export),icon:const Icon(Icons.download_outlined),label:const Text('Encrypted export'))]),
      TextField(controller:search,onChanged:(_)=>setState((){_activePage=0;_archivePage=0;}),maxLength:100,decoration:const InputDecoration(labelText:'Search conversations')),
      ExpansionTile(title:const Text('Recall saved study material locally'),children:[const Text('Search your saved conversations, reviewed Smart Notes and authorized, prepared My Documents passages. Results are excerpts, not verified answers, and are never uploaded or automatically saved to chat.'),TextField(controller:memoryQuery,maxLength:100,onChanged:(_)=>setState((){memoryRevision++;if(guidedSourceCheck!=null)_clearGuided();memoryResult='';}),decoration:const InputDecoration(labelText:'Topic or phrase')),Wrap(children:[FilledButton(onPressed:busy?null:()=>_run(_recallMemory),child:const Text('Find locally')),if(generationReady)TextButton(onPressed:busy?null:()=>_run(_generateFromDocument),child:const Text('Ask using one document passage')),TextButton(onPressed:()=>setState(_clearMemory),child:const Text('Clear'))]), ]),if(memoryResult.isNotEmpty)Card(child:Padding(padding:const EdgeInsets.all(12),child:SelectableText(memoryResult))),
      for(final archived in [false,true])ExpansionTile(initiallyExpanded:!archived,title:Text(archived?'Archived conversations':'Conversations'),children:[if(chatPages[archived]!.pageCount>1)_pageControls(chatPages[archived]!,(p){if(archived){_archivePage=p;}else{_activePage=p;}},label:archived?'Archive page':'Conversation page'),for(final item in chatPages[archived]!.items)ListTile(leading:Icon(item['pinned']==true?Icons.push_pin_outlined:Icons.chat_bubble_outline),title:Text(item['title'] as String),selected:item['id']==selected,onTap:busy?null:()=>_run((n)=>_reopen(item['id'] as String,n)),trailing:PopupMenuButton<String>(enabled:!busy,onSelected:(action)=>_run((n)=>_manage(item['id'] as String,action,n)),itemBuilder:(_)=>[const PopupMenuItem(value:'rename',child:Text('Rename')),PopupMenuItem(value:'pin',child:Text(item['pinned']==true?'Unpin':'Pin')),PopupMenuItem(value:'archive',child:Text(archived?'Reopen':'Archive')),const PopupMenuItem(value:'delete',child:Text('Delete'))]))]),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),if(busy)const LinearProgressIndicator(semanticsLabel:'Campus AI action in progress'),if(_receivedParts>0)Semantics(liveRegion:true,child:Text('Receiving completed response · $_receivedParts parts. Checking before display.')),if(_requestCancellation!=null)TextButton(onPressed:_cancelRequest,child:const Text('Cancel response')),
      if(c!=null)...[Text(c['title'] as String,style:Theme.of(context).textTheme.titleLarge),if(guided!=null&&guidedChat==selected)_guidedPanel() else ...[if(turns!.pageCount>1)_pageControls(turns,(p)=>_turnPage=p,label:'Turn page',newestFirst:true),for(final t in turns.items)Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('You'),Text(t['question'] as String),const Divider(),Text(t['generated']==true?'Campus AI · unverified draft':'Campus AI'),if(t['premium']==true&&!_careerAllowed(t['intent'] as String?))const Text('Live career results are not cached. Eligible Plus access is required to reopen the feature.')else ...[SelectableText(t['premium']==true&&liveCareer?['id']==selected&&liveCareer?['created']==t['created']?liveCareer!['answer'] as String:t['answer'] as String),if(careerAccess&&t['starter_evidence'] is Map)Text('Saved local starter practice: ${(t['starter_evidence']['outcomes'] as List).where((x)=>x=='first').length}/${(t['starter_evidence']['outcomes'] as List).length} unaided first matches.'),if(t['learning_evidence'] is Map&&t['learning_evidence']['plus']==careerAccess)Text(GuidedPracticeR228.learningSummary((t['learning_evidence']['items'] as List).map((x)=>Map<String,dynamic>.from(x as Map)))['advice'] as String),Wrap(spacing:8,children:[if(careerAccess&&AuthApi.canOpenAdvancedAiOnline&&(AcademicKnowledgeR299.studyPrompt(Map<String,dynamic>.from(t as Map))!=null||t['starter_evidence'] is Map))TextButton(onPressed:busy?null:()=>_run((n)async{await AuthApi.requireProtectedStudyAccess();check(n);await _refresh(n);check(n);if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline||selected!=c['id'])throw StateError('Practice access changed.');final prompt=AcademicKnowledgeR299.studyPrompt(Map<String,dynamic>.from(t as Map))??AcademicKnowledgeR299.practice(t['question'] as String)?['prompt'];if(prompt is String)_draftStarter(prompt);}),child:const Text('Draft concept practice')),if(identical(t,(c['turns'] as List).last)&&t['premium']!=true)TextButton(onPressed:busy?null:()=>setState((){final draft="Explain further: ${t['question']}";question.text=draft.length>300?draft.substring(0,300):draft;excerpt.clear();consent=false;automaticConsent=false;useProgression=false;error='Edit the follow-up before sending. No previous answer has been sent.';}),child:const Text('Draft a follow-up')),TextButton(onPressed:busy?null:()=>_run((n)=>_copy(t['answer'] as String,t['premium']==true,t['intent'] as String?,n)),child:const Text('Copy')),TextButton(onPressed:busy?null:()=>_run((n)=>_report(t,n)),child:const Text('Report')),if(careerAccess&&AuthApi.canOpenAdvancedAiOnline&&ChatHistoryR161.followUp(t)!=null)...[Text('Self-rating: ${t['learning_rating']??'not rated'}'),for(final r in const {'again':'Need another explanation','developing':'Still practising','confident':'Confident'}.entries)TextButton(onPressed:busy?null:()=>_run((n)async{await _refresh(n);check(n);if(!careerAccess||!AuthApi.canOpenAdvancedAiOnline||selected!=c['id'])throw StateError('Current Plus access required.');final index=(c['turns'] as List).indexOf(t);final current=vault!;await _save(ChatHistoryR161.rateLearning(current.state,c['id'] as String,index,r.key),n);}),child:Text(r.value))],if(generationReady&&careerAccess&&AuthApi.canOpenAdvancedAiOnline&&ChatHistoryR161.followUp(t)!=null)TextButton(onPressed:busy?null:()=>_run((n)async{await _refresh(n);check(n);if(!generationReady||!careerAccess||!AuthApi.canOpenAdvancedAiOnline||selected!=c['id'])throw StateError('Current Plus generation access required.');final next=ChatHistoryR161.followUp(t);if(next==null)throw StateError('Practice suggestion unavailable.');setState((){question.text="${next['question']} Attempt: ";excerpt.clear();consent=false;automaticConsent=false;useProgression=false;});}),child:const Text('Continue suggested practice')),if(t['premium']!=true&&AuthApi.remoteFeatureEnabled('smart_notes'))... [TextButton(onPressed:busy?null:()=>_run((n)=>_saveNote(t,n,study:false)),child:const Text('Save to Smart Notes')),TextButton(onPressed:busy?null:()=>_run((n)=>_saveNote(t,n,study:true)),child:const Text('Study this'))],if(t['destination']=='notes'&&AuthApi.remoteFeatureEnabled('smart_notes'))TextButton(onPressed:busy?null:()=>_run((n)async{check(n);await AuthApi.requireProtectedStudyAccess();check(n);if(!AuthApi.remoteFeatureEnabled('smart_notes'))throw StateError('Document access changed.');if(!context.mounted)return;check(n);await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const SharedMaterials034e()));}),child:const Text('My Documents')),..._recoveryActions(c,t),if(t['destination'] is String)TextButton(onPressed:busy?null:()=>_run((n)=>_destination(t['destination'] as String,n,minutes:t['minutes'] as int? ?? 60)),child:Text({'mission','autopilot','tomorrow','catch_up','rescue'}.contains(t['destination'])?'Review plan and confirm':'Open feature'))])]])))],
      if(liveDrawing!=null&&visualChat==selected&&careerAccess&&AuthApi.canOpenAdvancedAiOnline)AcademicVisualPreviewR182(drawing:liveDrawing!),
      TextField(controller:question,maxLength:300,enabled:!busy,onChanged:(_)=>setState((){unsaved=null;automaticConsent=false;consent=false;useProgression=false;_imageResult='';_clearLocalVisual();if(guidedSourceCheck!=null)_clearGuided();}),decoration:const InputDecoration(labelText:'Ask Campus AI')),Wrap(spacing:6,children:[for(final prompt in ['Show my courses','Plan my study for tomorrow','How can I improve my CGPA?','Help me with recall','Review my academic recovery','research public sources: solar energy'])ActionChip(label:Text(prompt),onPressed:busy?null:()=>setState((){question.text=prompt;automaticConsent=false;}))]),CheckboxListTile(value:automaticConsent,onChanged:busy?null:(v)=>setState(()=>automaticConsent=v==true),title:const Text('Allow academic generation if needed for this question'),subtitle:const Text('Only the current question or unresolved part is sent. Resolved requests use Logical AI. Existing allowances apply.')),FilledButton(onPressed:busy?null:()=>_run(_send),child:const Text('Send')),
      if(AuthApi.onlineSessionVerified)OutlinedButton(onPressed:busy?null:()=>_run((n)async{if(!await _confirm('Prepare offline chat turns?','Reserve 3 turns from your current shared daily allowance. Unused turns expire at the next Lagos midnight or earlier access expiry; they are not refunded.'))return;check(n);final remaining=await AcademicQuotaM24.prepareCoreOffline();check(n);await _refresh(n);check(n);setState(()=>error='$remaining prepaid local chat turns available on this device.');}),child:const Text('Prepare 3 offline chat turns')),
      ExpansionTile(title:const Text('Local equations, graphs and diagrams (Plus)'),children:[
        const Text('Explicit logic: logic: (a | b); !a; therefore b. Use ! (not), & (and), | (or), -> (implies). Up to eight proposition names; counterexamples and inconsistent premises are reported. Use ordinary Logical AI send. This checks supplied propositions, not factual claims.'),
        ExpansionTile(title:const Text('Plus academic case examples'),children:[const Text('Copy an example into Ask Campus AI and change its named integers. Cases use stipulated facts only.'),const SelectableText('academic case: politics-majority; seats=109, yes=55, threshold=50'),const SelectableText('academic case: ir-game; cc_a=3, cc_b=3, cd_a=0, cd_b=5, dc_a=5, dc_b=0, dd_a=1, dd_b=1'),const SelectableText('academic case: history-witness; event=1960, first=1961, second=1970, independent=1, agreement=1'),const SelectableText('academic case: philosophy-definition; both=4, criterion_only=2, concept_only=1, neither=3'),const SelectableText('academic case: ethics-welfare; a1=10, a2=0, b1=4, b2=4'),const SelectableText('academic case: sociology-strata; a1=9, n1=10, b1=80, m1=100, a2=20, n2=100, b2=1, m2=10'),const SelectableText('academic case: psychology-trial; treatment=30, nt=50, control=10, nc=50, randomized=1'),const SelectableText('academic case: administration-capacity; backlog=100, arrivals=25, staff=4, rate=10, days=3'),const SelectableText('academic case: law-elements; element1=1, element2=-1, exception=0'),const SelectableText('academic case: religion-comparison; a_yes=3, a_total=4, b_yes=2, b_total=8'),const SelectableText('academic case: geography-density; population_a=1000, area_a=10, population_b=2000, area_b=50'),const SelectableText('academic case: agriculture-water; crop_mm=50, rain_mm=15, soil_mm=10, hectares=2, efficiency=50')]),
        const Text('For linked steps, try worked calculation: revenue=80*12; cost=650; profit=revenue-cost, then what if cost=700? This checks the supplied arithmetic. Enter an explicit command in Ask Campus AI: equation: y=x^2, or plot: y=x^2; x=-2..2; y=0..5, or chart: 2+3, 8/2, -1; chart: line; 2,4,3; chart: scatter; 1,2|3,4; chart: pie; 1,2,3, or table: Criterion | A | B; Cost | 3 | 4; Speed | High | Low, or concept map: subtext, or concept path: force to velocity, or diagram: Pump > Tank > Outlet (2–5 explicit labels), or timeline: 1960=Event one; 1963=Event two (2–6 supplied dates), or simulate: y=x^2; x=-2..2; y=0..5 or simulate: y=m*x; constants m=10; x=0..8; y=0..80. For source-grounded writing, try write an essay on federalism from my notes for POL101 or compare recorded viewpoints on federalism from my notes for POL101. Label note statements with the topic plus arguments, evidence, counterarguments, limitations, applications, facts, opinions or theories followed by a colon. No invented facts or citations. Named models: simulate: projectile; speed=20; angle=45; gravity=9.81 | simulate: decay; initial=100; half_life=10; duration=40 | simulate: rc; voltage=12; resistance=1000; capacitance=0.001; duration=5 | simulate: market-tax; demand_intercept=100; demand_slope=2; supply_intercept=10; supply_slope=1; max_tax=20 | simulate: break-even; fixed=100; price=10; variable=5; max_quantity=40. For checked practice use practice calculations: x*2; x=1,2,3. Current Plus access is checked online; preview computation and rendering stay on this device.'),
        OutlinedButton(onPressed:busy?null:()=>_run(_renderLocalAcademicVisual),child:const Text('Render locally')),
      ]),
      if(localAcademicVisual!=null&&localVisualChat==selected&&localVisualInput==question.text.trim()&&careerAccess&&AuthApi.canOpenAdvancedAiOnline)...[
          if(localAcademicVisual!['equation'] is String)SelectableText(localAcademicVisual!['equation'] as String),
          Text(localAcademicVisual!['message'] as String),
          if(localAcademicVisual!['summary'] is String)SelectableText(localAcademicVisual!['summary'] as String),
          if(localAcademicVisual!['table'] is Map<String,dynamic>) SingleChildScrollView(scrollDirection:Axis.horizontal,child:DataTable(columns:[for(final h in (localAcademicVisual!['table']['headers'] as List)) DataColumn(label:Text(h as String))],rows:[for(final row in (localAcademicVisual!['table']['rows'] as List)) DataRow(cells:[for(final cell in (row as List)) DataCell(SelectableText(cell as String))])])),
          if(localAcademicVisual!['drawing'] is Map<String,dynamic>)AcademicVisualPreviewR182(drawing:AcademicVisualM40A.simulationDrawing(localAcademicVisual!,_simulationIndex)??localAcademicVisual!['drawing'] as Map<String,dynamic>,notice:localAcademicVisual!['kind']=='concept graph'?'Recorded starter links, not causal claims. Temporary preview.':localAcademicVisual!['kind']=='diagram'?'Supplied connections only. Temporary educational sketch.':'Verified local samples, not a proof or certified measurement. Temporary preview.'),
          if(localAcademicVisual!['kind']=='concept graph')Wrap(children:[for(final node in (localAcademicVisual!['graph']['nodes'] as List))OutlinedButton(onPressed:busy?null:()=>_run((n)=>_selectConceptNode(n,node['name'] as String,node['discipline'] as String)),child:Text('Explore ${node['name']} (${node['discipline']})'))]),
          if(localAcademicVisual!['kind']=='simulate')... [Text(AcademicVisualM40A.simulationValue(localAcademicVisual!,_simulationIndex)??'Unsupported sample'),Wrap(children:[OutlinedButton(onPressed:busy||_simulationIndex==0?null:()=>_run((n)=>_selectSimulation(n,_simulationIndex-1)),child:const Text('Previous sample')),if(localAcademicVisual!['model']!=null)...[OutlinedButton(onPressed:busy||_simulationIndex==0?null:()=>_run((n)=>_selectSimulation(n,0)),child:const Text('Start')),OutlinedButton(onPressed:busy||_simulationIndex==40?null:()=>_run((n)=>_selectSimulation(n,40)),child:const Text('Midpoint')),OutlinedButton(onPressed:busy||_simulationIndex==80?null:()=>_run((n)=>_selectSimulation(n,80)),child:const Text('End'))],OutlinedButton(onPressed:busy||_simulationIndex==80?null:()=>_run((n)=>_selectSimulation(n,_simulationIndex+1)),child:const Text('Next sample'))])],
          TextButton(onPressed:busy?null:()=>setState(_clearLocalVisual),child:const Text('Clear preview')),
      ],
      _imagePanel(),
      if(generationReady)ExpansionTile(title:const Text('Academic tutoring and practice'),children:[const Text('For feedback, type your question followed by "Attempt:" and your own answer. The next practice question adapts to this attempt; no official grade is assigned.'),TextField(controller:excerpt,maxLength:2400,maxLines:5,enabled:!busy,onChanged:(_)=>setState((){consent=false;useProgression=false;}),decoration:const InputDecoration(labelText:'Optional excerpt (blank for general knowledge)')),CheckboxListTile(value:consent,onChanged:busy?null:(value)=>setState(()=>consent=value==true),title:const Text('I consent to sending my question and optional excerpt.')),FilledButton(onPressed:busy||!consent?null:()=>_run((n)=>_send(n,generated:true)),child:const Text('Generate explanation')),FilledButton(onPressed:busy||!consent?null:()=>_run((n)=>_send(n,generated:true,mode:'practice')),child:const Text('Generate practice questions')),if(careerAccess&&AuthApi.canOpenAdvancedAiOnline)...[CheckboxListTile(value:useProgression,onChanged:busy?null:(v)=>setState(()=>useProgression=v==true),title:const Text('Optional: use recent self-ratings for Plus assessment (no past messages sent).')),FilledButton(onPressed:busy||!consent?null:()=>_run((n)=>_send(n,generated:true,mode:'assess')),child:const Text('Review theory or calculation attempt (Plus)')),FilledButton(onPressed:busy||!consent?null:()=>_run((n)=>_send(n,generated:true,mode:'visual')),child:const Text('Generate educational drawing (Plus)'))]])else const Text('Optional generation requires eligible access, connectivity and reviewed capacity.'),
      if(unsaved!=null&&(!unsavedPremium||_careerAllowed(null)))... [const Text('Unsaved response · copy before locking'),SelectableText(unsaved!),OutlinedButton(onPressed:busy?null:()=>_run((n)=>_copy(unsaved!,unsavedPremium,null,n)),child:const Text('Copy unsaved response'))]
      ]else const Text('Choose a conversation or start a new one.')
    ]));
  }
}
