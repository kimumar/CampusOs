import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/academic_revision_cache_r98.dart';
import 'package:campusos_mobile/core/image_memory_r108.dart';
import 'package:flutter/widgets.dart';

void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  final text='Momentum is mass times velocity. Momentum arguments: a stipulated model. Momentum evidence: a recorded trial. Momentum limitations: a condition. Momentum applications: an example. Momentum facts: a recorded reading. Momentum opinions: a viewpoint. Momentum theories: a proposed framework.';
  Map<String,dynamic> note(int i,{String course='PHY101',String? value})=>{'id':'n$i','title':'Lecture $i','text':value??text,'course_id':course,'updated_at':'2026-01-01T00:00:00Z'};
  test('round robin and bounded source digest',(){final notes=[for(var i=0;i<30;i++)note(i)];final result=AcademicDocumentIndexR214.lectureStatements(notes,'Momentum','define',{'PHY101'});expect(result.map((r)=>r['document_key']),['n0','n1','n2','n3','n4']);expect(result.every((r)=>r['coverage_limited']==true&&r['prepared_sha256']==AcademicDocumentIndexR214.digest(text)),true);});
  test('single traversal still finds older allowed note',(){final notes=[for(var i=0;i<499;i++)note(i,value:'Unrelated topic.'),note(499)];final result=AcademicDocumentIndexR214.lectureStatements(notes,'Momentum','appraise',{'PHY101'});expect(result.map((r)=>r['facet']),['arguments','evidence','limitations','applications']);expect(result.every((r)=>r['document_key']=='n499'),true);expect(AcademicDocumentIndexR214.lectureStatements(notes,'Momentum','essay',{'OTHER'}),isEmpty);});
  test('missing and private facets are never invented',(){final result=AcademicDocumentIndexR214.lectureStatements([note(0,course:'OTHER'),note(1,value:'Momentum is mass times velocity.')],'Momentum','claim_review',{'PHY101'});expect(result,isEmpty);});
  test('background cache release does not clear account',(){AccountScope.activate('00000000-0000-0000-0000-000000000001');addTearDown(AccountScope.clear);var calls=0;int run()=>AcademicRevisionCacheR98.memo<int>('r322',[1],()=>++calls,(x)=>x);expect(run(),1);expect(run(),1);CampusImageMemoryR108.instance.didChangeAppLifecycleState(AppLifecycleState.paused);expect(AccountScope.active,true);expect(run(),2);CampusImageMemoryR108.instance.didHaveMemoryPressure();expect(run(),3);});
}
