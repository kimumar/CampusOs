import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
import 'package:campusos_mobile/services/trust052.dart';
void main(){
  Future<String> hash(String s)=>CampusTrust.digest(utf8.encode(s));
  test('reuse exact cached fragment and fetch changed fragment',()async{
    const first='{"records":[{"id":"one"}]}',old='{"records":[{"id":"old"}]}',changed='{"records":[{"id":"new"}]}';
    final payload='{"partitions":[$first,$changed],"schema":2}';
    final digest=await hash(payload),d1=await hash(first),d2=await hash(changed);
    final b={'account':'a','epoch':'e','paid':false,'expires_at':1900,'digest':digest,'partition_manifest':[{'index':0,'bytes':utf8.encode(first).length,'digest':d1},{'index':1,'bytes':utf8.encode(changed).length,'digest':d2}]};
    var calls=0;final prior={'payload':'{"partitions":[$first,$old],"schema":2}'};
    Future<Map> fetch(int i,String d)async{calls++;expect(i,1);expect(d,digest);return {'account':'a','epoch':'e','paid':false,'expires_at':1900,'digest':d,'index':i,'part_digest':d2,'fragment':changed};}
    final out=await ReviewedKnowledgeR301.assemble(b,prior,'a',false,(){},fetch,()async=>throw StateError('no full download'),clock:()=>1000);expect(out['payload'],payload);expect(calls,1);expect(out.containsKey('partition_manifest'),false);
    await expectLater(ReviewedKnowledgeR301.assemble(b,prior,'a',false,(){},(i,d)async=>{...(await fetch(i,d)),'fragment':old},()async=>throw StateError('unexpected'),clock:()=>1000),throwsFormatException);
    await expectLater(ReviewedKnowledgeR301.assemble(b,prior,'a',false,(){},(i,d)async=>{...(await fetch(i,d)),'epoch':'other'},()async=>throw StateError('unexpected'),clock:()=>1000),throwsFormatException);
    await expectLater(ReviewedKnowledgeR301.assemble(b,prior,'a',false,(){},fetch,()async=>throw StateError('unexpected'),clock:()=>1900),throwsFormatException);
  });
  test('large delta uses one complete fetch, mismatched epoch rejected',()async{
    final parts=List.generate(5,(i)=>'{"records":[{"id":"$i"}]}');final descriptors=<Map<String,dynamic>>[];
    for(var i=0;i<parts.length;i++){descriptors.add({'index':i,'digest':await hash(parts[i]),'bytes':utf8.encode(parts[i]).length});}
    final payload='{"partitions":[${parts.join(',')}],"schema":2}',digest=await hash('{"partitions":[${parts.join(',')}],"schema":2}');
    final full={'account':'a','epoch':'e','paid':false,'expires_at':1900,'digest':digest,'payload':payload};
    final manifest={...full,'payload':null,'partition_manifest':descriptors};var calls=0;
    final result=await ReviewedKnowledgeR301.assemble(manifest,null,'a',false,(){},(i,d)async=>throw StateError('no partial requests'),()async{calls++;return full;},clock:()=>1000);expect(result['payload'],payload);expect(calls,1);
    await expectLater(ReviewedKnowledgeR301.assemble(manifest,null,'a',false,(){},(i,d)async=>throw StateError('unexpected'),()async=>{...full,'epoch':'other'},clock:()=>1000),throwsFormatException);
  });
}
