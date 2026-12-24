import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/skill_match046.dart';
void main(){
  test('mentions and declared skills are distinct',(){
    final skills=mentionedSkills046('Python, SQL and Excel.');
    expect(skills,containsAll(['Python','SQL','Excel']));
    expect(matchedSkills046(skills,{'Python'}),['Python']);
    expect(gaps046(skills,{'Python'}),containsAll(['SQL','Excel']));
  });
  test('word boundaries prevent false skill matches',(){
    expect(mentionedSkills046('excellent and javascript'),isNot(contains('Excel')));
    expect(mentionedSkills046('excellent and javascript'),contains('JavaScript'));
    expect(mentionedSkills046(''),isEmpty);
  });
  test('paraphrases and requirement context are recognized',(){
    final evidence=vacancySkills046d(null,'Must query relational databases. Create dashboards preferred. Python is not required.');
    final map={for(final item in evidence)item.skill:item.level};
    expect(map['SQL'],'required');
    expect(map['Data visualization'],'preferred');
    expect(map.containsKey('Python'),false);
  });
  test('transferable experience is not an exact match',(){
    expect(transferable046d('Power BI',{'Tableau'}),['Tableau']);
    expect(matchedSkills046(['Power BI'],{'Tableau'}),isEmpty);
  });
  test('derived vacancy skills work when no description is distributed',(){
    final ev=vacancySkills046d([{'skill':'SQL','level':'required'},{'skill':'Fake','level':'required'}],'');
    expect(ev.length,1);
    expect(ev.single.skill,'SQL');
    expect(ev.single.level,'required');
  });
  test('profile suggestions exclude learning intentions',(){
    expect(profileSuggestions046d('I want to learn Python. I create dashboards.'),['Data visualization']);
  });
}
