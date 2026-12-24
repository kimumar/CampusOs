import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r299.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';

void main(){
  test('shared humanities and education fixtures',(){
    final file=File('../scripts/fixtures/humanities_r335.json');
    final rows=jsonDecode(file.readAsStringSync()) as List;
    for(final r in rows){final q=r['q'] as String;
      final String? out=!LogicalRouteM50A.instructionSafe(q)?null:r['reason']==true?(LogicalRouteM50A.resolve(q,null)?.first['text'] as String?):(AcademicKnowledgeR299.lookup(q)??(AcademicKnowledgeR299.composition(q)?['answer'] as String?));
      if(r['match']==null){expect(out,isNull,reason:q);}else{expect(out,contains(r['match']),reason:q);}
    }
  });
  test('exact proportion comparisons do not establish population trends',(){
    final out=AcademicNumericR211.structuredComparison('compare 12 out of 20 with 5 out of 10')!;
    expect(out['difference_numerator'],20);expect(out['difference_denominator'],200);expect(out['higher'],'first');
    expect(AcademicNumericR211.structuredComparison('compare proportions: 1 of 0 vs 2 of 3')?['status'],'unsupported');
  });
}
