import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_horizon_r103.dart';
import 'package:campusos_mobile/services/academic_revision_cache_r98.dart';

void main(){
  test('today capacity deducts unique actual completed and partial mission minutes',(){
    final day=DateTime(2026,12,10);
    final rows=<Map<String,dynamic>>[
      {'id':'2026-12-10::a','done':true,'minutes':30},
      {'id':'2026-12-10::a','done':true,'minutes':30},
      {'id':'2026-12-10::b','done':false,'minutes':40},
      {'id':'2026-12-09::c','done':true,'minutes':40},
    ];
    expect(AcademicHorizonR103.remainingAvailability(day,90,{'2026-12-11':45},rows),{'2026-12-10':20,'2026-12-11':45});
    expect(AcademicHorizonR103.remainingAvailability(day,90,{'2026-12-10':40},rows)['2026-12-10'],0);
  });
  test('revision cache clones nested sets',(){
    final original=<String,dynamic>{'topics':<String>{'a'}};
    final copy=AcademicRevisionCacheR98.cloneMap(original);
    (copy['topics'] as Set<String>).add('b');
    expect(original['topics'],{'a'});
  });
}
