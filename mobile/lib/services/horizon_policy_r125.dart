/// Pure bounded planning rules. A mission checkmark is not task completion.
class HorizonPolicyR125 {
  static String dateKey(DateTime day) => '${day.year.toString().padLeft(4,'0')}-${day.month.toString().padLeft(2,'0')}-${day.day.toString().padLeft(2,'0')}';
  static String identity(Object? id) {
    if(id is! String || id.length<13 || id.substring(10,12)!='::' || !RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(id.substring(0,10)))return '';
    return id.substring(12);
  }
  static bool oneOff(Map<String,dynamic> row) =>
      row['kind']=='task'&&!{'exam','test'}.contains(row['task_kind'])||row['kind']=='m02_rescue';
  /// Actual timed sessions and per-mission counters can represent the same work.
  /// Count the larger per-identity total, plus independent sessions, not both.
  static int usedToday(DateTime now,List<Map<String,dynamic>> missions,List<Map<String,dynamic>> sessions) {
    final today=dateKey(now), counters=<String,int>{}, timed=<String,int>{};
    for(final m in missions){
      final id=m['id'], n=m['minutes'];
      if(id is! String||!id.startsWith('$today::')||identity(id).isEmpty||n is! int||n<0)continue;
      final v=n.clamp(0,240).toInt();if(v>(counters[id]??0))counters[id]=v;
    }
    final seen=<String,Map<String,dynamic>>{},conflicting=<String>{};
    bool same(Map<String,dynamic> a,Map<String,dynamic> b)=>['mission_id','timed_minutes','finished_at','deleted','is_deleted','archived'].every((k)=>a[k]==b[k]);
    for(final s in sessions){final id=s['id'];if(id is! String||id.isEmpty)continue;final old=seen[id];if(old!=null&&!same(old,s))conflicting.add(id);seen[id]=s;}
    for(final s in seen.values){
      final id=s['id'], n=s['timed_minutes'];final finished=DateTime.tryParse('${s['finished_at']??''}')?.toLocal();
      if(id is! String||id.isEmpty||n is! int||n<=0||n>1440||finished==null||finished.isAfter(now)||dateKey(finished)!=today||s['deleted']==true||s['is_deleted']==true||s['archived']==true||conflicting.contains(id))continue;
      final m=s['mission_id'];final key=m is String&&m.startsWith('$today::')&&identity(m).isNotEmpty?m:'session::$id';
      timed[key]=((timed[key]??0)+n).clamp(0,240).toInt();
    }
    var used=0;
    for(final key in {...counters.keys,...timed.keys}){final a=counters[key]??0,b=timed[key]??0;used=(used+(a>b?a:b)).clamp(0,240).toInt();}
    return used;
  }
  /// A completed repeatable action gets two calendar days of spacing. A still
  /// open assignment/rescue may need more work later: only suppress the same
  /// day's completed mission, never infer that the underlying task is done.
  static List<Map<String,dynamic>> candidates(DateTime day,DateTime now,List<Map<String,dynamic>> rows,List<Map<String,dynamic>> history,Map<String,dynamic> previous) {
    final date=dateKey(day), today=dateKey(now), latest=<String,String>{}, doneToday=<String>{};
    for(final m in history){
      final id=m['id'];final key=identity(id);
      if(key.isEmpty||id is! String||m['done']!=true||m['version']!=2)continue;
      final d=id.substring(0,10);if(d.compareTo(today)>0)continue;
      if(d==today)doneToday.add(key);
      if(!latest.containsKey(key)||d.compareTo(latest[key]!)>0)latest[key]=d;
    }
    final missed=<String,String>{};final oldDays=previous['days'];
    if(oldDays is List){for(final d in oldDays.whereType<Map>().take(14)){
      final dayKey=d['date'], blocks=d['blocks'];if(dayKey is! String||!RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(dayKey)||blocks is! List)continue;
      for(final b in blocks.whereType<Map>().take(16)){
        final key=identity(b['id']),end=b['end_minute'];
        if(key.isEmpty||b['id'] is! String||!(b['id'] as String).startsWith('$dayKey::')||end is! int||end<0||end>1440)continue;
        final original=b['horizon_carry_from'];
        final carry=original is String&&original.compareTo(today)<=0?original:null;
        if(carry==null&&(dayKey.compareTo(today)>0||(dayKey==today&&end>now.hour*60+now.minute)))continue;
        final missedDay=carry??dayKey;
        if((latest[key]??'').compareTo(missedDay)>=0)continue;
        if(!missed.containsKey(key)||missedDay.compareTo(missed[key]!)>0)missed[key]=missedDay;
      }
    }}
    final yesterday=dateKey(DateTime(day.year,day.month,day.day-1));
    final result=<Map<String,dynamic>>[];
    for(final r in rows){
      final key=identity(r['id']);if(key.isEmpty||r['id'] is! String||!(r['id'] as String).startsWith('$date::')||r['done']==true)continue;
      if(date==today&&doneToday.contains(key))continue;
      if(!oneOff(r)&&(latest[key]??'').compareTo(yesterday)>=0)continue;
      final copy=Map<String,dynamic>.from(r);
      if(missed.containsKey(key)){final p=copy['priority'];if(copy['catch_up']!=true)copy['priority']=((p is int?p:0)+12).clamp(0,100).toInt();copy['catch_up']=true;copy['horizon_carry']=true;copy['horizon_carry_from']=missed[key];}
      result.add(copy);
    }
    result.sort((a,b){final p=((b['priority'] as num?)??0).compareTo((a['priority'] as num?)??0);return p!=0?p:'${a['id']}'.compareTo('${b['id']}');});
    return result;
  }
}
