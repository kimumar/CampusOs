import '../services/document_storage_budget_m36a.dart';
import '../widgets/document_import_help_m36c.dart';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:pdfrx/pdfrx.dart';
import 'package:file_picker/file_picker.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import '../core/image_memory_r108.dart';
import '../services/account_scope.dart';
import '../services/academic_document_index_r214.dart';
import '../services/auth_api.dart';
import '../services/academic_quota_m24.dart';
import '../services/bounded_image_r123.dart';
import '../services/course_storage.dart';
import '../services/document_text_extractor.dart';
import '../services/document_image_bounds_r214.dart';
import '../services/photo_text_recognizer.dart';
import '../services/lesson_notes_storage.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'academic_allowances_m24.dart';
import 'recall_practice_screen.dart';

/// My Documents and the study-material picker are two views of the same
/// encrypted, account-scoped, device-only library. No upload endpoint.
class SharedMaterials034e extends StatefulWidget {
  const SharedMaterials034e({super.key,this.pickText=false,this.courseId});
  final bool pickText;
  final String? courseId;
  static const academicHelp='Academic documents uploaded here can be used by Campus AI and Smart Recall to serve you better, personalize your learning and help you prepare for tests and examinations.';
  static const privacyHelp='Your original documents remain on your device. Advanced AI assistance may use relevant extracted passages only with your permission.';
  @override
  State<SharedMaterials034e> createState()=>_SharedMaterials034eState();
}
class _SharedMaterials034eState extends State<SharedMaterials034e> {
  late final Future<Box<dynamic>> storage;
  final session=AuthApi.sessionGeneration,scope=AccountScope.generation;
  late final String owner;
  bool busy=false;
  bool largestFirst=false;
  String? duplicateKey;
  String sizeLabel(int n)=>n>=1024*1024?'${(n/(1024*1024)).toStringAsFixed(2)} MiB':'${(n/1024).toStringAsFixed(1)} KiB';
  String? feedback;
  @override void initState(){super.initState();owner=AccountScope.id;storage=LessonNotesStorage.openMaterials();}
  bool get allowed=>mounted&&AccountScope.active&&scope==AccountScope.generation&&AccountScope.id==owner&&!AuthApi.protectedStudyBlocked&&session==AuthApi.sessionGeneration&&AuthApi.remoteFeatureEnabled('smart_notes')&&AuthApi.hasUsableAccess&&AuthApi.account?['id'].toString()==owner;
  bool owns(dynamic key)=>key is String&&key.startsWith('$owner::')&&LessonNotesStorage.materialVisible(key);
  void guard(){if(!allowed)throw StateError('Document access changed.');}
  Future<void> run(Future<void> Function() action)async{
    if(busy||!allowed)return;
    setState((){busy=true;feedback=null;});
    try{await AuthApi.requireProtectedStudyAccess();guard();await action();}
    catch(e){if(mounted&&allowed){setState(()=>feedback=e is FormatException?e.message.toString():'Unable to complete the document action. Your saved original is unchanged.');if(e is CampusAuthHttpException&&e.code=='free_quota_exhausted')showAcademicAllowanceNotice(context,e);}}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> add(bool pdf)=>run(()async{
    final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:pdf?['pdf']:['png','jpg','jpeg'],withData:false,withReadStream:true);
    if(result==null)return;guard();final file=result.files.single;
    DocumentStorageBudgetM36A.checkImportSize(file.size,pdf);
    late Uint8List bytes;
    if(pdf){bytes=await DocumentTextExtractor.readPdfStream(file.readStream,file.size);}
    else{final stream=file.readStream;if(stream==null||file.size<=0||file.size>3*1024*1024)throw const FormatException('Select a JPEG or PNG up to 3 MB.');bytes=await boundedImageR123(stream,3*1024*1024);if(bytes.length!=file.size)throw const FormatException('File size changed while reading.');DocumentImageBoundsR214.validateForDecode(bytes);}
    guard();var duplicate=false;final key=await LessonNotesStorage.addMaterial(file.name,pdf,bytes,guard:guard,onDuplicate:()=>duplicate=true);guard();
    setState((){duplicateKey=duplicate?key:null;feedback=duplicate?'Identical original already saved. No additional storage used.':'Saved on this device. Choose Academic access and Prepare to use it for studying.';});
  });
  Future<void> classify(Box<dynamic> box,String key)=>run(()async{
    if(!owns(key))return;final row=box.get(key);if(row is! Map)return;
    await CourseStorage.initialize();guard();final courses=CourseStorage.getCourses();
    var academic=row['academic']==true,courseId=(row['course_id']??'').toString();if(!courses.any((c)=>c.id==courseId))courseId='';
    if(!mounted)return;guard();final approved=await showDialog<bool>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:const Text('Academic access'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[const Text('Only enable academic access for study materials. Keep identity, financial, medical and other sensitive personal documents private.'),CheckboxListTile(value:academic,onChanged:(v)=>update(()=>academic=v==true),title:const Text('Allow academic tools to use this document')),if(academic)DropdownButtonFormField<String>(initialValue:courseId,isExpanded:true,decoration:const InputDecoration(labelText:'Course (optional)'),items:[const DropdownMenuItem(value:'',child:Text('Independent study')),for(final c in courses)DropdownMenuItem(value:c.id,child:Text('${c.code} · ${c.title}',overflow:TextOverflow.ellipsis))],onChanged:(v)=>update(()=>courseId=v??''))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Save permission'))])));
    if(approved!=true)return;guard();await LessonNotesStorage.classifyMaterial(key,expectedRevision:row['revision'] is int?row['revision'] as int:0,academic:academic,courseId:courseId,guard:guard);guard();setState(()=>feedback=academic?'Academic access enabled. Prepare or rebuild the document to make it searchable.':'Academic access withdrawn. Extracted text and index removed.');
  });
  Future<void> prepare(Box<dynamic> box,String key)=>run(()async{
    if(!owns(key))return;final row=box.get(key);if(row is! Map||row['academic']!=true||row['revision'] is! int||row['bytes'] is! Uint8List)throw const FormatException('Enable academic access first.');
    final revision=row['revision'] as int,bytes=row['bytes'] as Uint8List;
    String? text;List<dynamic>? pages;
    // Recover a previously prepared and integrity-checked source after index
    // corruption or course changes. Otherwise re-extract from the original.
    if(row['text'] is String&&row['prepared_hash']==AcademicDocumentIndexR214.digest(row['text'] as String)){
      try{final saved=row['text'] as String,savedPages=row['pages'] is List?row['pages'] as List:null;AcademicDocumentIndexR214.build(saved,pages:savedPages);text=saved;pages=savedPages;}catch(_){/* Re-extract from the original. */}
    }
    if(text==null){if(row['pdf']==true){final extracted=await DocumentTextExtractor.extractPdfWithPages(bytes);text=extracted['text'] as String;pages=extracted['pages'] as List;}
      else{final ext=DocumentImageBoundsR214.validateForDecode(bytes);text=await PhotoTextRecognizer.extractFromBytes(bytes,ext,guard:guard);guard();await AcademicQuotaM24.use('ocr');}}
    guard();await LessonNotesStorage.prepareMaterial(key,revision,text,pages:pages,guard:guard);guard();setState(()=>feedback='Prepared locally. Campus AI and Smart Recall can find relevant passages. Review OCR and source text before relying on it.');
  });
  Future<String?> topic()async{
    String value='';return showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Find a study passage'),content:TextField(maxLength:100,autofocus:true,onChanged:(v)=>value=v,decoration:const InputDecoration(labelText:'Topic or phrase')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,value.trim()),child:const Text('Find'))]));
  }
  Future<void> useMaterial(Box<dynamic> box,String key,{bool recall=false})=>run(()async{
    if(!owns(key))return;final q=await topic();if(q==null)return;guard();
    await CourseStorage.initialize();guard();
    Set<String> courseIds()=>AuthApi.remoteFeatureEnabled('courses')?CourseStorage.getCourses().map((c)=>c.id).toSet():<String>{};
    final hits=LessonNotesStorage.materialExcerpts(box,owner,scope,query:q,documentKey:key,courseId:widget.pickText&&widget.courseId?.isNotEmpty==true?widget.courseId:null,allowedCourseIds:courseIds());
    if(hits.isEmpty){setState(()=>feedback='No matching authorized passage for this study context. Try a specific term, check course access or prepare the document again.');return;}
    final hit=hits.first,revision=hit['revision'] as int;
    bool sourceCurrent()=>allowed&&((hit['course_id']??'')==''||courseIds().contains(hit['course_id']))&&LessonNotesStorage.currentMaterial(box,owner,scope,key,revision);
    if(!sourceCurrent())return;
    if(recall){
      if(!AuthApi.hasAcademicIntelligence||!AuthApi.remoteFeatureEnabled('recall'))throw StateError('Smart Recall is unavailable.');
      await CourseStorage.initialize();guard();if(!sourceCurrent())return;
      // The route never saves source text or derived questions to recall storage.
      if(!mounted)return;guard();await Navigator.push(context,MaterialPageRoute<void>(builder:(_)=>RecallPracticeScreen(missionId:'document-local',topic:q,notes:'',courseId:hit['course_id'] as String,localSourceCurrent:sourceCurrent,localSourceRead:(){if(!sourceCurrent())throw StateError('Document access changed.');final fresh=LessonNotesStorage.materialExcerpts(box,owner,scope,query:q,documentKey:key,courseId:widget.pickText&&widget.courseId?.isNotEmpty==true?widget.courseId:null,allowedCourseIds:courseIds());if(fresh.isEmpty||fresh.first['revision']!=revision)throw StateError('Document access changed.');return fresh.first['text'] as String;})));
    }else{
      if(!mounted)return;guard();final use=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text('${hit['title']} · ${hit['page']==0?'extracted text':'page ${hit['page']}'}'),content:AnimatedBuilder(animation:Listenable.merge([LessonNotesStorage.changes,AuthApi.remotePolicyChanges,AuthApi.sessionEnded]),builder:(_,_)=>!sourceCurrent()?const Text('Document access changed.'):SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[SelectableText(hit['text'] as String),const SizedBox(height:8),const Text('Copy this passage into your current notes or study editor? This is an explicit, independent copy if you later save it as a note.')]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Use passage'))]));
      if(mounted&&use==true&&sourceCurrent())Navigator.pop(context,hit['text'] as String);
    }
  });
  void preview(Box<dynamic> box,String key){
    if(!allowed||!owns(key))return;
    Navigator.push(context,MaterialPageRoute<void>(builder:(_)=>AnimatedBuilder(animation:Listenable.merge([AuthApi.sessionEnded,AuthApi.remotePolicyChanges,LessonNotesStorage.changes]),builder:(_,_){
      if(!allowed||!owns(key)||!box.isOpen||!box.containsKey(key))return const Scaffold(body:Center(child:Text('Material access changed.')));
      final raw=box.get(key);if(raw is! Map||raw['bytes'] is! Uint8List)return const Scaffold(body:Center(child:Text('Unreadable original.')));
      final bytes=raw['bytes'] as Uint8List,name=(raw['name']??'My document').toString();
      try{if(raw['pdf']==true) {
        DocumentTextExtractor.validatePdf(bytes);
      } else {
        DocumentImageBoundsR214.validateForDecode(bytes);
      }}catch(_){return const Scaffold(body:Center(child:Text('Unsupported or corrupt original.')));}
      return Scaffold(appBar:AppBar(title:Text(name)),body:raw['pdf']==true?PdfViewer.data(bytes,sourceName:name):Center(child:InteractiveViewer(child:CampusStudyPreviewR108(bytes:bytes,edge:1800))));
    })));
  }
  Future<void> remove(String key)=>run(()async{
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Delete this document?'),content:const Text('The original, extracted text and index will be removed from this device. Independently saved notes that you explicitly copied are not deleted.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Delete'))]));
    if(confirmed!=true)return;guard();await LessonNotesStorage.deleteMaterial(key,guard:guard);guard();setState(()=>feedback='Document deleted. Future academic retrieval is blocked.');
  });
  @override Widget build(BuildContext context)=>RemoteFeatureGateR36(feature:'smart_notes',builder:_buildContent);
  Widget _buildContent(BuildContext context)=>Scaffold(
    appBar:AppBar(title:Text(widget.pickText?'Choose study material':'My Documents'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'My Documents',steps:['Save PDFs or JPEG/PNG images on your device.','Open Academic access, designate study materials and choose a course if applicable. Keep sensitive personal documents private.','Select Prepare to extract and index your study material locally.',SharedMaterials034e.academicHelp,SharedMaterials034e.privacyHelp,'Preview, change academic access, rebuild or delete your documents whenever needed.'])))),
    body:FutureBuilder<Box<dynamic>>(future:storage,builder:(context,snapshot){
      if(!allowed)return const Center(child:Text('Academic access is required.'));
      if(snapshot.hasError)return const Center(child:Text('Could not open the encrypted local documents.'));
      final box=snapshot.data;if(box==null)return const Center(child:CircularProgressIndicator());
      return ValueListenableBuilder<int>(valueListenable:LessonNotesStorage.changes,builder:(context,_,_){
        if(!allowed||!box.isOpen)return const Center(child:Text('Academic access changed.'));
        late final ({int bytes,int count,Map<String,int> sizes}) usage;
        try{usage=LessonNotesStorage.materialUsage(box,owner,scope);}catch(_){return const Center(child:Text('Unable to calculate local storage safely. Reopen the library.'));}
        final keys=usage.sizes.keys.where(owns).toList();
        if(largestFirst)keys.sort((a,b){final n=usage.sizes[b]!.compareTo(usage.sizes[a]!);return n!=0?n:a.compareTo(b);});
        final warning=DocumentStorageBudgetM36A.warningLevel(usage.bytes,usage.count);
        return ListView(padding:const EdgeInsets.all(16),children:[
        const StudyHeroM08(title:'Your documents',subtitle:'Save once. Prepare academic materials locally and reuse them for studying.',icon:Icons.folder_open,eyebrow:'MY DOCUMENTS'),const SizedBox(height:12),
        const Text(SharedMaterials034e.academicHelp),const SizedBox(height:6),const Text(SharedMaterials034e.privacyHelp),const SizedBox(height:12),
        Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          const Text('Managed device storage'),
          Text('${sizeLabel(usage.bytes)} of 64 MiB · ${usage.count} of 500 documents'),
          LinearProgressIndicator(value:(usage.bytes/DocumentStorageBudgetM36A.maxBytes).clamp(0.0,1.0).toDouble()),
          Text('${sizeLabel(DocumentStorageBudgetM36A.availableBytes(usage.bytes))} available · ${DocumentStorageBudgetM36A.availableDocuments(usage.count)} document slots'),
          const Text('Includes originals, extracted text, indexes and estimated encryption overhead; actual free device space may be lower.'),
          if(warning>0)Text(warning==95?'Storage is at least 95% full. Remove unused documents explicitly or import smaller files.':'Storage is at least 80% full. Consider smaller files.',style:TextStyle(color:Theme.of(context).colorScheme.error)),
          SwitchListTile(contentPadding:EdgeInsets.zero,title:const Text('Largest documents first'),value:largestFirst,onChanged:busy?null:(v)=>setState(()=>largestFirst=v)),
        ]))),
        const SizedBox(height:8),
        DocumentImportHelpM36C(enabled:!busy&&allowed),
        if(widget.pickText&&widget.courseId?.isNotEmpty==true)const Text('Passages used in this editor must match its selected course.'),
        Wrap(spacing:8,children:[OutlinedButton.icon(onPressed:busy?null:()=>add(true),icon:const Icon(Icons.picture_as_pdf),label:const Text('Add PDF')),OutlinedButton.icon(onPressed:busy?null:()=>add(false),icon:const Icon(Icons.image),label:const Text('Add image'))]),
        if(busy)const LinearProgressIndicator(),if(feedback!=null)Text(feedback!),
        for(final key in keys)if(box.get(key) is Map)Builder(builder:(context){final row=box.get(key) as Map,academic=row['academic']==true,prepared=row['index'] is Map&&row['text'] is String;return Card(child:Column(children:[ListTile(leading:Icon(row['pdf']==true?Icons.picture_as_pdf:Icons.image),title:Text((row['name']??'Document').toString()),subtitle:Text('${sizeLabel(usage.sizes[key]!)} managed${duplicateKey==key?' · identical original already saved':''}\n${!academic?'Private · not used by academic AI':prepared?'Academic · prepared (validated on retrieval)':'Academic · preparation required'}'),onTap:busy?null:()=>preview(box,key)),Wrap(spacing:4,children:[TextButton(onPressed:busy?null:()=>classify(box,key),child:const Text('Academic access')),if(academic)TextButton(onPressed:busy?null:()=>prepare(box,key),child:Text(prepared?'Rebuild':'Prepare')),if(academic&&prepared&&widget.pickText)TextButton(onPressed:busy?null:()=>useMaterial(box,key),child:const Text('Use passage')),if(academic&&prepared&&!widget.pickText&&AuthApi.remoteFeatureEnabled('recall'))TextButton(onPressed:busy?null:()=>useMaterial(box,key,recall:true),child:const Text('Smart Recall')),TextButton(onPressed:busy?null:()=>remove(key),child:const Text('Delete'))]) ]));}),
      ]);});
    }),
  );
}
