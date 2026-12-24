import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/auth_api.dart';
import 'package:campusos_mobile/services/subscription055i.dart';
import 'package:campusos_mobile/screens/online_feature056.dart';
import 'package:campusos_mobile/widgets/remote_feature_gate_r36.dart';

void main() {
  final now=DateTime.utc(2026,12,13);
  Map<String,dynamic> fixture(String state,bool paid,{bool lifetime=false, bool academic=true}) =>
    {'email_verified':true,'subscription':{'state':state,'paid_access':paid,'lifetime':lifetime,
      'paid_expires_at':paid&&!lifetime?now.add(const Duration(hours:1)).toIso8601String():null,
      'academic_access':academic,'features':{'account':true,'academics':academic,'gigs':paid,'opportunities':paid}}};
  test('unsolicited ads independent of academic switch for all tiers',(){
    for(final academic in [true,false]){
      for(final state in ['no_trial','expired','trial']){
        expect(Subscription055i.confirmedFree(fixture(state,false,academic:academic)),isTrue);
      }
      for(final state in ['paid','sponsored','complimentary','lifetime']){
        final a=fixture(state,true,lifetime:state=='lifetime',academic:academic);
        expect(Subscription055i.confirmedFree(a),isFalse);
        expect(Subscription055i.currentPremium(a,now),isTrue);
        expect(Subscription055i.permits(a,'gigs'),isTrue);
      }
    }
  });
  test('unknown or contradictory projection cannot authorize advertising',(){
    for(final a in <Map<String,dynamic>?>[null,{}, {'subscription':{'paid_access':false}},fixture('sponsored',false),fixture('expired',false,lifetime:true),fixture('unverified',false)]){
      expect(Subscription055i.confirmedFree(a),isFalse);
    }
  });
  test('paid expiry boundary is exclusive even with longer academic grant',(){
    for(final state in ['paid','sponsored','complimentary']){
      final a=fixture(state,true);final sub=a['subscription'] as Map;
      sub['expires_at']=now.add(const Duration(days:3)).toIso8601String();
      expect(Subscription055i.currentPremium(a,now),isTrue);
      expect(Subscription055i.currentPremium(a,now.add(const Duration(hours:1))),isFalse);
      expect(Subscription055i.confirmedFree(a),isFalse); // Requires fresh Free projection before displaying an ad.
    }
  });
  testWidgets('missing authority cannot mount protected remote content',(tester)async{
    AuthApi.account=null;
    await tester.pumpWidget(MaterialApp(home:RemoteFeatureGateR36(feature:'gigs',builder:(_)=>const Text('Protected jobs'))));
    expect(find.text('Protected jobs'),findsNothing);
    expect(find.text('Feature unavailable'),findsOneWidget);
  });
  testWidgets('missing account cannot mount online feature or paid promotion',(tester)async{
    AuthApi.account=null;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:OnlineFeature056(allowed:()=>true,lockedMessage:'Unavailable',builder:(_)=>const Text('Protected results'),promotion:(_)=>const Text('Promotion')))));
    expect(find.text('Protected results'),findsNothing);expect(find.text('Promotion'),findsNothing);
  });
}
