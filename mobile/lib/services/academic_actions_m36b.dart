import 'dart:convert';
import '../models/campus_course.dart';
import '../models/lecture_session.dart';

/// Bounded server-owned action descriptor; no dynamic callbacks or model text.
class AcademicActionsM36B {
  static const features={'task_complete':'planner','task_reschedule':'planner','lecture_move':'timetable','notes_find':'smart_notes','recall_find':'recall'};
  static const days=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
  static bool _text(Object? x,int min,int max)=>x is String&&x.trim().length>=min&&x.length<=max&&!x.codeUnits.any((c)=>c<32);
  static bool _int(Object? x,int min,int max)=>x is int&&x>=min&&x<=max;
  static bool _keys(Map a,Set<String> fields)=>a.length==fields.length&&fields.every(a.containsKey);
  static Map<String,dynamic> validate(Object? value){
    if(value is! Map||value['kind'] is! String||!features.containsKey(value['kind']))throw const FormatException('Unknown academic action');
    final a=Map<String,dynamic>.from(value),k=a['kind'];
    final ok=switch(k){
      'task_complete'=>_keys(a,{'kind','title'})&&_text(a['title'],1,100),
      'task_reschedule'=>_keys(a,{'kind','title','due_at'})&&_text(a['title'],1,100)&&_text(a['due_at'],20,40)&&RegExp(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$').hasMatch(a['due_at'] as String)&&DateTime.tryParse(a['due_at'] as String)!=null,
      'lecture_move'=>_keys(a,{'kind','code','old_day','day','start_minute','end_minute'})&&a['code'] is String&&RegExp(r'^[A-Z]{2,8}\d{3,4}[A-Z]?$').hasMatch(a['code'] as String)&&_int(a['old_day'],1,7)&&_int(a['day'],1,7)&&_int(a['start_minute'],0,1439)&&_int(a['end_minute'],1,1440)&&(a['start_minute'] as int)<(a['end_minute'] as int),
      'notes_find'||'recall_find'=>_keys(a,{'kind','query'})&&_text(a['query'],2,100),
      _=>false};
    if(!ok)throw const FormatException('Invalid academic action');return a;
  }
  static void requireMutationAuthority({required bool online,required bool feature,required bool sameAccount,required bool sameGeneration,required bool sameAuthority}){
    if(!online||!feature||!sameAccount||!sameGeneration||!sameAuthority)throw StateError('Action access changed.');
  }
  static bool same(Map a,Map b)=>a.length==b.length&&a.keys.every((k)=>b.containsKey(k)&&jsonEncode(a[k])==jsonEncode(b[k]));
  static String _code(String v)=>v.replaceAll(RegExp(r'\s+'),'').toUpperCase();
  static Map<String,dynamic>? task(Map<String,dynamic> action,List<Map<String,dynamic>> rows){
    final a=validate(action);if(!{'task_complete','task_reschedule'}.contains(a['kind']))throw const FormatException('Invalid task action');
    final matches=rows.where((r)=>r['deleted']!=true&&r['is_deleted']!=true&&r['id'] is String&&r['title'] is String&&(r['title'] as String).trim().toLowerCase()==(a['title'] as String).trim().toLowerCase()).take(2).toList();
    return matches.length==1?Map<String,dynamic>.from(matches.single):null;
  }
  static LectureSession? lecture(Map<String,dynamic> action,List<CampusCourse> courses,List<LectureSession> lectures){
    final a=validate(action);if(a['kind']!='lecture_move')throw const FormatException('Invalid lecture action');
    final selected=courses.where((c)=>_code(c.code)==a['code']).take(2).toList();if(selected.length>1)return null;
    final matches=lectures.where((l)=>!l.isDeleted&&l.day==a['old_day']&&(selected.isNotEmpty?l.courseId==selected.single.id:l.courseId.isEmpty&&_code(l.manualCourseCode)==a['code'])).take(2).toList();
    return matches.length==1?matches.single:null;
  }
  static String clock(int m)=>'${(m~/60).toString().padLeft(2,'0')}:${(m%60).toString().padLeft(2,'0')}';
  static DateTime nextRevision(String old,DateTime at){final prior=DateTime.tryParse(old);if(prior==null)throw StateError('Record revision unavailable.');return at.isAfter(prior)?at.toUtc():prior.toUtc().add(const Duration(microseconds:1));}
}
