import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
  test('local follow-up is editable draft without changing vault schema',(){
    final turn={'generated':true,'premium':false,'answer':'Feedback: Revisit units.\nHint: Use SI.\nWorked correction: F = ma.\nNext practice (reinforce): Find the force.\nGeneral subject knowledge, not a verified syllabus or source.'};
    expect(ChatHistoryR161.followUp(turn),{'difficulty':'reinforce','question':'Find the force.'});
    expect(ChatHistoryR161.followUp({...turn,'premium':true}),isNull);
    expect(ChatHistoryR161.followUp({...turn,'generated':false}),isNull);
    expect(ChatHistoryR161.followUp({...turn,'answer':'Other'}),isNull);
  });
  const a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', b='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', c='cccccccc-cccc-cccc-cccc-cccccccccccc';
  test('local histories archive without loss, pin and reopen',(){
    var s=ChatHistoryR161.create(ChatHistoryR161.empty(a),b,'Math',0);
    final t=<String,dynamic>{'question':'My courses','answer':'Private lesson','intent':'courses','destination':'courses','premium':false,'generated':false,'minutes':null,'created':1};
    s=ChatHistoryR161.append(s,b,t,0);s=ChatHistoryR161.create(s,c,'Physics',0);s=ChatHistoryR161.pin(s,c,true);
    expect(identical(ChatHistoryR161.archiveInactive(s,ChatHistoryR161.archiveAfter.inMilliseconds-1),s),true);
    s=ChatHistoryR161.archiveInactive(s,ChatHistoryR161.archiveAfter.inMilliseconds);expect(ChatHistoryR161.chat(s,b)['archived'],true);expect(ChatHistoryR161.chat(s,c)['archived'],false);
    s=ChatHistoryR161.archive(s,b,false,ChatHistoryR161.archiveAfter.inMilliseconds);expect(ChatHistoryR161.last(s,b)!['answer'],'Private lesson');expect(ChatHistoryR161.search(s,'lesson').length,1);
    expect(()=>ChatHistoryR161.validate(s,c),throwsFormatException);expect(()=>ChatHistoryR161.append(s,b,{...t,'premium':true,'intent':'gigs','destination':'gigs'},1),throwsFormatException);
    expect(ChatHistoryR161.requestContext(s,b,'Show them again',limit:3),'courses');
    expect(ChatHistoryR161.requestContext(s,b,'Explain gravity',limit:3),isNull);
    expect(ChatHistoryR161.requestContext(s,c,'again',limit:3),isNull);
    final neutral=ChatHistoryR161.append(s,b,{...t,'intent':null,'destination':null,'question':'Hello'},2);
    expect(ChatHistoryR161.requestContext(neutral,b,'again',limit:3),isNull);
    final gen=ChatHistoryR161.append(s,b,{...t,'intent':null,'destination':null,'generated':true},2);
    expect(ChatHistoryR161.requestContext(gen,b,'again',limit:3),isNull);
    expect(ChatHistoryR161.chats(ChatHistoryR161.remove(s,b)).length,1);expect(ChatHistoryR161.chats(s).length,2);
  });
}
