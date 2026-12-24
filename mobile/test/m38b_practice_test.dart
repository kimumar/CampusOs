import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
Map<String,dynamic> item(String q,String a)=>{'kind':'calculation','question':q,'answer':a,'options':<String>[]};
void main(){
 test('bounded 20-question local verified batch',(){final rows=List.generate(20,(i)=>item('calculate ${i+1}*2','${(i+1)*2}'));final g=GuidedPracticeR228(rows,plus:true);for(var i=0;i<20;i++){g.submit('${(i+1)*2}.0');expect(g.revealed,true);g.next();}expect(g.complete,true);expect(g.first.length,20);expect(()=>GuidedPracticeR228(rows,plus:false),throwsFormatException);});
 test('rejects false, duplicate, undefined and incomplete keys',(){for(final row in [item('calculate 2*3','5'),item('calculate 1/0','1'),item('calculate sqrt(-1)^0','1'),item('solve x^2=4','2'),item('solve x^2=4','-3,3')]){expect(()=>GuidedPracticeR228([row],plus:true),throwsFormatException);}expect(()=>GuidedPracticeR228([item('calculate 2*3','6'),item('calculate 2*3','6')],plus:true),throwsFormatException);});
 test('numeric answer comparisons and complete roots',(){final g=GuidedPracticeR228([item('solve x^2=4','-2,2')],plus:true);g.submit('2');expect(g.revealed,false);g.submit('2,-2');expect(g.done,true);expect(g.message,contains('independently checked'));});
}
