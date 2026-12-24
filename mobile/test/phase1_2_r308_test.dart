import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
 test('checked practice variants and tier',(){const q='practice calculations: x^2+1; x=-2,0,3';expect(AcademicNumericR211.checkedPractice(q,plus:false)?['status'],'restricted');final p=AcademicNumericR211.checkedPractice(q,plus:true)!;expect(p['status'],'ok');expect((p['items'] as List).map((x)=>double.parse(x['answer'])),[5,1,10]);expect(GuidedPracticeR228(p['items'],plus:true).rows.length,3);});
 test('malformed or undefined practice is rejected',(){for(final q in ['practice calculations: x/0; x=1,2','practice calculations: x; x=1,01','practice calculations: x+y; x=1,2']) {
   expect(AcademicNumericR211.checkedPractice(q,plus:true)?['status'],'unsupported');
 }});
 test('percentage change limits',(){expect(AcademicNumericR211.structuredComparison('percentage change from 80 to 100')?['value'],25);expect(AcademicNumericR211.structuredComparison('percentage change from 0 to 100')?['status'],'unsupported');});
 test('simulation samples and current tier',(){const q='simulate: y=x^2; x=-2..2; y=0..5';expect(AcademicVisualM40A.build(q,plus:false)?['status'],'restricted');final s=AcademicVisualM40A.build(q,plus:true)!;expect(s['status'],'ok');expect(AcademicVisualM40A.simulationValue(s,40),'x = 0; y = 0');expect(AcademicVisualM40A.simulationValue(s,81),isNull);});
 test('undefined sample remains undefined',(){final s=AcademicVisualM40A.build('simulate: y=1/x; x=-2..2; y=-5..5',plus:true)!;expect(AcademicVisualM40A.simulationValue(s,40),contains('undefined'));});
}
