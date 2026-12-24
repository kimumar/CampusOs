import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
 final recall={'kind':'recall','question':'Name the pigment.','answer':'chlorophyll','options':<String>[]};
 final theory={'kind':'theory','question':'Explain the mechanism.','answer':'Draft explanation.','options':<String>[]};
 test('bounded local guided recall and retry',(){final g=GuidedPracticeR228([recall],plus:false);expect(g.revealed,false);g.hint();g.hint();expect(g.message,contains('starts with'));g.submit('wrong');expect(g.revealed,false);g.submit('wrong');expect(g.revealed,true);g.next();expect(g.active,1);g.submit('chlorophyll');g.next();expect(g.complete,true);expect(g.first,isEmpty);});
 test('advanced answer is self reviewed not graded',(){expect(()=>GuidedPracticeR228([theory],plus:false),throwsFormatException);final g=GuidedPracticeR228([theory],plus:true);g.submit('attempt');expect(g.done,false);expect(()=>g.next('grade'),throwsFormatException);g.next('again');g.submit('new attempt');g.next('developing');expect(g.complete,true);expect(g.first,isEmpty);});
 test('reject invalid key and preserve sign',(){expect(()=>GuidedPracticeR228([{...recall,'answer':'bad\u202e'}],plus:false),throwsFormatException);final g=GuidedPracticeR228([{...recall,'answer':'-2'}],plus:false);g.submit('2');expect(g.revealed,false);g.submit('-2');expect(g.revealed,true);expect(GuidedPracticeR228.wants('Quiz me on entropy'),true);expect(GuidedPracticeR228.wants('Quiz me'),false);});
}
