import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
 const sample='compare samples: 2, 4, 6 vs 3, 5';
 for(final q in [sample,'compare samples: -5, 4 vs 0','analogy: a>b,b>c vs x>y,y>z; map a=x,b=y,c=z','compare options: alpha=8,3; beta=7,4; weights=2,1; minimums=0,4','test explanations: observed hot and not low; heat predicts hot and noise; cold predicts low']){test(q,(){expect(AcademicNumericR211.structuredComparison(q)?['status'],'comparison');expect(LogicalRouteM50A.resolve(q,null)?.single['kind'],'reasoning');});}
 test('sample exact and bounded',(){expect(AcademicNumericR211.compareExplicitSamples([2,4,6],[3,5])['higher'],'equal');expect(AcademicNumericR211.compareExplicitSamples([1.5],[0])['status'],'unsupported');});
 test('analogies do not infer map',(){expect(AcademicNumericR211.structuredComparison('analogy: a>b vs x>y; map a=x,b=x')?['status'],'unsupported');});
 test('followups bounded',(){final p={'question':sample,'generated':false,'premium':false};final f={'question':'explain that','generated':false,'premium':false};expect(LogicalRouteM50A.resolve('explain that',p)?.single['text'],contains('means are equal'));expect(LogicalRouteM50A.resolve('show the calculation',f,earlier:p)?.single['text'],contains('12/3'));expect(LogicalRouteM50A.resolve('explain that',{...p,'generated':true}),isNull);});
 test('guided prior kind and tier',(){final rows=[{'kind':'recall','question':'Recall concept','answer':'key','options':[]},{'kind':'definition','question':'Define concept','answer':'definition','options':[]}];expect(GuidedPracticeR228(rows,plus:false,prior:[{'kind':'definition','outcome':'draft_review'}]).row['kind'],'definition');expect(GuidedPracticeR228(rows,plus:false,prior:[{'kind':'calculation','outcome':'checked_first'}]).row['kind'],'recall');});
 test('typed timeline and Plus gate',(){const q='timeline: 1999=Third; 1960=First; 1960=Second';expect(AcademicVisualM40A.build(q,plus:false)?['status'],'restricted');expect(AcademicVisualM40A.build(q,plus:true)?['summary'],contains('1960 — First; 1960 — Second; 1999 — Third'));expect(AcademicVisualM40A.build('timeline: 1=A; 1=A',plus:true)?['status'],'unsupported');});
}
