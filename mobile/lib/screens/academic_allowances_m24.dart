import '../widgets/feature_help_m01.dart';
import 'package:flutter/material.dart';
import '../services/academic_quota_m24.dart';
import '../services/auth_api.dart';
import '../widgets/study_visual_m08.dart';
import 'subscription055i_screen.dart';

class AcademicAllowancesM24 extends StatefulWidget {
  const AcademicAllowancesM24({super.key});
  @override State<AcademicAllowancesM24> createState()=>_AcademicAllowancesM24State();
}
class _AcademicAllowancesM24State extends State<AcademicAllowancesM24> {
  final epoch=AuthApi.sessionGeneration;
  bool busy=false;String? notice;
  static const connectedFeatures=<String,String>{'catch_up':'Automatic Catch-Up','exam_rescue':'Exam Rescue','collaboration':'Collaborative study','active_challenges':'Active personal challenges','saved_cgpa_scenarios':'Saved CGPA scenarios','collaboration_minutes':'Minutes per collaborative session','insight_history_days':'Advanced insight history (days)','study_templates':'Study templates'};
  Map<String,dynamic> status={};List<Map<String,dynamic>> savedSlots=[];final reserved=<String,int>{};
  bool get valid=>epoch==AuthApi.sessionGeneration&&AuthApi.hasAcademicIntelligence;
  @override void initState(){super.initState();_load();}
  Future<void> _load({String? prepare,bool reconnect=false})async {
    if(busy||!valid)return;setState(()=>busy=true);
    try{
      for(final key in AcademicQuotaM24.offlineFeatures.keys){reserved[key]=await AcademicQuotaM24.reserved(key);}
      if(!AuthApi.onlineAcademicTools&&prepare==null&&!reconnect){
        if(mounted&&valid)setState((){status={};savedSlots=[];notice='Offline: reserved units remain usable until their expiry. Connect to refresh or reserve units.';});return;
      }
      if(prepare!=null)await AcademicQuotaM24.prepareOffline(prepare);
      final data=await AuthApi.academicUsageStatus();
      final conflicts=prepare==null&&AuthApi.onlineAcademicTools?await AcademicQuotaM24.reconcileOffline():0;
      for(final key in AcademicQuotaM24.offlineFeatures.keys){reserved[key]=await AcademicQuotaM24.reserved(key);}
      if(mounted&&valid)setState((){status=Map<String,dynamic>.from(data['features'] as Map);savedSlots=(data['saved_scenarios'] as List? ?? []).whereType<Map>().map((v)=>Map<String,dynamic>.from(v)).toList();notice=conflicts>0?'Some offline reservations conflicted with server records and were blocked. No consumed units were restored.':prepare==null?null:AuthApi.hasUnlimitedAcademicUsage?'Plus has no plan-based allowance to reserve.':'One unit reserved on this device.';});
    }catch(e){if(mounted&&valid)setState((){if(!AuthApi.onlineAcademicTools){status={};savedSlots=[];}notice=e.toString();});}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _release(Map<String,dynamic> slot) async {
    if(busy||!valid)return;
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Release saved scenario slot?'),content:const Text('Use this if the original device is lost or you no longer need its saved slot. Private copies remain available as historical records. This does not restore simulation usage.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Release slot'))]));
    if(confirmed!=true||!mounted||!valid)return;
    setState(()=>busy=true);
    try {await AuthApi.academicActiveSlot('saved_cgpa_scenarios',slot['handle'] as String,release:true,reservationHandle:true);}
    catch(e){if(mounted&&valid)setState(()=>notice=e.toString());return;}
    finally{if(mounted)setState(()=>busy=false);}
    if(mounted&&valid)await _load();
  }
  String _slotDate(BuildContext context,Object? value){final date=DateTime.tryParse('$value')?.toLocal();return date==null?'Date unavailable':MaterialLocalizations.of(context).formatMediumDate(date);}
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Academic allowances'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Academic allowances',steps:['Review your current usage and reset dates.','Reserve a supported offline unit before disconnecting.','Review active reservations and release unused slots where permitted.'])))),body:!valid?const StudyAccessM08(message:'Academic access changed.'):StudyPageM08(children:[
    StudyHeroM08(title:AuthApi.hasUnlimitedAcademicUsage?'Unlimited Plus':'Make your allowance work for you',subtitle:'Your saved work and essential tools are always available. Prepare optional advanced actions before going offline.',icon:Icons.offline_bolt_outlined,eyebrow:'YOUR STUDY ACCESS'),
    if(busy)const LinearProgressIndicator(),if(notice!=null)StudyNoticeM08(message:notice!),
    if(!AuthApi.hasUnlimitedAcademicUsage)...[
      const Text('A reserved unit is counted against your current allowance immediately, remains on this device and expires within 24 hours or at the Lagos reset date, whichever comes first, even if unused. Refreshing reports spent units without restoring them. Internet-only tools still require a connection.'),
      for(final entry in connectedFeatures.entries) StudyPanelM08(title:entry.value,icon:Icons.insights_outlined,children:[
        if(status[entry.key] is Map)...[
          Text('Allowance: ${status[entry.key]['limit']??"Unlimited"}'),
          if(status[entry.key]['remaining']!=null) Text('${status[entry.key]['remaining']} remaining'),
          if(status[entry.key]['reset_date']!=null) Text('Resets ${status[entry.key]['reset_date']} (Lagos)'),
          if(status[entry.key]['resets_at']!=null) Text('Next available slot: ${_slotDate(context,status[entry.key]['resets_at'])}'),
        ]else const Text('Connect to refresh the current allowance.'),
      ]),
      for(final entry in AcademicQuotaM24.offlineFeatures.entries)StudyPanelM08(title:entry.value,icon:Icons.insights_outlined,children:[
        Text(status[entry.key] is Map?'Online allowance remaining: ${status[entry.key]['remaining']??"Unlimited"} · resets ${status[entry.key]['reset_date']} (Lagos)':'Connect to refresh your remaining allowance.'),
        Text('Reserved on this device: ${reserved[entry.key]??0}'),
        OutlinedButton.icon(onPressed:busy||!AuthApi.onlineAcademicTools||status[entry.key] is! Map||(status[entry.key]['remaining'] as int? ?? 0)<1?null:()=>_load(prepare:entry.key),icon:const Icon(Icons.download_for_offline_outlined),label:const Text('Reserve one unit')),
      ]),
      TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const Subscription055iScreen())),child:const Text('Explore unlimited Plus')),
    ],
    StudyPanelM08(title:'Saved scenario slots',icon:Icons.bookmarks_outlined,children:[
      const Text('Manage account-wide saved slots, including reservations on an unavailable device. Your private saved content is not uploaded here.'),
      if(savedSlots.isEmpty)const Text('No reserved scenario slots to display. Refresh while online.'),
      for(final slot in savedSlots) ListTile(title:const Text('Saved scenario reservation'),subtitle:Text(_slotDate(context,slot['created_at'])),trailing:TextButton(onPressed:busy?null:()=>_release(slot),child:const Text('Release'))),
    ]),
    OutlinedButton(onPressed:busy?null:()=>_load(reconnect:true),child:const Text('Refresh allowances')),
  ]));
}

/// Use only for the explicit quota-exhaustion response, not network throttles.
void showAcademicAllowanceNotice(BuildContext context,Object error){
  final message=error.toString();
  final exhausted=error is CampusAuthHttpException&&error.code=='free_quota_exhausted';
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(
    content:Text(exhausted?'$message Your existing work is safe.':message),
    duration:Duration(seconds:exhausted?8:4),
    action:exhausted?SnackBarAction(label:'View allowances',onPressed:(){
      if(context.mounted)Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const AcademicAllowancesM24()));
    }):null));
}
