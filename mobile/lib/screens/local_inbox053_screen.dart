import '../widgets/sponsor_placement_r70.dart';
import '../widgets/study_visual_m08.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/subscription055i.dart';
import '../services/local_inbox053.dart';
import '../services/academic_notifications.dart';
import '../services/push054.dart';
import 'campus_network050.dart';
import 'notification_settings055.dart';
import 'ambassador_m16_screen.dart';

class LocalInbox053Screen extends StatefulWidget {
  const LocalInbox053Screen({super.key});
  @override State<LocalInbox053Screen> createState()=>_LocalInbox053ScreenState();
}
class _LocalInbox053ScreenState extends State<LocalInbox053Screen> {
  final session=AuthApi.sessionGeneration;
  final account = AuthApi.account?['id']?.toString();
  List<Map<String,dynamic>> rows=[],localReminders=[];
  bool busy=false,online=false;
  bool get same=>session==AuthApi.sessionGeneration&&account!=null&&account==AuthApi.account?['id']?.toString();
  @override void initState(){super.initState();load();}
  Future<void> load() async {
    if(busy||!same)return;
    setState((){busy=true;online=false;rows=[];});
    final reminders=await AcademicNotifications.recentDelivered();if(mounted&&same)setState(()=>localReminders=reminders);
    try {
      final live=await LocalInbox053.refresh();
      if(mounted&&same)setState((){rows=live;online=true;});
    } catch (_) {
      // Do not expose cached scoped content when authorization cannot be checked.
      try { final local=await LocalInbox053.local();if(mounted&&same)setState(()=>rows=local); } catch (_) { /* No local inbox. */ }
    } finally {if(mounted)setState(()=>busy=false);}
  }
  Future<void> push(bool enabled) async {
    try {if(enabled){await CampusPush054.enable();}else{await CampusPush054.disable();}if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(enabled?'Remote update reminders enabled.':'Remote update reminders disabled.')));}
    catch(_){if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Notification registration unavailable. Check permission and connection.')));}
  }
  String label(String kind)=>switch(kind){'circle'=>'Study Circle session','opportunity'=>'Saved opportunity deadline','service_notice'=>'Campus Walk service notice','ambassador_report'=>'Ambassador weekly report',_=>'Campus Connect update'};
  bool canSee(Map<String,dynamic> row) {
    final kind=row['kind'];
    if(kind is! String || !AuthApi.remoteNotificationEnabled(kind) || !AuthApi.onlineSessionVerified)return false;
    return switch(kind) {'service_notice'=>AuthApi.remoteFeatureEnabled('account'),'connect'=>AuthApi.canOpenCwic('connect/'),'circle'=>AuthApi.canOpenCwic('circles/'),'opportunity'=>AuthApi.canOpenCwic('opportunities/'),'ambassador_report'=>AuthApi.canOpenAmbassadorCentre && !AuthApi.legalReviewRequired && AuthApi.remoteFeatureEnabled('account') && Subscription055i.snapshot(AuthApi.account)?['maintenance_mode']!=true,_=>false};
  }
  Future<void> open(Map<String,dynamic> row) async {
    if(!online||!same||!canSee(row))return;
    try{await AuthApi.loadMe();}catch(_){return;}
    if(!mounted||!same||!canSee(row))return;
    if(row['kind']=='service_notice'){
      await LocalInbox053.markRead(row['key'] as String);
      if(!mounted||!same||!canSee(row))return;
      setState(()=>row['read']=true);
      await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:Text(row['title']?.toString()??'Service notice'),content:SingleChildScrollView(child:Text(row['body']?.toString()??'')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));
      return;
    }
    final path=row['path']?.toString()??'';
    if(path!='ambassador-report/'&&path!='connect/'&&path!='opportunities/applications/'&&!RegExp(r'^circles/[1-9][0-9]*/sessions/$').hasMatch(path))return;
    await LocalInbox053.markRead(row['key'] as String);
    if(!mounted||!same||!canSee(row))return;
    setState(()=>row['read']=true);
    await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>path=='ambassador-report/'?const AmbassadorM16Screen():CampusFeedScreen(path:path,title:label(row['kind'].toString()))));
    if(mounted)await load();
  }
  @override Widget build(BuildContext context) => ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_buildContent(context));
  Widget _buildContent(BuildContext context) =>Scaffold(appBar:AppBar(title:const Text('Campus notifications'),actions:[IconButton(onPressed:busy?null:load,icon:const Icon(Icons.refresh))]),body:!same?const Center(child:Text('Sign in again.')):ListView(children:[
const StudyHeroM08(title:'Stay in the loop',subtitle:'Review authorized updates and choose how to receive reminders.',icon:Icons.notifications_outlined,eyebrow:'CAMPUS INBOX'),const SizedBox(height:12),
    ListTile(title:const Text('Notification preferences and quiet hours'),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const NotificationSettings055()))),
    if(CampusPush054.available)Wrap(children:[TextButton(onPressed:()=>push(true),child:const Text('Enable remote reminders')),TextButton(onPressed:()=>push(false),child:const Text('Disable remote reminders'))]),
    if(busy)const LinearProgressIndicator(),
    const ListTile(title:Text('Local reminder history'),subtitle:Text('Generic reminders retained on this device. Open the relevant feature for details.')),
    for(final r in localReminders)ListTile(leading:const Icon(Icons.history),title:Text(r['title']?.toString()??'Campus Walk reminder'),subtitle:Text('${r['body']??''} · ${r['delivered']==true?'System notification posted':'Available in history; system delivery not confirmed'}')),
    if(localReminders.isEmpty)const ListTile(title:Text('No local reminders recorded.')),
    const Padding(padding:EdgeInsets.all(16),child:Text('Read status stays on this device. Connect to refresh authorized announcements and deadlines.')),
    if(online&&!busy&&rows.any(canSee))const SponsorPlacementR70(placement:'notifications_centre'),
    if(!online&&!busy)Padding(padding:const EdgeInsets.all(16),child:Text('${rows.length} previously seen update indicators. Reconnect to check current access.')),
    if(online)for(final r in rows.where(canSee))ListTile(leading:Icon(r['read']==true?Icons.notifications_none:Icons.notifications_active),title:Text(r['title']?.toString()??label(r['kind'].toString())),subtitle:Text(label(r['kind'].toString())),onTap:()=>open(r)),
    if(online&&!rows.any(canSee))const ListTile(title:Text('No current updates.')),
  ]));
}
