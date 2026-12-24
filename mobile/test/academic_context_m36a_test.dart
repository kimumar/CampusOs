import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/models/campus_course.dart';
import 'package:campusos_mobile/services/academic_context_m36a.dart';
import 'package:campusos_mobile/services/document_storage_budget_m36a.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
void main(){
 final at=DateTime.utc(2026,12,13);CampusCourse c(String id,String code,String title)=>CampusCourse(id:id,code:code,title:title,units:3,createdAt:at,updatedAt:at);
 final courses=[c('a','PHY101','Physics'),c('b','MAT101','Mathematics')];
 test('exact current scope, missing and multi-programme ambiguity',(){
  expect(AcademicContextM36A.select('show my grades for PHY 101',courses).courses.single.id,'a');
  expect(AcademicContextM36A.select('my course for course Unknown',courses).error,isNotNull);
  expect(AcademicContextM36A.select('show my course PHY101', [...courses,c('c','PHY101','Other')]).error,isNotNull);
  expect(AcademicContextM36A.select('show my study history in last 30 days',courses).courses.length,2);
  expect(AcademicContextM36A.select('PHY101 and MAT101',courses).error,isNotNull);
 });
 test('only actual local timed records and explicitly saved preference',(){
  final sessions=[{'id':'1','course_id':'a','finished_at':at.toIso8601String(),'timed_minutes':20},{'id':'2','course_id':'b','finished_at':at.toIso8601String(),'timed_minutes':60}];
  expect(AcademicContextM36A.history('study history',sessions,{'a'},at,null,scoped:true),contains('20 minutes'));
  expect(AcademicContextM36A.preferences({'minutes':45}),contains('45 minutes'));
  expect(AcademicContextM36A.preferences({}),contains('No saved'));
  expect(AcademicContextM36A.projections({},courses,scoped:false),contains('does not have verified official grades'));
 });
 test('managed original and derived quota plus safe over-limit shrink',(){
  final n=DocumentStorageBudgetM36A.rowBytes('a',{'bytes':Uint8List(1000)}),m=DocumentStorageBudgetM36A.rowBytes('a',{'bytes':Uint8List(1000),'text':List.filled(1000,'a').join(),'index':{'terms':[1,2,3]}});
  expect(m,greaterThan(n+1000));final cap=DocumentStorageBudgetM36A.maxBytes;
  expect(()=>DocumentStorageBudgetM36A.checkMutation(total:cap,count:1,oldBytes:n,newBytes:m,adding:false),throwsFormatException);
  DocumentStorageBudgetM36A.checkMutation(total:cap+100,count:501,oldBytes:m,newBytes:n,adding:false);
  expect(()=>DocumentStorageBudgetM36A.checkMutation(total:1,count:500,oldBytes:0,newBytes:1,adding:true),throwsFormatException);
  expect(()=>DocumentStorageBudgetM36A.checkImportSize(8*1024*1024+1,true),throwsFormatException);
 });
 test('page range, offsets and changed text fail closed',(){
  const text='Intro\nMomentum equals mass times velocity.';final pages=[{'page':1,'start':0,'end':5},{'page':2,'start':6,'end':text.length}];final index=AcademicDocumentIndexR214.build(text,pages:pages),hit=AcademicDocumentIndexR214.search(text,index,'momentum').first;
  expect(AcademicDocumentIndexR214.currentHit(text,index,hit,pages:pages),isTrue);
  expect(AcademicDocumentIndexR214.currentHit(text,index,{...hit,'page':1},pages:pages),isFalse);
  expect(AcademicDocumentIndexR214.currentHit(text,index,{...hit,'text':'fake'},pages:pages),isFalse);
 });
}
