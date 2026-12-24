import 'academic_m02_rules.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'auth_api.dart';

/// Personal challenges: local records only, never payout or premium-grant proof.
class GrowthM03 {
  static const challenges={'consistency':(7,7,'7-day study consistency'),'comeback':(30,24,'30-day comeback'),'hours':(90,6000,'100-hour study challenge')};
  static DateTime _day(DateTime d)=>DateTime.utc(d.year,d.month,d.day);
  static String lagosDay(DateTime instant)=>AcademicM02Rules.day(instant.toUtc().add(const Duration(hours:1)));
  static DateTime _lagosDate(DateTime instant)=>DateTime.parse(lagosDay(instant));
  static void check(int epoch){if(epoch!=AuthApi.sessionGeneration||!AuthApi.hasUsableAccess)throw StateError('Account access changed.');}
  static Future<Map<String,dynamic>> read(int epoch)async{
    check(epoch);final key=AccountScope.key('m03::challenges');final box=await Hive.openBox<dynamic>('campus_academic_m02_v1');check(epoch);
    final raw=box.get(key);return raw is Map?Map<String,dynamic>.from(raw):{};
  }
  static Future<void> save(Map<String,dynamic> data,int epoch)async{
    check(epoch);final key=AccountScope.key('m03::challenges');final box=await Hive.openBox<dynamic>('campus_academic_m02_v1');check(epoch);await box.put(key,data);check(epoch);
  }
  static Map<String,int> progress(String id,DateTime start,DateTime now,List<Map<String,dynamic>> study,List<Map<String,dynamic>> recall){
    final spec=challenges[id];if(spec==null)throw ArgumentError('Unknown challenge');
    final begin=_day(start);final today=_day(_lagosDate(now));final seen=<String>{};var minutes=0,days=0;
    for(var i=0;i<spec.$1;i++){
      final date=DateTime.utc(begin.year,begin.month,begin.day+i);if(date.isAfter(today))break;
      final validStudy=study.where((s){final at=DateTime.tryParse('${s['finished_at']}');final key='${s['id']??''}';return at!=null&&!at.isAfter(now)&&lagosDay(at)==AcademicM02Rules.day(date)&&key.isNotEmpty&&seen.add(key);}).toList();
      final validRecall=recall.where((r){final at=DateTime.tryParse('${r['created_at']}');return at!=null&&!at.isAfter(now);}).toList();
      final e=AcademicM02Rules.dailyEvidence(AcademicM02Rules.day(date),validStudy,validRecall,calendarDay:lagosDay);
      minutes+=e['minutes']!;if(e['minutes']!>=25||e['recall']!>=1)days++;
    }
    return {'value':id=='hours'?minutes:days,'target':spec.$2,'ended':today.isBefore(DateTime.utc(begin.year,begin.month,begin.day+spec.$1))?0:1};
  }
  static String nextAction({required int courses,required int lectures,required Set<String> learningDays,required DateTime now}){
    if(courses==0)return 'Add your first course to organize your semester.';
    if(lectures==0)return 'Add your lecture timetable to plan around your classes.';
    if(!learningDays.contains(AcademicM02Rules.day(now)))return 'Start a manageable study session or recall exercise today.';
    return 'You recorded learning today. Review your next deadline or take a well-earned break.';
  }
}
