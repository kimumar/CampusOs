import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/course_storage.dart';
import '../services/lecture_storage.dart';
import '../services/academic_task_storage.dart';
import '../services/lesson_notes_storage.dart';
import '../services/study_session_storage.dart';
import '../services/recall_session_storage.dart';

class LocalSearch055n extends StatefulWidget {
  const LocalSearch055n({super.key});
  @override State<LocalSearch055n> createState()=>_LocalSearch055nState();
}
class _LocalSearch055nState extends State<LocalSearch055n> {
  final account=AuthApi.account?['id']?.toString();
  final generation=AuthApi.sessionGeneration;
  final input=TextEditingController();
  List<List<String>> results=[];
  String message='Search courses, timetable, tasks, notes and study history on this device.';
  bool get permitted=>account!=null && account==AuthApi.account?['id']?.toString() && generation==AuthApi.sessionGeneration && AuthApi.hasUsableAccess;
  @override void dispose(){input.dispose();super.dispose();}
  void search(){
    if(!permitted)return;
    final query=input.text.trim().toLowerCase();
    if(query.length<2){setState((){results=[];message='Enter at least two characters.';});return;}
    try {
      final found=<List<String>>[];
      void add(String type,String title,String details){
        if(found.length<100 && '$title $details'.toLowerCase().contains(query))found.add([type,title,details]);
      }
      final courses=CourseStorage.getCourses();
      final byId={for(final c in courses)c.id:c};
      for(final c in courses){add('Course',c.title,c.code);}
      for(final l in LectureStorage.getLectures()){
        final c=byId[l.courseId];add('Timetable',c?.title??l.manualCourseTitle,'${c?.code??l.manualCourseCode} • ${l.venue}');
      }
      for(final t in AcademicTaskStorage.all()){add('Task',(t['title']??'').toString(),'${t['kind']??''} • ${t['course_code']??''} • ${t['due_at']??''}');}
      for(final n in LessonNotesStorage.all()){add('Notes',(n['title']??'').toString(),(n['course_code']??'').toString());}
      for(final n in StudySessionStorage.all()){add('Study history',(n['topic']??'').toString(),'${n['course_code']??''} • ${n['timed_minutes']??0} minutes');}
      for(final n in RecallSessionStorage.all()){add('Recall session',(n['topic']??'').toString(),(n['course_code']??'').toString());}
      if(permitted)setState((){results=found;message=found.isEmpty?'No matching local records.':'${found.length} matching records (maximum 100).';});
    }catch(_){if(mounted)setState((){results=[];message='Local search is unavailable.';});}
  }
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'academic_search',builder:_buildContent);
  Widget _buildContent(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Search my academic records'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Search my academic records", steps: ["Enter a word from your saved academic records.", "Review the matching local results.", "Open the relevant record where available."])))),body:!permitted?const Center(child:Text('Verify academic access.')):ListView(padding:const EdgeInsets.all(16),children:[const StudyHeroM08(title: 'Find what you have learned', subtitle: 'Search your courses, tasks, notes and study history privately on this device.', icon: Icons.search_rounded, eyebrow: 'LOCAL SEARCH'),const SizedBox(height:12),TextField(controller:input,maxLength:80,onSubmitted:(_)=>search(),decoration:const InputDecoration(labelText:'Search locally')),FilledButton(onPressed:search,child:const Text('Search')),Text(message),for(final row in results)Card(child:ListTile(leading:const Icon(Icons.search),title:Text(row[1]),subtitle:Text('${row[0]} • ${row[2]}')))]));
}
