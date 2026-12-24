import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r299.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';

void main(){
  test('shared multidisciplinary and grounded route fixtures',(){
    final file=File('../scripts/fixtures/multidisciplinary_r336.json');
    final rows=jsonDecode(file.readAsStringSync()) as List;
    for(final r in rows){final q=r['q'] as String;
      final String? out=!LogicalRouteM50A.instructionSafe(q)?null:r['route']==true?(LogicalRouteM50A.resolve(q,null)?.first['answer_mode'] as String?):(AcademicKnowledgeR299.lookup(q)??(AcademicKnowledgeR299.composition(q)?['answer'] as String?));
      if(r['match']==null){expect(out,isNull,reason:q);}else{expect(out,contains(r['match']),reason:q);}
    }
  });
}
