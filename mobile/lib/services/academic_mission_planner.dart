/// Pure, deterministic priority rules. Never invent a deadline or a topic.
class AcademicMissionPlanner {
  AcademicMissionPlanner._();

  static int urgency(DateTime deadline, DateTime now) {
    final days = DateTime(deadline.year, deadline.month, deadline.day)
        .difference(DateTime(now.year, now.month, now.day)).inDays;
    if (days < 0) return 100;
    if (days == 0) return 95;
    if (days == 1) return 90;
    if (days <= 3) return 75;
    if (days <= 7) return 55;
    return 0;
  }

  static List<Map<String, dynamic>> select(List<Map<String, dynamic>> candidates, {int max = 3}) {
    if (max <= 0) return [];
    final sorted = candidates.map((item) => Map<String, dynamic>.from(item)).toList()
      ..sort((a, b) {
        final score = ((b['priority'] as num?)?.toInt() ?? 0)
            .compareTo((a['priority'] as num?)?.toInt() ?? 0);
        if (score != 0) return score;
        final ad=DateTime.tryParse((a['deadline_at']??'').toString()),bd=DateTime.tryParse((b['deadline_at']??'').toString());
        if(ad!=null&&bd!=null&&ad!=bd)return ad.compareTo(bd);
        if(ad!=null&&bd==null)return -1;
        if(bd!=null&&ad==null)return 1;
        final credits=((b['course_units'] as num?)?.toInt()??0).compareTo((a['course_units'] as num?)?.toInt()??0);
        if(credits!=0)return credits;
        return (a['id'] ?? '').toString().compareTo((b['id'] ?? '').toString());
      });
    final selected = <Map<String, dynamic>>[];
    final used = <String>{};
    for (final candidate in sorted) {
      final id = (candidate['id'] ?? '').toString();
      if (id.isEmpty || !used.add(id)) continue;
      selected.add(candidate);
      if (selected.length >= max) break;
    }
    return selected;
  }
}
