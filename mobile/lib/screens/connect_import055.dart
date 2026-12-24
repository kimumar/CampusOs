import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/academic_task_storage.dart';
import '../services/lecture_storage.dart';
import '../services/course_storage.dart';
import '../services/academic_change056.dart';
import '../models/lecture_session.dart';

/// Review every field; never infer a deadline or update a timetable silently.
class ConnectImport055 extends StatefulWidget {
  const ConnectImport055({super.key,required this.noticeId,required this.preview,required this.account});
  final int noticeId;
  final Map<String,dynamic> preview;
  final String account;
  @override State<ConnectImport055> createState()=>_ConnectImport055State();
}
class _ConnectImport055State extends State<ConnectImport055> {
  late final TextEditingController title;
  final code=TextEditingController(),venue=TextEditingController();
  String kind='assignment';
  int weekday=1;
  DateTime? due;
  TimeOfDay? start,end;
  bool busy=false;
  final session=AuthApi.sessionGeneration;
  bool get same=>session==AuthApi.sessionGeneration&&widget.account==AuthApi.account?['id']?.toString();
  @override void initState(){
    super.initState();title=TextEditingController(text:(widget.preview['title']??'').toString());
    final suggested=widget.preview['suggested_kind'];
    if(suggested is String&&['assignment','test','exam','lecture'].contains(suggested)){kind=suggested;}
    final suggestedCode=widget.preview['suggested_course_code'];
    if(suggestedCode is String){code.text=suggestedCode;}
    final proposed=widget.preview['suggested_deadline']??((kind=='test'||kind=='exam')?widget.preview['suggested_start']:null);
    if(proposed is String){final parsed=DateTime.tryParse(proposed)?.toLocal();if(parsed!=null&&parsed.isAfter(DateTime.now())){due=parsed;}}
  }
  @override void dispose(){title.dispose();code.dispose();venue.dispose();super.dispose();}
  Future<void> pickDue() async {
    final now=DateTime.now();final day=await showDatePicker(context:context,initialDate:now,firstDate:now,lastDate:now.add(const Duration(days:730)));
    if(day==null||!mounted)return;
    final time=await showTimePicker(context:context,initialTime:TimeOfDay.now());
    if(time!=null&&mounted)setState(()=>due=DateTime(day.year,day.month,day.day,time.hour,time.minute));
  }
  Future<void> pickTime(bool first) async {
    final value=await showTimePicker(context:context,initialTime:const TimeOfDay(hour:9,minute:0));
    if(value!=null&&mounted)setState((){if(first){start=value;}else{end=value;}});
  }
  Future<void> save() async {
    if(busy||!same||AuthApi.protectedStudyBlocked||!AuthApi.remoteFeatureEnabled('connect_integration')||widget.preview['review_only']==true)return;
    final name=title.text.trim();final course=code.text.trim();final place=venue.text.trim();
    final selectedKind=kind,selectedDay=weekday,selectedDue=due,selectedStart=start,selectedEnd=end;
    if(name.isEmpty||name.length>160|| (selectedKind=='lecture'?(course.isEmpty||selectedStart==null||selectedEnd==null||selectedStart.hour*60+selectedStart.minute>=selectedEnd.hour*60+selectedEnd.minute):(selectedDue==null||!selectedDue.isAfter(DateTime.now())))){
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Enter a title and confirm a future deadline or valid lecture times and course code.')));return;
    }
    final generation=AuthApi.sessionGeneration;
    setState(()=>busy=true);
    try {
      // Fetch authorization again after the user has edited the draft.
      final fresh=await AuthApi.cwic('connect/${widget.noticeId}/import-preview/');
      if(!mounted||!same||generation!=AuthApi.sessionGeneration||AuthApi.protectedStudyBlocked||!AuthApi.remoteFeatureEnabled('connect_integration'))return;
      if(fresh['review_only']==true||fresh['revision'] is! String||fresh['revision']!=widget.preview['revision']||fresh['announcement_id']!=widget.noticeId||fresh['source_text']!=widget.preview['source_text']||fresh['title']!=widget.preview['title']||fresh['course_id']!=widget.preview['course_id']){throw StateError('Announcement changed');}
      final matches=CourseStorage.getCourses().where((c)=>course.isNotEmpty && c.code.replaceAll(RegExp(r'\s+'),'').toUpperCase()==course.replaceAll(RegExp(r'\s+'),'').toUpperCase()).toList();
      final matched=matches.length==1?matches.first:null;
      bool added;
      if(selectedKind=='lecture'){
        final now=DateTime.now().toUtc();
        final from=selectedStart;final to=selectedEnd;
        if(from==null||to==null)throw StateError('Times missing');
        added=await LectureStorage.importNotice(widget.account,LectureSession(id:'connect_lecture_${widget.noticeId}',courseId:matched?.id??'',manualCourseCode:matched==null?course:'',manualCourseTitle:matched==null?name:'',day:selectedDay,startMinute:from.hour*60+from.minute,endMinute:to.hour*60+to.minute,venue:place,lecturer:'',createdAt:now,updatedAt:now));
      }else{
        final deadline=selectedDue;
        if(deadline==null)throw StateError('Deadline missing');
        added=await AcademicTaskStorage.importNotice(account:widget.account,noticeId:widget.noticeId,title:name,kind:selectedKind,dueAt:deadline,courseCode:course,courseId:matched?.id??'',courseName:matched?.title??'',details:'Imported from Campus Connect #${widget.noticeId}\n${fresh['source_text']}');
      }
      if(!mounted||!same||generation!=AuthApi.sessionGeneration)return;
      if(added) await AcademicChange056.refresh(generation: generation);
      if(!mounted||!same||generation!=AuthApi.sessionGeneration)return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(added?'Saved locally. Review your planner or timetable.':'Already imported, edited or archived; no record was overwritten.')));
      Navigator.of(context).pop();
    }catch(_){if(mounted&&same)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Import not completed. Check access, announcement changes and timetable conflicts.')));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'connect_integration',builder:_buildContent);
  Widget _buildContent(BuildContext context) =>Scaffold(appBar:AppBar(title:const Text('Confirm academic import'),bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: Align(alignment: Alignment.centerRight, child: const FeatureHelpM01(feature: "Confirm academic import", steps: ["Review the shared academic data.", "Confirm the title, type, course and dates.", "Tap Confirm and save locally; review your planner or timetable."])))),body:!same?const Center(child:Text('Sign in again.')):ListView(padding:const EdgeInsets.all(16),children:[
const StudyHeroM08(title:'Bring your class updates together',subtitle:'Review and confirm details before saving to your planner.',icon:Icons.playlist_add,eyebrow:'ACADEMIC IMPORT'),const SizedBox(height:12),
    Text((widget.preview['source_text']??'').toString()),
    const Text('Review the original announcement. Any suggested fields are drafts. A test start may be used as a personal reminder. Dates, course codes and recurrence must be confirmed by you.'),
    if(widget.preview['ambiguous']==true)const Text('The announcement has ambiguous or conflicting details. Confirm the correct details with your class before saving.'),
    TextField(controller:title,maxLength:160,enabled:!busy,decoration:const InputDecoration(labelText:'Title')),
    DropdownButton<String>(value:kind,items:[for(final k in ['assignment','test','exam','lecture'])DropdownMenuItem(value:k,child:Text(k))],onChanged:busy?null:(v){if(v!=null)setState(()=>kind=v);}),
    if(kind!='lecture')TextButton(onPressed:busy?null:pickDue,child:Text(due==null?'Select due date and time':due.toString())),
    if(kind!='lecture')TextField(controller:code,maxLength:40,enabled:!busy,decoration:const InputDecoration(labelText:'Course code (optional)')),
    if(kind=='lecture')...[
      const Text('Weekly recurring timetable entry. For a one-time event, use a task instead.'),
      TextField(controller:code,maxLength:40,enabled:!busy,decoration:const InputDecoration(labelText:'Course code')),
      TextField(controller:venue,maxLength:120,enabled:!busy,decoration:const InputDecoration(labelText:'Venue')),
      DropdownButton<int>(value:weekday,items:[for(var i=1;i<=7;i++)DropdownMenuItem(value:i,child:Text(['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][i-1]))],onChanged:busy?null:(v){if(v!=null)setState(()=>weekday=v);}),
      TextButton(onPressed:busy?null:()=>pickTime(true),child:Text(start?.format(context)??'Select start time')),
      TextButton(onPressed:busy?null:()=>pickTime(false),child:Text(end?.format(context)??'Select end time')),
    ],
    if(widget.preview['review_only']==true)const Text('This notice concerns a correction or cancellation. Review your existing planner or timetable manually. No new record can be imported.'),
    FilledButton(onPressed:busy||widget.preview['review_only']==true?null:save,child:Text(busy?'Checking access…':'Confirm and save locally')),
  ]));
}
