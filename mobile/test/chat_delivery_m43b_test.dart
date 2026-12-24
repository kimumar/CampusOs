import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/chat_delivery_m43b.dart';

String packet(String answer,{String? hash,bool verified=false}){
  return '${jsonEncode({'kind':'part','seq':0,'text':answer})}\n${jsonEncode({'kind':'final','seq':1,'sha256':hash??sha256.convert(utf8.encode(answer)).toString(),'result':{'generated':true,'verified':verified,'usage':{'remaining':2}}})}\n';
}
Stream<List<int>> split(String value)=>Stream.fromIterable(utf8.encode(value).map((x)=>[x]));
void main(){
  test('split UTF8, terminal metadata and draft integrity',()async{
    final parts=<int>[];final value=await ChatDeliveryM43B.read(split(packet('α🧪')),(){},parts.add);
    expect(parts,[1]);expect(value['answer'],'α🧪');expect(value['verified'],false);expect(value['usage'],{'remaining':2});
  });
  test('reject truncation, digest mismatch, duplicate and fake verified',()async{
    final good=packet('a');for(final bad in [good.substring(0,good.length-1),'${good.split('\n').first}\n',packet('a',hash:List.filled(64,'0').join()),good+good,packet('a',verified:true)]){
      await expectLater(ChatDeliveryM43B.read(split(bad),(){},(_){}),throwsFormatException);
    }
  });
  test('cancelled guard aborts before final',()async{
    var stopped=false;await expectLater(ChatDeliveryM43B.read(split(packet('a')),(){if(stopped)throw StateError('cancelled');},(_)=>stopped=true),throwsStateError);
  });
}
