import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
void main(){
  final now=DateTime.utc(2026,12,9,12);
  final memory=<String,dynamic>{'courses':[{'course_id':'a','course_code':'MEE 401','course_name':'Thermodynamics','status':'Revision attention','next_action':'Practise weak topics','weekly_minutes':30,'prior_week_minutes':60,'evidence_confidence':'Limited evidence','nearest_deadline':now.add(const Duration(days:2)).toIso8601String(),'reasons':['Unresolved difficulty']},{'course_id':'b','course_code':'MEE 403','course_name':'Fluid Mechanics','status':'Maintain routine','next_action':'Maintain spaced practice','weekly_minutes':90,'prior_week_minutes':80,'evidence_confidence':'Multiple scored questions'}],'topics':[{'course_id':'a','topic':'Entropy','weak':true},{'course_id':'b','topic':'Flow','weak':true}]};
  Map<String,dynamic> session(String id,DateTime time,int minutes,{String course='a'})=>{'id':id,'course_id':course,'finished_at':time.toIso8601String(),'timed_minutes':minutes};
  test('ordinary dialogue does not need a course, record lookup or model',(){
    for(final q in ['Hello!','Good morning','Thank you','I did bad in PHY 101 test today',"I'm tired of studying"]){final r=AcademicAssistantR90.answer(q,{});expect(r['message'],isNotEmpty);expect(r['route'],'');}
    expect(AcademicAssistantR90.conversationalText('Explain photosynthesis'),isNull);
    expect(AcademicAssistantR90.conversationalText('hello, show my courses'),isNull);
  });
  test('bounded device local conversational record composition',(){
    final rows=List.generate(21,(i)=>'Course $i');
    final text=AcademicAssistantR90.composeRecords('my courses','course',rows,more:true);
    expect(text,contains('20 courses'));expect(text,contains('limited view'));expect(text,isNot(contains('Course 20')));
    expect(AcademicAssistantR90.composeRecords('my tasks','task',[],more:false),contains('No task records'));
    expect(AcademicAssistantR90.composeRecords('my timetable','lecture',['Monday 09:00'],more:false,nextStep:'Check timetable'),contains('Check timetable'));
  });
  test('natural language uses current course and separates weak evidence',(){
    final r=AcademicAssistantR90.answer('Which topics need revision in MEE 401?',memory);expect(r['message'],contains('Entropy'));expect(r['message'],isNot(contains('Flow')));expect(r['route'],'mastery');
    expect(AcademicAssistantR90.answer('Why am I falling behind?',memory,selectedCourse:'b')['message'],contains('Fluid Mechanics'));
  });
  test('explicit follow-ups keep a current course, named courses override it',(){
    expect(AcademicAssistantR90.answer('And which topics need revision?',memory,previousCourse:'b')['message'],contains('Flow'));
    expect(AcademicAssistantR90.answer('And which topics need revision?',memory,previousCourse:'b')['message'],isNot(contains('Entropy')));
    expect(AcademicAssistantR90.answer('What should I study in MEE 401?',memory,previousCourse:'b')['course_id'],'a');
    expect(AcademicAssistantR90.answer('Why am I falling behind?',memory,previousCourse:'deleted')['route'],'');
  });
  test('follow-up requires scoped current course and does not expose other records',(){
    expect(AcademicAssistantR90.answer('Again',memory)['route'],'');
    expect(AcademicAssistantR90.answer('Repeat that',memory,previousCourse:'b',previousQuestion:'Which topics need revision?')['message'],contains('Flow'));
    expect(AcademicAssistantR90.answer('What about PHY 999?',memory,previousCourse:'b',previousQuestion:'Which topics need revision?')['route'],'');
    expect(AcademicAssistantR90.answer('Show another student records',memory,previousCourse:'b')['route'],'');
  });
  test('ambiguous course or deleted course requires clarification',(){
    expect(AcademicAssistantR90.answer('Study MEE 401 and MEE 403',memory)['route'],'');
    expect(AcademicAssistantR90.answer('What should I study?',memory,selectedCourse:'deleted')['route'],'');
    expect(AcademicAssistantR90.answer('Study MEE 401',memory,selectedCourse:'b')['route'],'');
  });
  test('no grade forecast or invented arbitrary answer',(){expect(AcademicAssistantR90.answer('Will I pass?',memory)['route'],'cgpa');expect(AcademicAssistantR90.answer('Explain quantum mechanics',memory)['route'],'');expect(AcademicAssistantR90.answer('What should I study?',{})['route'],'courses');});
  test('intervention needs subsequent genuine scoped activity and rejects duplicate feedback',(){
    final state=AcademicAssistantR90.begin({},'a',25,[],now,14,'1');
    expect(()=>AcademicAssistantR90.begin(state,'a',25,[],now,14,'2'),throwsStateError);
    final after=now.add(const Duration(days:1));
    expect(()=>AcademicAssistantR90.feedback(state,'1','helpful',[session('foreign',after,20,course:'b'),session('future',after.add(const Duration(days:1)),30)],after,14),throwsStateError);
    expect(()=>AcademicAssistantR90.feedback(state,'1','helpful',[session('short',after,1)],after,14),throwsStateError);
    final good=AcademicAssistantR90.feedback(state,'1','helpful',[session('s',after,25)],after,14);expect(AcademicAssistantR90.preferred(good,'a',after,14),isNull);
    expect(()=>AcademicAssistantR90.feedback(good,'1','helpful',[],after,14),throwsStateError);
  });
  test('repeated helpful trial personalizes only study duration, not priority or other courses',(){
    final after=now.add(const Duration(days:1)),later=now.add(const Duration(days:2));
    var state=AcademicAssistantR90.begin({},'a',25,[],now,14,'1');state=AcademicAssistantR90.feedback(state,'1','helpful',[session('s1',after,25)],after,14);
    state=AcademicAssistantR90.begin(state,'a',25,[],after,14,'2');state=AcademicAssistantR90.feedback(state,'2','helpful',[session('s2',later,25)],later,14);
    final rows=<Map<String,dynamic>>[{'kind':'study','course_id':'a','priority':40},{'kind':'task','course_id':'a','priority':95},{'kind':'study','course_id':'b','priority':40}];
    AcademicAssistantR90.enrich(rows,state,later,14);expect(rows.first['preferred_minutes'],25);expect(rows.first['priority'],40);expect(rows[1]['preferred_minutes'],isNull);expect(rows[2]['preferred_minutes'],isNull);
    expect(AcademicAssistantR90.preferred(state,'a',later.add(const Duration(days:15)),14),isNull);
  });
}
