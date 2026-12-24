import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/profile_storage.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/sponsor_placement_r70.dart';
import '../widgets/study_visual_m08.dart';
import 'campus_network050.dart';
import 'class_group_r182.dart';
import 'sponsored_challenges_r70.dart';
import 'student_deals_r69.dart';
import 'student_hub_r249.dart';

class CampusLifeScreen056 extends StatefulWidget {
  const CampusLifeScreen056({super.key,this.active=true,this.onOpen});
  final bool active;
  final Future<void> Function(Widget screen)? onOpen;
  @override State<CampusLifeScreen056> createState()=>_CampusLifeScreen056State();
}
class _CampusLifeScreen056State extends State<CampusLifeScreen056> {
  Future<Map<String,dynamic>>? availability;
  String? fingerprint;
  @override void didChangeDependencies(){super.didChangeDependencies();_refresh();}
  @override void didUpdateWidget(covariant CampusLifeScreen056 oldWidget){super.didUpdateWidget(oldWidget);_refresh();}
  void _refresh(){
    if(!widget.active||!AuthApi.canOpenCwic('connect/')||!AuthApi.onlineSessionVerified){availability=null;fingerprint=null;return;}
    final current=AuthApi.remoteAccessFingerprint;
    if(availability==null||fingerprint!=current){fingerprint=current;availability=AuthApi.commercialPlacementR70('campus_life',action:'availability');}
  }
  Future<void> _open(Widget page) async {
    if(!widget.active||!AuthApi.hasUsableAccess)return;
    if(widget.onOpen!=null){await widget.onOpen!(page);return;}
    await Navigator.of(context).push<void>(MaterialPageRoute<void>(builder:(_)=>page));
  }
  @override Widget build(BuildContext context)=>RemoteFeatureGateR36(feature:'account',builder:(context)=>Scaffold(appBar:AppBar(title:const Text('Campus Life')),body:StudyPageM08(children:[
    const StudyHeroM08(title:'Your campus, connected',subtitle:'Verified academic services and meaningful study connections.',icon:Icons.groups_outlined,eyebrow:'CAMPUS LIFE'),
    ServiceGridR249(items:const [
      (id:'university',title:'My University',detail:'Your institution and class',icon:Icons.account_balance_outlined),
      (id:'connect',title:'Campus Connect',detail:'Authorized academic notices',icon:Icons.campaign_outlined),
      (id:'circles',title:'Study Circles',detail:'Collaborative learning',icon:Icons.groups_outlined),
      (id:'events',title:'Campus Events',detail:'Reviewed events',icon:Icons.event_outlined),
    ],open:(id)=>_open(switch(id){'university'=>const _UniversityOverview(),'connect'=>const CampusModuleScreen(module:CampusModule055nf.connect),'circles'=>const CampusModuleScreen(module:CampusModule055nf.circles),_=>const CampusPromotedEventsR70()})),
    Column(children:[if(widget.active)const SponsorPlacementR70(placement:'campus_life'),ServiceGridR249(items:const [
      (id:'competitions',title:'Competitions',detail:'Reviewed academic challenges',icon:Icons.emoji_events_outlined),
      (id:'registry',title:'Academic Registry',detail:'Verified academic scope',icon:Icons.school_outlined),
    ],open:(id)=>_open(id=='competitions'?const SponsoredChallengesR70():const CampusFeedScreen(path:'connect/registry/',title:'Academic Registry')))]),
    if(widget.active&&availability!=null)FutureBuilder<Map<String,dynamic>>(future:availability,builder:(context,snapshot){
      final data=snapshot.data?['availability'];
      if(!AuthApi.onlineSessionVerified||fingerprint!=AuthApi.remoteAccessFingerprint||data is! Map)return const SizedBox.shrink();
      final items=<({String id,String title,String detail,IconData icon})>[
        if(data['student_deals']==true)(id:'deals',title:'Student Deals',detail:'Reviewed offers',icon:Icons.storefront_outlined),
        if(data['advertisement_directory']==true)(id:'advertisements',title:'Advertisements',detail:'Voluntary browsing',icon:Icons.campaign_outlined),
      ];
      if(items.isEmpty)return const SizedBox.shrink();
      return ServiceGridR249(items:items,open:(id)=>_open(id=='deals'?const StudentDealsR69():const _AdvertisementDirectoryScreen()));
    }),
  ])));
}
class _UniversityOverview extends StatelessWidget {
  const _UniversityOverview();
  @override Widget build(BuildContext context)=>RemoteFeatureGateR36(feature:'account',builder:(context){
    final profile=ProfileStorage.load();
    return Scaffold(appBar:AppBar(title:const Text('My University')),body:StudyPageM08(children:[
      Text(profile.institution.isEmpty?'No institution recorded':profile.institution,style:Theme.of(context).textTheme.headlineSmall),
      const Text('Self-declared profile information. It does not grant verified academic membership. Manage your preference in Profile.'),
      Card(child:ListTile(title:const Text('Class membership'),trailing:const Icon(Icons.chevron_right),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const ClassGroupR182())))),
      Card(child:ListTile(title:const Text('Academic Registry'),trailing:const Icon(Icons.chevron_right),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusFeedScreen(path:'connect/registry/',title:'Academic Registry'))))),
    ]));
  });
}
class _AdvertisementDirectoryScreen extends StatelessWidget {
  const _AdvertisementDirectoryScreen();
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Advertisements')),body:const SafeArea(child:SingleChildScrollView(padding:EdgeInsets.all(18),child:VoluntaryListingsM27B(placement:'advertisement_directory'))));
}
