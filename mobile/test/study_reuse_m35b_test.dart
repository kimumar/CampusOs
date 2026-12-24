import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/study_reuse_m35b.dart';

void main(){
  test('exact local reuse, new usage, scope and expiry',() async {
    var now=1760000000000; final cache=StudyReuseM35B(clock:()=>now);
    final token='m50c3.${now~/1000+300}.a.b.${List.filled(64,'a').join()}.${List.filled(64,'b').join()}';
    final q=<String,dynamic>{'action':'ask','question':'Give 1 arithmetic practice question','previous':null,'consent':true};
    final draft=<String,dynamic>{'answer':'1. calculate 2*3\nChecked computation: 6','practice_items':[{'kind':'calculation','question':'calculate 2*3','answer':'6','options':[]}],'generated':true,'verified':false,'source_kind':'general_knowledge','source_sha256':null,'evidence':'','practice_question':'why?','generation_tier':'plus','reuse_receipt':token};
    await cache.send('a',q,(p)async{expect(p,q);return draft;},(){});
    final reused=await cache.send('a',q,(p)async{expect(p,{...q,'reuse_receipt':token});expect(p.containsKey('answer'),false);return {'reuse_approved':true,'reuse_receipt':token,'generation_tier':'plus','usage':{'remaining':8}};},(){});
    expect(reused['answer'],draft['answer']);expect(reused['usage']['remaining'],8);
    await expectLater(cache.send('a',q,(p)async{throw StateError('transport lost');},(){}),throwsStateError);
    await cache.send('a',q,(p)async{expect(p['reuse_receipt'],token);return draft;},(){});
    await cache.send('other',q,(p)async{expect(p.containsKey('reuse_receipt'),false);return draft;},(){});
    now+=300000;await cache.send('other',q,(p)async{expect(p.containsKey('reuse_receipt'),false);return {'generated':false};},(){});
  });
  test('discard late acknowledgement on privacy invalidation',() async {
    final cache=StudyReuseM35B(clock:()=>1760000000000);
    final q=<String,dynamic>{'question':'Physics','excerpt':'','consent':true,'mode':'explain'};
    await expectLater(cache.send('a',q,(p)async{cache.clear();return {'generated':false};},(){}),throwsStateError);
  });
  test('source receipt is scoped and cleared with academic evidence',() async {
    final now=1760000000000,cache=StudyReuseM35B(clock:()=>1760000000000);
    final token='m50c3.${now~/1000+300}.a.b.${List.filled(64,'a').join()}.${List.filled(64,'b').join()}';
    const evidence='Entropy is a state function of a thermodynamic system.';
    final q=<String,dynamic>{'action':'generate','question':'Explain entropy','excerpt':evidence,'consent':true,'mode':'explain'};
    final r=<String,dynamic>{'answer':evidence,'evidence':evidence,'evidence_start':0,'generated':true,'verified':false,'source_sha256':List.filled(64,'a').join(),'practice_question':'','generation_tier':'plus','reuse_receipt':token};
    const scope='a:m50c-source-witness:rev1';
    await cache.send(scope,q,(p)async{expect(p.containsKey('reuse_receipt'),false);return r;},(){});
    final hit=await cache.send(scope,q,(p)async{expect(p['reuse_receipt'],token);return {'reuse_approved':true,'reuse_receipt':token,'generation_tier':'plus'};},(){});
    expect(hit['answer'],evidence);cache.clearAcademic();
    await cache.send(scope,q,(p)async{expect(p.containsKey('reuse_receipt'),false);return r;},(){});
    await cache.send('a:m50c-source-witness:rev2',q,(p)async{expect(p.containsKey('reuse_receipt'),false);return r;},(){});
  });
  test('first source response cannot repopulate cache after withdrawal',() async {
    final cache=StudyReuseM35B(clock:()=>1760000000000);
    const scope='a:m50c-source-witness:rev1';
    final q=<String,dynamic>{'action':'generate','question':'Explain entropy','excerpt':'Entropy is a state function of a thermodynamic system.','consent':true,'mode':'explain'};
    await expectLater(cache.send(scope,q,(p)async{cache.clearAcademic();return {'generated':false};},(){}),throwsStateError);
  });
}
