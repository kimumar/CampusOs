import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_knowledge_r301.dart';
import 'package:campusos_mobile/services/trust052.dart';
void main(){
  test('short partition lease cannot be extended by manifest',()async{
    const fragment='{"records":[{"id":"one"}]}';
    const payload='{"partitions":[$fragment],"schema":2}';
    final d=await CampusTrust.digest(utf8.encode(payload));
    final p=await CampusTrust.digest(utf8.encode(fragment));
    final b={'account':'a','epoch':'e','paid':false,'expires_at':1900,'digest':d,'partition_manifest':[{'index':0,'bytes':utf8.encode(fragment).length,'digest':p}]};
    Future<Map> fetch(int i,String digest)async=>{'account':'a','epoch':'e','paid':false,'expires_at':1010,'digest':d,'index':i,'part_digest':p,'fragment':fragment};
    var clock=1000;
    final out=await ReviewedKnowledgeR301.assemble(b,null,'a',false,(){},fetch,()async=>throw StateError('unexpected full fetch'),clock:()=>clock);
    expect(out['expires_at'],1010);
    var hashes=0;
    await expectLater(ReviewedKnowledgeR301.assemble(b,null,'a',false,(){},fetch,()async=>throw StateError('unexpected full fetch'),clock:()=>clock,hash:(bytes)async{final result=await CampusTrust.digest(bytes);if(++hashes==2)clock=1010;return result;}),throwsFormatException);
  });
}
