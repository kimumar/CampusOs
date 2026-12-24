import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
 final rows=jsonDecode(File('../scripts/fixtures/argument_analysis_r334.json').readAsStringSync()) as List;
 for(final row in rows){test('argument ${row['q']}',(){final q=row['q'] as String;final r=AcademicNumericR211.propositionalQuestion(q)??AcademicNumericR211.naturalDeduction(q)!;expect(r['status'],row['status']);expect(LogicalRouteM50A.resolve(q,null)!.single['text'],r['message']);if(r['status']=='unsupported')return;expect(r['minimal_premises'],row['core']);expect(r['essential_premises'],row['essential']);final follow=row['follow'] as String,s=AcademicNumericR211.argumentScenario(q,follow)!;expect(s['hypothetical_status'],row['hypothetical']);expect(LogicalRouteM50A.resolve(follow,{'question':q,'generated':false,'premium':false,'answer':'forged'})!.single['text'],s['message']);expect(LogicalRouteM50A.resolve(follow,{'question':q,'generated':true,'premium':false}),isNull);expect(LogicalRouteM50A.resolve('Which premises are necessary?',{'question':q,'generated':false,'premium':false,'answer':'forged'})!.single['text'],r['message']);});}
}
