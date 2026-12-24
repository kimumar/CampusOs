/// Academic schedule policy; no model, provider or persistent background worker.
class AcademicReminderPolicyR183 {
  static const defaults = <String, List<int>>{
    'class': [60, 15], 'exam': [1440, 120],
    'assignment': [1440, 120], 'study': [30, 5],
  };
  static List<int> validate(String kind, List<dynamic> values) {
    if (!defaults.containsKey(kind) || values.length > 4 ||
        values.any((v) => v is! int || v < 1 || v > 10080)) {
      throw ArgumentError('Choose up to four reminder intervals from 1 to 10080 minutes.');
    }
    final result = values.cast<int>().toSet().toList();
    if (result.length != values.length) throw ArgumentError('Duplicate reminder interval.');
    result.sort((a,b) => b.compareTo(a));
    return List<int>.unmodifiable(result);
  }
  static List<int> read(String kind, dynamic raw) {
    if (!defaults.containsKey(kind)) throw ArgumentError('Unknown event type.');
    if (raw == null) return defaults[kind]!;
    if (raw is! List) return const [];
    try { return validate(kind, raw); } on ArgumentError { return const []; }
  }
  static List<MapEntry<int,DateTime>> schedule(String kind,DateTime event,DateTime now,List<int> leads) {
    return [for(final lead in validate(kind,leads))
      if(event.subtract(Duration(minutes:lead)).isAfter(now))
        MapEntry(lead,event.subtract(Duration(minutes:lead)))];
  }
  static bool criticalException(String kind,int lead,bool optedIn)=>optedIn&&kind=='exam'&&lead>0&&lead<=120;
  static String label(int lead) => lead % 1440 == 0 ? '${lead ~/ 1440} day(s)' : lead % 60 == 0 ? '${lead ~/ 60} hour(s)' : '$lead minutes';
}
