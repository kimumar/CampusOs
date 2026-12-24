import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
 final rows=jsonDecode(File('../scripts/fixtures/natural_composition_r333.json').readAsStringSync()) as List;
 for(final row in rows){test('composition ${row['q']}',(){final q=row['q'] as String;final r=AcademicNumericR211.naturalDeduction(q);expect(r?['status'],row['status']);expect(LogicalRouteM50A.resolve(q,null)!.single['text'],r!['message']);});}
}
