import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
  test('bounded routing and prior literal reference',(){
    expect(LogicalRouteM50A.plan('Abeg show my cources',null)!.single['intent'],'courses');
    expect(LogicalRouteM50A.plan('wetin be my timetabel',null)!.single['intent'],'timetable');
    final s=LogicalRouteM50A.plan('show my courses and calculate 2+2 and study tomorrow for 60 minutes',null)!;
    expect(s.map((x)=>x['kind']),['record','numeric','plan']);expect(LogicalRouteM50A.numeric(s[1]),contains('4.'));
    expect(LogicalRouteM50A.numeric(LogicalRouteM50A.plan('if 3 < 2 then calculate 1/0',null)!.single),contains('Condition false'));
    expect(LogicalRouteM50A.numeric(LogicalRouteM50A.plan('repeat',{'question':'calculate 9*7','generated':false,'premium':false})!.single),contains('63'));
  });
  test('dependent integer verification and contextual slots',(){
    final chain=LogicalRouteM50A.plan('calculate 2+2 and calculate result * 4',null)!;
    final first=LogicalRouteM50A.numericStep(chain.first)!;
    expect(LogicalRouteM50A.numericStep(chain.last,prior:first.value)!.value,16);
    expect(LogicalRouteM50A.numericStep(chain.last,prior:1.5),isNull);
    expect(LogicalRouteM50A.plan('show my coursess',null)!.single['intent'],'courses');
    expect(LogicalRouteM50A.resolve('plan my study for tomorrow',null)!.single['kind'],'clarify');
    expect(LogicalRouteM50A.resolve('45 minutes',{'question':'plan my study for tomorrow','intent':'autopilot','generated':false,'premium':false})!.single['minutes'],45);
  });
  test('unsafe or unresolved requests do not become local tool operations',(){
    for(final q in ['show my courses and delete my tasks','show my courses and not show my tasks','calculate 2+2 and explain gravity','calculate 1 and calculate 2 and calculate 3 and calculate 4','plan my study for tomorrow']){expect(LogicalRouteM50A.plan(q,null),isNull,reason:q);}
    expect(LogicalRouteM50A.plan('repeat',{'question':'calculate 1+2','generated':true,'premium':false}),isNull);
    expect(LogicalRouteM50A.numeric(LogicalRouteM50A.plan('calculate 1/0',null)!.single),isNull);
  });
  test('mixed residual, typed live read and unresolved slots',(){
    expect(LogicalRouteM50A.resolve('calculate 2+2 and explain entropy',null)!.map((x)=>x['kind']),['numeric','unresolved']);
    expect(LogicalRouteM50A.resolve('show my courses and show my class announcements',null)!.last['target'],'class announcements');
    expect(LogicalRouteM50A.resolve('calculate 2+2 and delete my tasks',null),isNull);
    final older={'question':'calculate 2+2 and plan my study for tomorrow','answer':'How many minutes can you study tomorrow?','generated':false,'premium':false};
    final last={'question':'45 minutes','answer':'What study window is available?','generated':false,'premium':false};
    expect(LogicalRouteM50A.resolve('45 minutes',older)!.single['minutes'],45);
    expect(LogicalRouteM50A.resolve('from 18:00 to 20:00',last,earlier:older)!.single['start'],1080);
    expect(LogicalRouteM50A.resolve('from 18:00 to 18:20',last,earlier:older),isNull);
  });
  test('source residual requires explicit bounded passage reference',(){
    final steps=LogicalRouteM50A.resolve('find in my notes: entropy and explain entropy using that passage',null)!;
    expect(LogicalRouteM50A.sourceResidual(steps)?.question,'explain entropy');
    expect(LogicalRouteM50A.generationResidual(steps),isNull);
    const evidence='Entropy is a state function of a thermodynamic system.';
    final r=<String,dynamic>{'generated':true,'verified':false,'generation_tier':'plus','premium':false,'answer':evidence,'evidence':evidence,'evidence_start':0,'source_sha256':'digest','practice_question':''};
    expect(LogicalRouteM50A.groundedResidual(r,evidence,'digest',(s,e,o){expect(s.substring(o,o+e.length),e);},plus:true),evidence);
    expect(LogicalRouteM50A.groundedResidual({...r,'answer':'unsupported'},evidence,'digest',(s,e,o){},plus:true),isNull);
  });
}
