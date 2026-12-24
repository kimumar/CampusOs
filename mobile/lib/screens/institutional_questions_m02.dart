import 'academic_feature_r162.dart';
import '../services/academic_change056.dart';
import 'academic_allowances_m24.dart';
import '../widgets/remote_feature_gate_r36.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/course_storage.dart';
import '../services/academic_m02_rules.dart';
import '../services/academic_m02_storage.dart';
import '../services/revision_m02.dart';
import '../services/academic_quota_m24.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';

/// Online-only authorized course questions. Content/answers are not saved to disk.
class InstitutionalQuestionsM02 extends StatefulWidget {
  const InstitutionalQuestionsM02({super.key});
  @override State<InstitutionalQuestionsM02> createState()=>_InstitutionalQuestionsM02State();
}
class _InstitutionalQuestionsM02State extends State<InstitutionalQuestionsM02>{
  final epoch=AuthApi.sessionGeneration;
  bool busy=false,targeted=false;String? error;int course=0;int? next;
  String? localCourse;
  List<Map<String,dynamic>> courses=[],questions=[],results=[],catalogue=[];
  Map<String,int> answers={};
  bool get allowed=>epoch==AuthApi.sessionGeneration&&AuthApi.hasAcademicIntelligence&&AuthApi.remoteFeatureEnabled('questions');
  @override void initState(){super.initState();_run(()=>_load(0));}
  void check(){if(!allowed)throw StateError('Access changed; reopen this feature.');}
  Future<void> _run(Future<void> Function() action)async{
    if(busy||!allowed)return;setState((){busy=true;error=null;});
    try{check();await action();check();if(mounted)setState((){});}
    catch(e){if(mounted){setState(()=>error='Unable to complete the request. Check your connection, enrollment and practice allowance.');if(e is CampusAuthHttpException&&e.code=='free_quota_exhausted')showAcademicAllowanceNotice(context,e);}}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _load(int after)async{
    await CourseStorage.initialize();check();
    final r=await AuthApi.institutionalQuestionsM02(course:course,after:after);check();if(!mounted)return;
    courses=AcademicM02Rules.maps(r['courses']);catalogue=AcademicM02Rules.maps(r['questions']);questions=List.of(catalogue);targeted=false;next=r['next_after'] as int?;results=[];answers={};await _adapt();
  }
  Future<void> _adapt()async{
    final mapped=localCourse;
    if(course<=0||mapped==null||!CourseStorage.getCourses().any((c)=>c.id==mapped)){questions=List.of(catalogue);targeted=false;return;}
    final state=await AcademicM02Storage.read('practice',epoch);check();
    if(!mounted||mapped!=localCourse||answers.isNotEmpty||results.isNotEmpty)return;
    final ranked=RevisionM02.institutionalOrder(catalogue,RevisionM02.attempts(state),mapped,DateTime.now(),AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14));
    questions=targeted?ranked.take(5).toList():ranked;
  }
  Future<void> _submit()async{
    if(questions.isEmpty||results.isNotEmpty)return;
    final r=await AuthApi.scoreInstitutionalM02(questions.map((q)=>q['id'] as int).toList(),answers);check();if(!mounted)return;
    results=AcademicM02Rules.maps(r['results']);
    // Explicit local course mapping; no institution content is stored or shared.
    if(course>0&&localCourse!=null&&CourseStorage.getCourses().any((c)=>c.id==localCourse)){
      final state=await AcademicM02Storage.read('practice',epoch);check();
      final prior=AcademicM02Rules.maps(state['shared_attempts']);
      if(prior.length>=200){error='Result shown; shared practice history limit reached.';return;}
      final compact=RevisionM02.compactShared(r,{course:localCourse!},DateTime.now());
      if(!await AcademicM02Storage.replaceIfCurrent('practice',state,{...state,'shared_attempts':[...prior,compact]},epoch,allowAbsent:true)){error='Result shown; local history changed. No result overwritten.';return;}
      await AcademicChange056.refresh(generation:epoch,syncCloud:false);
    }
  }
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'questions',builder:_buildContent);
  Widget _buildContent(BuildContext context)=>Scaffold(appBar:AppBar(title: const Text('University question bank'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: 'University question bank access', steps: ['Complete verified academic membership and course mapping.', 'With verified academic access, select an available course.', 'Practise published questions and review your results.'])))),body:!allowed?const StudyAccessM08(message:'Verified academic access and enrollment required.'):StudyPageM08(children:[
    if(questions.isEmpty||results.isNotEmpty) OutlinedButton.icon(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicFeatureR162(origin:'mock'))),icon:const Icon(Icons.auto_awesome),label:const Text('AI practice helper (not official questions)')),
    const StudyHeroM08(title:'Practise with purpose',subtitle:'Explore published questions for your verified enrolled courses and learn from your answers.',icon:Icons.menu_book_outlined,eyebrow:'UNIVERSITY QUESTION BANK',tone:StudyToneM08.secondary),
    const SizedBox.shrink(),
    const Text('Owner-reviewed source and permission records. Questions can be withdrawn. Practice is not an official examination.'),
    if(busy)const LinearProgressIndicator(),if(error!=null)StudyNoticeM08(message:error!,error:true),
    if(courses.isNotEmpty)DropdownButtonFormField<int>(initialValue:course,isExpanded:true,decoration:const InputDecoration(labelText:'Enrolled course'),items:[const DropdownMenuItem(value:0,child:Text('All enrolled courses')),for(final c in courses)DropdownMenuItem(value:c['id'] as int,child:Text('${c['code']} · ${c['session']}'))],onChanged:busy?null:(v){if(v==null)return;course=v;localCourse=null;questions=[];results=[];answers={};next=null;_run(()=>_load(0));}),
    if(course>0)DropdownButtonFormField<String>(key:ValueKey(course),initialValue:localCourse,isExpanded:true,decoration:const InputDecoration(labelText:'Local course for mastery (optional)'),items:[const DropdownMenuItem<String>(value:null,child:Text('Do not save evidence')),for(final c in CourseStorage.getCourses())DropdownMenuItem(value:c.id,child:Text(c.code))],onChanged:busy||results.isNotEmpty||answers.isNotEmpty?null:(v){setState(()=>localCourse=v);_run(_adapt);}),
    if(localCourse!=null)...[const Text('Unresolved mistakes and due questions come first using your mapped local history. Choose a focused five-question practice or the full fetched set. All selected questions are scored by the server.'),if(catalogue.length>5&&answers.isEmpty&&results.isEmpty)SwitchListTile(title:const Text('Focused five-question practice'),value:targeted,onChanged:busy?null:(value){setState(()=>targeted=value);_run(_adapt);})],
    if(questions.isEmpty&&!busy)const StudyNoticeM08(message:'No published questions for this enrollment yet.',icon:Icons.library_books_outlined),
    if(questions.isNotEmpty&&results.isEmpty)StudyProgressM08(value:answers.length,target:questions.length,label:'${answers.length}/${questions.length} answered'),
    if(results.isEmpty)for(final q in questions)StudyPanelM08(title:'${q['course_code']} · ${q['topic']}',icon:Icons.quiz_outlined,children:[Text('${q['question']}',style:Theme.of(context).textTheme.titleMedium),Text('Source: ${q['source']}'),RadioGroup<int>(groupValue:answers['${q['id']}'],onChanged:(v){if(!busy&&v!=null)setState(()=>answers['${q['id']}']=v);},child:Column(children:[for(var i=0;i<(q['options'] as List).length;i++)RadioListTile<int>(title:Text('${(q['options'] as List)[i]}'),value:i,enabled:!busy)]))]),
    if(questions.isNotEmpty&&results.isEmpty)FilledButton(onPressed:busy?null:()=>_run(_submit),child:Text('Submit (${answers.length}/${questions.length} answered; skipped incorrect)')),
    if(results.isNotEmpty)...[const SizedBox.shrink(),StudyProgressM08(value:results.where((r)=>r['correct']==true).length,target:results.length,label:'${results.where((r)=>r['correct']==true).length}/${results.length} correct'),for(final r in results)ListTile(title:Text('${r['topic']} · ${r['correct']==true?'Correct':'Review'}'),subtitle:Text('Answer: ${(r['options'] as List)[r['correct_index'] as int]}\n${r['explanation']}'))],
    if(next!=null)OutlinedButton(onPressed:busy?null:()=>_run(()=>_load(next!)),child:const Text('Next question set')),
    OutlinedButton(onPressed:busy?null:()=>_run(()=>_load(0)),child:const Text('Refresh catalogue')),
  ]));
}
