import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
 Map<String,dynamic> turn(String q,{bool generated=false,bool premium=false})=>{'question':q,'generated':generated,'premium':premium};
 test('named recovery keeps course',(){expect(LogicalRouteM50A.recoveryContext('I did bad in PHY 101 test today',null)?['code'],'PHY101');});
 test('two adjacent turns supply course and time',(){final result=LogicalRouteM50A.resolve('I have 45 minutes',turn('It was PHY101'),earlier:turn('I failed my test today'));expect(result?.single['question'],'review my academic recovery for PHY101');expect(result?.single['recovery_minutes'],45);});
 test('generated and unrelated turns cannot supply course',(){expect(LogicalRouteM50A.recoveryContext('45 minutes',turn('I failed my PHY101 test',generated:true)),isNull);expect(LogicalRouteM50A.recoveryContext('45 minutes',turn('Explain football')),isNull);});
 test('invalid duration fails closed',(){expect(LogicalRouteM50A.recoveryContext('999 minutes',turn('I failed my PHY101 test')),isNull);});
}
