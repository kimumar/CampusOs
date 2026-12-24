import 'academic_m02_rules.dart';

/// Explicit schedule-only projection; never upload original task/notes text,
/// source identifiers, completion state or automatic-plan configuration.
class SavedPlanMetadataR123 {
  static const slot='brain_saved_plan_r123';
  static Map<String,dynamic> project(Map<String,dynamic> plan){
    if(plan.isEmpty)return {};
    final generated=plan['refreshed_at']??plan['generated_at'];
    if(generated is! String||DateTime.tryParse(generated)==null)throw const FormatException('Invalid saved plan date');
    final days=AcademicM02Rules.maps(plan['days']);
    if(days.isEmpty||days.length>14)throw const FormatException('Invalid saved horizon');
    final result=<Map<String,dynamic>>[];
    String? previous;
    for(final day in days){
      final date=day['date'],scheduled=day['scheduled_minutes'],unused=day['unused_minutes'];
      if(date is! String||!RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(date)||DateTime.tryParse(date)==null||(previous!=null&&date.compareTo(previous)<=0)||scheduled is! int||unused is! int||scheduled<0||unused<0||scheduled+unused>240)throw const FormatException('Invalid saved capacity');
      previous=date;
      final blocks=<Map<String,dynamic>>[];
      for(final block in AcademicM02Rules.maps(day['blocks'])){
        final start=block['start_minute'],end=block['end_minute'];
        if(start is! int||end is! int||start<0||end>1440||end-start<15)throw const FormatException('Invalid saved time window');
        blocks.add({'start_minute':start,'end_minute':end});
      }
      blocks.sort((a,b)=>(a['start_minute'] as int).compareTo(b['start_minute'] as int));
      var total=0,last=0;
      for(final b in blocks){final start=b['start_minute'] as int,end=b['end_minute'] as int;if(start<last)throw const FormatException('Overlapping saved blocks');total+=end-start;last=end;}
      if(total!=scheduled||blocks.length>16)throw const FormatException('Saved plan totals disagree');
      result.add({'date':date,'capacity_minutes':scheduled+unused,'blocks':blocks});
    }
    return {'generated_at':generated,'days':result};
  }
}
