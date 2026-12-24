import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/subscription055i.dart';
void main(){
  test('missing or incomplete subscription cannot authorize feature',(){
    for(final account in <Map<String,dynamic>?>[null,{}, {'subscription':{}}, {'subscription':{'features':{'gigs':false}}}]){
      expect(Subscription055i.permits(account,'gigs'),isFalse);
    }
    expect(Subscription055i.permits({'subscription':{'features':{'gigs':true}}},'gigs'),isTrue);
    expect(Subscription055i.currentPremium({'subscription':{'paid_access':true,'paid_expires_at':'2030-01-01T00:00:00'}},DateTime.utc(2026)),isFalse);
  });
  test('premium expires before a longer trial, and expiry is exclusive',(){
    final now=DateTime.utc(2026,12,10);
    final account=<String,dynamic>{'subscription':{'paid_access':true,'paid_expires_at':now.add(const Duration(hours:1)).toIso8601String(),'expires_at':now.add(const Duration(days:3)).toIso8601String()}};
    expect(Subscription055i.currentPremium(account,now),isTrue);
    expect(Subscription055i.currentPremium(account,now.add(const Duration(hours:1))),isFalse);
  });
  test('sponsored and paid share the same rule and lifetime remains independent',(){
    final now=DateTime.utc(2026,12,10);
    for(final state in ['paid','sponsored','complimentary']){
      expect(Subscription055i.currentPremium({'subscription':{'state':state,'paid_access':true,'paid_expires_at':now.add(const Duration(hours:1)).toIso8601String()}},now),isTrue);
    }
    expect(Subscription055i.currentPremium({'subscription':{'paid_access':true,'lifetime':true}},now),isTrue);
    expect(Subscription055i.currentPremium({'subscription':{'paid_access':false,'lifetime':true}},now),isFalse);
    expect(Subscription055i.currentPremium({'subscription':{'paid_access':true,'expires_at':'2030-01-01'}},now),isFalse);
  });
}
