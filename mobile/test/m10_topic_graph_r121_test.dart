import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_brain_r89.dart';
import 'package:campusos_mobile/services/academic_topic_discovery_r121.dart';

Map<String,dynamic> node(String key,String topic,{String course='c',bool weak=false})=>{'key':key,'topic':topic,'course_id':course,'sources':<String>['private question'],'weak':weak};
Map<String,dynamic> edge(String a,String b)=>{'from':a,'to':b,'confirmed':true};
void main(){
  final now=DateTime.utc(2026,12,10);
  test('concept aliases discover labels without lexical overlap and explain uncertain order',(){
    final found=AcademicTopicDiscoveryR121.discover([node('a','Differentiation'),node('b','Derivatives')],[]).single;
    expect(found['concepts'],['derivative']);expect(found['from'],isNull);expect(found['to'],isNull);expect(found['evidence'],contains('order unknown'));
  });
  test('explicit introductory and advanced labels produce only an advisory direction',(){
    final found=AcademicTopicDiscoveryR121.discover([node('a','Advanced ODE'),node('z','Introduction to Ordinary Differential Equations',weak:true)],[]).single;
    expect(found['from'],'z');expect(found['to'],'a');expect(found['review_needed'],true);expect(found['evidence'],contains('unverified'));
  });
  test('generic terms, cross-course matches, missing provenance, and existing links do not suggest pairs',(){
    final rows=[node('a','Introduction to Biology'),node('b','Advanced Physics'),node('c','Biology',course:'other'),{...node('d','Biology'),'sources':[]},node('e','Biology')];
    expect(AcademicTopicDiscoveryR121.discover(rows,[edge('a','e')]),isEmpty);
  });
  test('discovery scans beyond first sixty, deterministic regardless of input order, with bounded suggestions',(){
    final rows=[for(var i=0;i<80;i++)node('k$i','topic unique$i'),node('a','Gross Domestic Product'),node('b','GDP')];
    final result=AcademicTopicDiscoveryR121.discover(rows,[]);expect(result.single['concepts'],['gdp']);expect(AcademicTopicDiscoveryR121.discover(rows.reversed.toList(),[]),result);
    final many=[for(var i=0;i<20;i++)... [node('a$i','Derivative',course:'c$i'),node('b$i','Differentiation',course:'c$i')]];
    expect(AcademicTopicDiscoveryR121.discover(many,[]).length,12);
    final ubiquitous=[for(var i=0;i<26;i++)node('p$i','Physics example $i')];expect(AcademicTopicDiscoveryR121.discover(ubiquitous,[]),isEmpty);
  });
  test('graph evidence excludes foreign, deleted, future and contradictory questions',(){
    Map<String,dynamic> q(String id,String topic,{String course='a'})=>{'id':id,'course_id':course,'topic':topic,'permission_confirmed':true};
    final m=AcademicBrainR89.memory(courses:[{'id':'a'},{'id':'deleted','is_deleted':true}],tasks:[],sessions:[],recall:[],attempts:[],bank:{},now:now,historyDays:14,questions:[q('1','Valid'),q('2','Foreign',course:'other'),q('3','Deleted course',course:'deleted'),{...q('4','Future'),'created_at':now.add(const Duration(days:1)).toIso8601String()},{...q('5','Removed'),'deleted':true},q('6','Conflicting'),{...q('6','Conflicting'),'permission_confirmed':false}]);
    expect((m['topics'] as List).map((v)=>v['topic']).toList(),['Valid']);
  });
  test('confirmed cross-course weak prerequisites feed source review and dependent course, not suggested-only links',(){
    final m=AcademicBrainR89.memory(courses:[{'id':'a'},{'id':'b'}],tasks:[],sessions:[],recall:[],attempts:[{'id':'attempt','created_at':now.subtract(const Duration(days:1)).toIso8601String(),'results':[{'question_id':'q','course_id':'a','topic':'Algebra','correct':false}]}],bank:{},now:now,historyDays:14,questions:[{'id':'1','course_id':'b','topic':'Mechanics','permission_confirmed':true}],links:[edge('a::algebra','b::mechanics')]);
    final courses={for(final c in m['courses'] as List)c['course_id']:c};
    expect(courses['a']['prerequisite_keys'],contains('a::algebra'));expect(courses['b']['prerequisite_topics'],contains('Algebra'));
    final candidates=<Map<String,dynamic>>[{'course_id':'a','ref_id':'a::algebra','kind':'m02_review','priority':70}];AcademicBrainR89.enrich(candidates,(m['courses'] as List).cast<Map<String,dynamic>>());expect(candidates.single['priority'],89);
  });
  test('existing indirect relationships are not suggested again',(){
    final rows=[node('a','Intro to Derivatives'),node('b','Advanced Differentiation')];
    expect(AcademicTopicDiscoveryR121.discover(rows,[edge('a','hidden'),edge('hidden','b')]),isEmpty);
  });
  test('weak foundations flow through confirmed prerequisite chains only',(){
    final m=AcademicBrainR89.memory(courses:[{'id':'a'},{'id':'b'},{'id':'c'}],tasks:[],sessions:[],recall:[],attempts:[{'id':'attempt','created_at':now.subtract(const Duration(days:1)).toIso8601String(),'results':[{'question_id':'q','course_id':'a','topic':'Algebra','correct':false}]}],bank:{},now:now,historyDays:14,questions:[{'id':'1','course_id':'b','topic':'Mechanics','permission_confirmed':true},{'id':'2','course_id':'c','topic':'Dynamics','permission_confirmed':true}],links:[edge('a::algebra','b::mechanics'),edge('b::mechanics','c::dynamics')]);
    final c=(m['courses'] as List).singleWhere((v)=>v['course_id']=='c');expect(c['prerequisite_topics'],['Algebra']);expect((m['links'] as List).length,2);
  });
  test('graph rejects malformed keys and oversize metadata, retains valid confirmed order',(){
    expect(AcademicBrainR89.validatedLinks({'a','b','c'},[edge('a','b'),edge('b','c'),edge('c','a'),edge(' a','c')]),[edge('a','b'),edge('b','c')]);
    expect(AcademicBrainR89.validLinkIdentity('x\n'),false);expect(AcademicBrainR89.validLinkIdentity(List.filled(241,'x').join()),false);
    expect(AcademicBrainR89.syncSizeAllowed([edge('a','b')]),true);
    expect(AcademicBrainR89.syncSizeAllowed([for(var i=0;i<200;i++)edge('$i${List.filled(230,'é').join()}','z')]),false);
  });
}
