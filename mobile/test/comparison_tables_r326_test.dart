import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
void main(){
 final rows=jsonDecode(File('../scripts/fixtures/comparison_tables_r326.json').readAsStringSync()) as List;
 for(final row in rows){test('Comparison ${row['q']}',(){final q=row['q'] as String;expect(AcademicVisualM40A.request(q),true);expect(AcademicVisualM40A.build(q)?['status'],'restricted');final r=AcademicVisualM40A.build(q,plus:true)!;if(row['denied']==true){expect(r['status'],'unsupported');expect(r['table'],isNull);return;}expect(r['status'],'ok');expect(r['table'],{'headers':row['headers'],'rows':row['rows']});expect(r['summary'],isNotEmpty);});}
}
