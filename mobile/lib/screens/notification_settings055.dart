import '../widgets/study_visual_m08.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/academic_notifications.dart';

class NotificationSettings055 extends StatefulWidget {
  const NotificationSettings055({super.key});
  @override State<NotificationSettings055> createState()=>_NotificationSettings055State();
}
class _NotificationSettings055State extends State<NotificationSettings055> {
  final session=AuthApi.sessionGeneration;
  final account=AuthApi.account?['id']?.toString();
  final categories=<String>{};
  bool busy=true,loaded=false,enabled=true,quiet=false;
  int start=21*60,end=6*60;
  String? error;
  bool get same=>session==AuthApi.sessionGeneration&&account!=null&&account==AuthApi.account?['id']?.toString();
  @override void initState(){super.initState();load();}
  Future<void> load() async {
    try{final data=await AuthApi.cwic('notifications/preferences/');if(!mounted||!same)return;
      final raw=data['categories'];if(raw is! List)throw const FormatException('Invalid settings');
      setState((){categories..clear()..addAll(raw.whereType<String>());enabled=data['remote_enabled']==true;quiet=data['quiet_start_utc'] is int&&data['quiet_end_utc'] is int;start=data['quiet_start_utc'] as int? ?? 21*60;end=data['quiet_end_utc'] as int? ?? 6*60;loaded=true;error=null;});
    }catch(_){if(mounted)setState(()=>error='Unable to load preferences.');}finally{if(mounted)setState(()=>busy=false);}
  }
  String format(int value)=>'${(value~/60).toString().padLeft(2,'0')}:${(value%60).toString().padLeft(2,'0')} UTC';
  Future<void> pick(bool first) async {
    final current=first?start:end;
    final v=await showTimePicker(context:context,initialTime:TimeOfDay(hour:current~/60,minute:current%60),helpText:'Choose time in UTC');
    if(v!=null&&mounted)setState((){if(first){start=v.hour*60+v.minute;}else{end=v.hour*60+v.minute;}});
  }
  Future<void> save() async {
    if(busy||!same||!loaded)return;
    if(quiet&&start==end){setState(()=>error='Start and end must differ.');return;}
    setState((){busy=true;error=null;});
    try{await AuthApi.cwic('notifications/preferences/',method:'PUT',data:{'categories':categories.toList(),'remote_enabled':enabled,'quiet_start_utc':quiet?start:null,'quiet_end_utc':quiet?end:null});if(mounted&&same){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Remote notification preferences saved.')));Navigator.of(context).pop();}}
    catch(_){if(mounted)setState(()=>error='Unable to save preferences.');}finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> localQuiet() async {
    if(!same)return;
    final hours=AcademicNotifications.quietHours;
    final a=await showTimePicker(context:context,initialTime:TimeOfDay(hour:hours[0]~/60,minute:hours[0]%60),helpText:'Local quiet hours start');
    if(a==null||!mounted||!same)return;
    final b=await showTimePicker(context:context,initialTime:TimeOfDay(hour:hours[1]~/60,minute:hours[1]%60),helpText:'Local quiet hours end');
    if(b==null||!mounted||!same)return;
    try{await AcademicNotifications.setQuietHours(a.hour*60+a.minute,b.hour*60+b.minute);if(mounted&&same)setState(()=>error=null);}
    catch(_){if(mounted)setState(()=>error='Local quiet hours must have distinct start and end times.');}
  }
  Future<void> editLeads(String kind) async {
    if(!same)return;
    final controller=TextEditingController(text:AcademicNotifications.reminderLeads(kind).join(', '));
    try {
      final raw=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Reminder times'),content:TextField(controller:controller,keyboardType:TextInputType.text,decoration:const InputDecoration(helperText:'Minutes before event, comma-separated. Empty disables.',helperMaxLines:3)),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(ctx,controller.text),child:const Text('Save'))]));
      if(raw==null||!mounted||!same)return;
      final minutes=raw.trim().isEmpty?<int>[]:raw.split(',').map((v)=>int.parse(v.trim())).toList();
      await AcademicNotifications.setReminderLeads(kind,minutes);
      if(mounted&&same)setState(()=>error=null);
    }catch(_){if(mounted&&same)setState(()=>error='Enter up to four distinct intervals, 1–10080 minutes.');}
    finally{controller.dispose();}
  }
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Remote notification preferences')),body:ListView(padding:const EdgeInsets.all(16),children:[const StudyHeroM08(title: 'Stay informed on your terms', subtitle: 'Choose the updates and quiet hours that fit your study routine.', icon: Icons.notifications_none_rounded, eyebrow: 'NOTIFICATION PREFERENCES'),const SizedBox(height:12),
    const Text('These controls govern new remote update signals. Current authorized updates remain available in your inbox. Local academic reminders have separate controls.'),
    if(same&&AuthApi.hasUnlimitedAcademicUsage)SwitchListTile(title:const Text('Adaptive study reminders'),subtitle:const Text('Reminders from your saved plan and revision evidence.'),value:AcademicNotifications.adaptiveEnabled,onChanged:(v)async{await AcademicNotifications.setAdaptiveEnabled(v);if(mounted&&same)setState((){});}),
    if(same) for(final entry in {'class':'Lecture reminders','exam':'Examination reminders','assignment':'Assignment reminders','study':'Study session reminders'}.entries) ListTile(title:Text(entry.value),subtitle:Text(AcademicNotifications.reminderLeads(entry.key).isEmpty?'Off':'${AcademicNotifications.reminderLeads(entry.key).join(", ")} minutes before'),onTap:()=>editLeads(entry.key)),
    if(same)SwitchListTile(title:const Text('Allow critical exam reminders during quiet hours'),subtitle:const Text('Optional: only your saved exam/test reminders within 2 hours of the event. Does not override system notification permissions.'),value:AcademicNotifications.criticalExamEnabled,onChanged:(v)async{await AcademicNotifications.setCriticalExamEnabled(v);if(mounted&&same)setState((){});}),
    if(same) ListTile(title:const Text('Local academic quiet hours'),onTap:localQuiet,subtitle:const Text('Device-local time; separate from remote UTC settings.')),
    if(error!=null)Text(error!),if(busy)const LinearProgressIndicator(),if(!loaded&&!busy)TextButton(onPressed:load,child:const Text('Retry')),
    if(loaded&&same)...[
      SwitchListTile(title:const Text('Remote update signals'),value:enabled,onChanged:busy?null:(v)=>setState(()=>enabled=v)),
      for(final entry in {'connect':'Campus Connect','circle':'Study Circles','opportunity':'Opportunities'}.entries)CheckboxListTile(title:Text(entry.value),value:categories.contains(entry.key),onChanged:busy?null:(v)=>setState((){if(v==true){categories.add(entry.key);}else{categories.remove(entry.key);}})),
      SwitchListTile(title:const Text('Quiet hours (UTC)'),value:quiet,onChanged:busy?null:(v)=>setState(()=>quiet=v)),
      if(quiet)...[TextButton(onPressed:busy?null:()=>pick(true),child:Text('From ${format(start)}')),TextButton(onPressed:busy?null:()=>pick(false),child:Text('Until ${format(end)}'))],
      FilledButton(onPressed:busy?null:save,child:const Text('Save preferences')),
    ],
  ]));
}
