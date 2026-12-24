import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/auth_api.dart';
import '../services/dashboard_sync_m16.dart';
import '../services/policy_refresh_m09.dart';
import '../widgets/study_visual_m08.dart';
import 'quick_cv034e.dart';
import 'campus_career056.dart';
import 'campus_network050.dart';

/// Online, account-scoped appointment, lead and reward-ledger interface.
class AmbassadorM16Screen extends StatefulWidget {
  const AmbassadorM16Screen({super.key});
  @override State<AmbassadorM16Screen> createState()=>_AmbassadorM16State();
}
class _AmbassadorM16State extends State<AmbassadorM16Screen> {
  final int epoch=AuthApi.sessionGeneration;
  Map<String,dynamic> data={};
  bool busy=false;
  String? beforeWeek;
  late final PolicyRefreshM09 _policyRefresh;
  String? error;
  bool get allowed=>epoch==AuthApi.sessionGeneration&&AuthApi.canOpenAmbassadorCentre;
  List<Map<String,dynamic>> rows(String key){
    final value=data[key];
    return value is List?value.whereType<Map>().map((r)=>Map<String,dynamic>.from(r)).toList():[];
  }
  @override void initState(){super.initState();
    _policyRefresh=PolicyRefreshM09(visible:()=>mounted&&ModalRoute.of(context)?.isCurrent==true,
      reload:()async{if(busy)return false;await refresh();return mounted&&data.isNotEmpty;},
      invalidate:(){if(mounted)setState(()=>data={});},
      onVerified:(){if(mounted)setState((){});});
    _policyRefresh.start();
  }
  @override void dispose(){_policyRefresh.dispose();super.dispose();}
  Future<void> refresh([Map<String,dynamic>? action]) async {
    if(!mounted||busy||!allowed)return;
    setState((){busy=true;error=null;data={};});
    try{final result=await AuthApi.ambassadorM16(action,beforeWeek:beforeWeek);if(mounted&&allowed){DashboardSyncM16.adopt(result['dashboard_sync']);setState(()=>data=result);}}
    catch(_){if(mounted&&allowed)setState(()=>error='Could not verify current appointment details. Reconnect and refresh.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> accept(Map<String,dynamic> row) async {
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Accept this exact agreement?'),content:SingleChildScrollView(child:Text('${row['agreement']}')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Accept'))]));
    if(ok==true&&mounted&&allowed)await refresh({'action':'accept','appointment':row['id'],'agreement_sha256':row['agreement_sha256']});
  }
  Future<void> lead(Map<String,dynamic> row) async {
    final revision=data['dashboard_sync']?['policy_revision'];
    if(revision is! String)return;
    String title='',desc='',amount='';
    const categories=['sponsorship','advertising','challenge','campus_business','licensing','employer','renewal'];
    String category=categories.first;final key=GlobalKey<FormState>();
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:const Text('Submit commercial lead'),content:SingleChildScrollView(child:Form(key:key,child:Column(mainAxisSize:MainAxisSize.min,children:[
      TextFormField(onChanged:(v)=>title=v,maxLength:160,decoration:const InputDecoration(labelText:'Title'),validator:(v)=>v==null||v.trim().isEmpty?'Required':null),
      DropdownButtonFormField<String>(initialValue:category,isExpanded:true,items:categories.map((v)=>DropdownMenuItem(value:v,child:Text(v))).toList(),onChanged:(v){if(v!=null)update(()=>category=v);}),
      TextFormField(onChanged:(v)=>desc=v,maxLength:2000,maxLines:3,decoration:const InputDecoration(labelText:'Description'),validator:(v)=>v==null||v.trim().isEmpty?'Required':null),
      TextFormField(onChanged:(v)=>amount=v,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Estimated net proceeds (whole ₦)'),validator:(v){final n=int.tryParse(v??'');return n==null||n<1||n>10000000000?'Enter a positive valid amount':null;}),
    ]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(key.currentState?.validate()==true)Navigator.pop(ctx,{'action':'lead','appointment':row['id'],'title':title.trim(),'category':category,'description':desc.trim(),'proposed_net_kobo':int.parse(amount)*100,'policy_revision':revision});},child:const Text('Submit for review'))])));
    if(result!=null&&mounted&&allowed){
      try{if(await PolicyRefreshM09.currentRevision()!=revision){await refresh();if(mounted)setState(()=>error='Policy changed. Review the current terms before submitting.');return;}}
      catch(_){if(mounted)setState(()=>error='Policy could not be verified. No lead submitted.');return;}
      await refresh(result);
    }
  }
  String naira(dynamic kobo)=>kobo is num?'₦${(kobo/100).toStringAsFixed(2)}':'Unavailable';
  Widget dashboardSyncCard(){
    final raw=data['dashboard_sync'];
    if(raw is! Map)return const SizedBox.shrink();
    final d=Map<String,dynamic>.from(raw);
    final service=d['service'] is Map?Map<String,dynamic>.from(d['service']):<String,dynamic>{};
    final wallet=d['wallet'] is Map?Map<String,dynamic>.from(d['wallet']):<String,dynamic>{};
    final stamp=DateTime.tryParse('${d['generated_at']??''}')?.toLocal();
    return StudyPanelM08(title:'Your rewards',icon:Icons.account_balance_wallet_outlined,children:[
      Text('Qualified balance',style:Theme.of(context).textTheme.labelLarge),
      Text(naira(wallet['additional_qualified_kobo']),style:Theme.of(context).textTheme.headlineMedium),
      Wrap(spacing:16,runSpacing:12,children:[
        Text('Pending review: ${naira(wallet['held_reward_kobo'])}'),
        Text('Recovery review: ${naira(wallet['recovery_receivable_kobo'])}'),
      ]),
      Text('${service['active_appointments']??0} active service appointments'),
      if(stamp!=null)Text('Updated ${MaterialLocalizations.of(context).formatMediumDate(stamp)}'),
      const Text('Verified balances are not a guarantee of immediate payout.'),
    ]);
  }
  Widget campaignCommissionCard()=>StudyPanelM08(title:'Advertising and listing commissions',icon:Icons.campaign_outlined,children:[
    if(rows('campaign_commissions').isEmpty)const Text('No qualifying advertising or listing commission records yet.'),
    for(final item in rows('campaign_commissions'))Padding(padding:const EdgeInsets.symmetric(vertical:6),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text(item['product_type']=='university_ad'?'University-targeted advertising':'Business/event listing',style:Theme.of(context).textTheme.titleSmall),
      Text('${item['business_label']??'Attributed business'}'),
      Text('Payment ${item['ordinal']} · Settled ${naira(item['gross_kobo'])}'),
      Text('Commission: ${naira(item['net_commission_kobo'])} · ${item['commission_payable']==true?(item['cash_eligible']==true?'Eligible under current withdrawal controls':'Held / not currently cash-eligible'):'No commission payable on this payment'}'),
      if(item['reason']=='initial'&&item['product_type']=='university_ad')Text('Initial university advertisement payment · ${item['commission_policy_version']}'),
      if(item['reason']=='window_expired')const Text('Historical commission window has ended.'),
      if(item['reason']=='cap_exhausted')const Text('The approved renewal commission limit has been reached.'),
      if(item['remaining_renewals']!=null)Text('Remaining renewals after this payment: ${item['remaining_renewals']}'),
      if(item['window_end']!=null)Text('Renewal commission window ends: ${item['window_end']}'),
      const Divider(height:12),
    ])),
  ]);
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_buildCentre(context));
  Widget _buildCentre(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Ambassador Centre'),actions:[IconButton(onPressed:busy?null:()=>refresh(),icon:const Icon(Icons.refresh),tooltip:'Refresh')]),body:!allowed?const Center(child:Text('This centre is available to appointed Campus Walk ambassadors.')):!_policyRefresh.isVerified?Center(child:Column(mainAxisSize:MainAxisSize.min,children:[Text(error??'Verifying current financial policy'),TextButton(onPressed:busy?null:()=>_policyRefresh.check(),child:const Text('Retry'))])):ListView(padding:const EdgeInsets.all(16),children:[
    const StudyHeroM08(title:'Your campus impact',subtitle:'Manage your appointment, performance and verified rewards.',icon:Icons.workspace_premium_outlined,eyebrow:'AMBASSADOR CENTRE'),
    const StudyNoticeM08(message:'Service and financial rewards require separate owner activation.'),
    if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!),
    dashboardSyncCard(),
    campaignCommissionCard(),
    const Text('Weekly performance evidence'),
    const Text('Reporting only. Provider history may be incomplete; not payout authority.'),
    for(final week in rows('weekly_reports')) Card(child:ExpansionTile(title:Text('${week['week']} · revision ${week['revision']}'),subtitle:Text('${week['ranking_status']}'),children:[
      if(week['individuals'] is List) for(final row in (week['individuals'] as List).whereType<Map>()) ListTile(title:Text('${row['role']} · ${row['score']} points'),subtitle:Text('Metrics: ${row['metrics']}\nSettlement evidence: ${row['subscription_evidence']}\nCommercial evidence: ${row['commercial_evidence'] ?? 'Not available'}\nReviews: ${row['conversion_review_count']}')),
    ])),
    if(rows('weekly_reports').length==12)TextButton(onPressed:busy?null:(){beforeWeek=rows('weekly_reports').last['week'].toString();refresh();},child:const Text('Older weekly reports')),
    if(beforeWeek!=null)TextButton(onPressed:busy?null:(){beforeWeek=null;refresh();},child:const Text('Latest weekly reports')),
    if(!busy&&error==null&&rows('appointments').isEmpty)const Text('No appointments found.'),
    for(final a in rows('appointments'))Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('${a['university']} · ${a['role']}',style:Theme.of(context).textTheme.titleMedium),Text('Status: ${a['state']}'),if(a['service_until']!=null)Text('Service expiry: ${a['service_until']}'),Text(a['service_active']==true?'Owner-approved service active':'No active service grant'),Text(a['institution_eligible']==true?'Institution verified':'Institution eligibility requires review'),
      ExpansionTile(title:const Text('Agreement'),children:[SelectableText('${a['agreement']}')]),
      if(a['institution_eligible']==true&&a['state']=='invited')FilledButton(onPressed:busy?null:()=>accept(a),child:const Text('Review and accept')),
      if(a['institution_eligible']==true&&(a['state']=='accepted'||a['service_active']==true))OutlinedButton(onPressed:busy?null:()=>lead(a),child:const Text('Submit commercial lead')),
    ]))),
    if(data['personal_terms'] is Map)...[
      Text('New referral policy: ${data['personal_terms']['kind']} · maximum ${naira(data['personal_terms']['maximum_kobo'])}'),
      if(data['personal_terms']['ambassador_activation_pending']==true) const Text('Enhanced ambassador personal commissions are not activated.'),
      const Text('Previously bound referrals keep their original terms.'),
    ],
    if(data['planning_policy_preview'] is Map)...[
      Text('Current planning policy (not an earned entitlement)',style:Theme.of(context).textTheme.titleMedium),
      Text('Monthly university eligible net profit pool: ${((data['planning_policy_preview']['monthly_university_net_profit_bps'] as num? ?? 0)/100).toStringAsFixed(2)}% (not activated)'),
      const Text('Historical earned rewards remain recorded; no new legacy campus or annual profit pools.'),
      Text('Personal commission maximum: ${naira(data['planning_policy_preview']['personal_max_kobo'])}'),
    ],
    if(data['reward_wallet'] is Map)...[
      Text('Reward wallet',style:Theme.of(context).textTheme.titleMedium),
      Text('Additional verified reward balance: ${naira(data['reward_wallet']['additional_qualified_kobo'])}'),
      Text('Held pending activation or review: ${naira(data['reward_wallet']['held_reward_kobo'])}'),
      Text('Recovery receivable under review: ${naira(data['reward_wallet']['recovery_receivable_kobo'])}'),
      Text(data['reward_wallet']['withdrawal_hold']==true?'Withdrawals held for financial review.':'No open financial review hold.'),
      Text(data['reward_wallet']['withdrawals_enabled']==true?'Unified reward withdrawals are owner-enabled.':'Unified reward withdrawals are not activated.'),
    ],
    if(data['reward_ledger'] is Map)...[
      Text('Recorded reward ledger',style:Theme.of(context).textTheme.titleMedium),
      for(final entry in (data['reward_ledger'] as Map).entries)
        Text('${entry.key}: ${naira(entry.value is Map?entry.value['net_kobo']:null)} net'),
    ],
    if(data['commercial_liability'] is Map && data['commercial_liability']['outstanding_kobo']!=0)...[
      Text('Booked commercial liability: ${naira(data['commercial_liability']['outstanding_kobo'])}'),
      Text('Commercial amount currently withdrawable: ${naira(data['commercial_liability']['withdrawable_kobo'])}'),
    ],
    Text('Commercial lead history',style:Theme.of(context).textTheme.titleMedium),
    for(final l in rows('commercial_leads'))ListTile(title:Text('${l['title']}'),subtitle:Text('${l['state']} · ${l['review_note']}')),
  ]));
}


/// Non-financial programme in the existing ambassador surface; never opens the appointed centre.
class CommunityAmbassadorM48AScreen extends StatefulWidget {
  const CommunityAmbassadorM48AScreen({super.key});
  @override State<CommunityAmbassadorM48AScreen> createState()=>_CommunityAmbassadorM48AState();
}
class _CommunityAmbassadorM48AState extends State<CommunityAmbassadorM48AScreen> {
  final epoch=AuthApi.sessionGeneration;
  Map<String,dynamic>? data;bool busy=false;String? error;
  bool get allowed=>epoch==AuthApi.sessionGeneration&&AuthApi.canOpenCommunityAmbassadorProgramme;
  @override void initState(){super.initState();refresh();}
  Future<void> refresh([Map<String,dynamic>? action])async{
    if(!mounted||busy||!allowed)return;setState((){busy=true;error=null;data=null;});
    try{final result=await AuthApi.communityAmbassadorM48A(action);if(mounted&&allowed)setState(()=>data=result);}
    catch(_){if(mounted&&allowed)setState(()=>error='Could not verify current membership. Review your institution, capacity and consent, then refresh.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> join(Map consent)async{
    final version=consent['version'],digest=consent['sha256'],text=consent['text'];if(version is! String||digest is! String||text is! String)return;
    final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Review community code of conduct'),content:SingleChildScrollView(child:Text(text)),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Accept and join free'))]));
    if(approved==true&&mounted&&allowed)await refresh({'action':'community_join','consent_version':version,'consent_sha256':digest,'accepted':true});
  }
  Future<void> leave()async{
    final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Leave community membership?'),content:const Text('This ends only your voluntary community membership. Existing appointments, subscriptions and earned balances are unaffected.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Leave'))]));
    if(approved==true&&mounted&&allowed)await refresh({'action':'community_leave'});
  }
  Future<void> study(Map module) async {
    final id=module['id'],digest=module['sha256'],questions=module['questions'],lessons=module['lessons'],trainingContext=module['training_context'];
    if(id is! String||digest is! String||trainingContext is! String||questions is! List||questions.length!=3||lessons is! List||questions.any((q)=>q is! Map||q['choices'] is! List))return;
    final reference=module['optional_reference'];
    final answers=List<int?>.filled(questions.length,null);bool acknowledged=false;
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(
      title:Text('${module['title']}'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Record: ${module['training_kind']} · Version ${module['version']}'),for(final lesson in lessons)Padding(padding:const EdgeInsets.symmetric(vertical:6),child:Text('$lesson')),
      if(reference is Map&&reference['items'] is List)ExpansionTile(title:const Text('Optional category-specific partnership reference'),children:[Text('${reference['policy']}'),for(final item in (reference['items'] as List).whereType<Map>())ListTile(title:Text('${item['category']}'),subtitle:Text('${item['guidance']}')),Text('${reference['version']}')]),
      if(module['completed']==true)const Text('Completed. You may review the lesson again.') else ...[
        for(int i=0;i<questions.length;i++)...[
          Text('${questions[i]['prompt']}',style:Theme.of(ctx).textTheme.titleSmall),
          for(int j=0;j<(questions[i]['choices'] as List).length;j++)RadioListTile<int>(value:j,groupValue:answers[i],title:Text('${questions[i]['choices'][j]}'),onChanged:(v)=>update(()=>answers[i]=v)),
        ],
        CheckboxListTile(value:acknowledged,title:const Text('I reviewed this lesson and am submitting my own answers.'),onChanged:(v)=>update(()=>acknowledged=v==true)),
      ]]),),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close')),
      if(module['completed']!=true)FilledButton(onPressed:acknowledged&&answers.every((a)=>a!=null)?()=>Navigator.pop(ctx,{'action':'community_training_submit','module':id,'training_context':trainingContext,'content_sha256':digest,'answers':answers.map((a)=>a!).toList(),'acknowledged':true}):null,child:const Text('Submit assessment')),
    ])));
    if(result!=null&&mounted&&allowed)await refresh(result);
  }
  Future<void> shareCredential(Map record,Map credentialData,bool enabled) async {
    final id=record['id'],rev=record['revision'],digest=credentialData['consent_sha256'],text=credentialData['consent'];
    if(id is! int||rev is! int||digest is! String||text is! String)return;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(enabled?'Enable public verification?':'Disable public verification?'),content:Text(enabled?text:'The current shared link will stop working.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:Text(enabled?'Consent and enable':'Disable'))]));
    if(ok==true&&mounted&&allowed)await refresh({'action':'community_credential_share','credential_id':id,'expected_revision':rev,'enabled':enabled,'consent_sha256':enabled?digest:''});
  }
  Future<void> copyTrainingRecord(Map record) async {
    if(!allowed||busy)return;
    final modules=record['modules'];if(modules is! List)return;
    final path=record['verify_path'];final uri=path is String&&path.startsWith('/api/v1/auth/growth/community-training/verify/')?Uri.tryParse(AuthApi.base)?.resolve(path):null;
    final text=<String>['Campus Walk internal training completion (not an accredited qualification)','Reference: ${record['reference']}','Institution: ${record['institution']}','Version: ${record['version']}','Issued: ${record['issued_at']}','Status: ${record['status']}',for(final m in modules.whereType<Map>())'${m['title']} — ${m['completed_at']}',if(uri!=null)'Public verification: $uri'].join('\n');
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Copy private training record?'),content:const Text('Copy the record to your clipboard. Only share it with someone you choose.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Copy'))]));
    if(ok==true&&mounted&&allowed){await Clipboard.setData(ClipboardData(text:text));if(mounted&&allowed)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Training record copied.')));}
  }
  Future<void> copyServicePortfolio(Map records) async {
    if(!allowed||busy)return;
    final entries=records['records'],portfolio=records['portfolio'];
    if(entries is! List||portfolio is! List)return;
    final lines=<String>['Campus Walk — private appointment and service record','Recorded evidence only; not employment, accreditation, earnings or hours worked.'];
    for(final r in entries.whereType<Map>()){
      lines.addAll(['','Appointment letter ${r['reference']} — ${r['status']}','${r['role']} · ${r['institution']}','Recorded activation ${r['activated_at']} · Issued ${r['issued_at']} · ${r['version']}']);
      final path=r['verify_path'];final uri=path is String&&path.startsWith('/api/v1/auth/growth/community-training/verify/')?Uri.tryParse(AuthApi.base)?.resolve(path):null;
      if(uri!=null)lines.add('Public verification: $uri');
    }
    for(final r in portfolio.whereType<Map>()){
      lines.addAll(['','${r['role']} · ${r['institution']} · ${r['state']}','Recorded activation ${r['activated_at']}']);
      final periods=r['recorded_service_intervals'];
      if(periods is! List){lines.add('Recorded service duration unavailable.');continue;}
      for(final interval in periods.whereType<Map>()) {
        lines.add('Recorded interval: ${interval['start']} — ${interval['end']}');
      }
      lines.add('Recorded elapsed service: ${r['recorded_service_seconds']} seconds (not hours worked).');
    }
    if(records['portfolio_truncated']==true)lines.add('Older history not included; contact support.');
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Copy private service portfolio?'),content:const Text('This copies your recorded appointment and service evidence to the clipboard. Share only by choice.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Copy'))]));
    if(ok==true&&mounted&&allowed){await Clipboard.setData(ClipboardData(text:lines.join('\n')));if(mounted&&allowed)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Service record copied.')));}
  }
  Future<void> proposeOutreach(Map outreach) async {
    if(!allowed||busy||outreach['templates'] is! List)return;
    final templates=(outreach['templates'] as List).whereType<Map>().where((t)=>t['id'] is String).toList();if(templates.isEmpty)return;
    String kind=templates.first['id'],scope='department',title='',venue='',start='',end='',capacity='';final form=GlobalKey<FormState>();
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:const Text('Propose nonfinancial outreach event'),content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[
      DropdownButtonFormField<String>(value:kind,decoration:const InputDecoration(labelText:'Template'),items:[for(final t in templates)DropdownMenuItem<String>(value:t['id'] as String,child:Text('${t['title']}'))],onChanged:(v){if(v!=null)update(()=>kind=v);}),
      Text('${templates.firstWhere((t)=>t['id']==kind)['agenda']}'),
      DropdownButtonFormField<String>(value:scope,decoration:const InputDecoration(labelText:'Scope'),items:[const DropdownMenuItem(value:'department',child:Text('Current department')),if(outreach['can_campus']==true)const DropdownMenuItem(value:'campus',child:Text('Campus'))],onChanged:(v){if(v!=null)update(()=>scope=v);}),
      TextFormField(maxLength:120,decoration:const InputDecoration(labelText:'Title'),onChanged:(v)=>title=v,validator:(v)=>v==null||v.trim().isEmpty?'Required':null),
      TextFormField(maxLength:160,decoration:const InputDecoration(labelText:'Venue (no personal contact details)'),onChanged:(v)=>venue=v,validator:(v)=>v==null||v.trim().isEmpty?'Required':null),
      TextFormField(decoration:const InputDecoration(labelText:'Start with timezone',hintText:'2026-12-20T14:00:00+01:00'),onChanged:(v)=>start=v,validator:(v)=>DateTime.tryParse(v??'')==null||!RegExp(r'(Z|[+-]\d\d:\d\d)$').hasMatch(v??'')?'ISO date and timezone required':null),
      TextFormField(decoration:const InputDecoration(labelText:'End with timezone',hintText:'2026-12-20T15:00:00+01:00'),onChanged:(v)=>end=v,validator:(v)=>DateTime.tryParse(v??'')==null||!RegExp(r'(Z|[+-]\d\d:\d\d)$').hasMatch(v??'')?'ISO date and timezone required':null),
      TextFormField(keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Capacity (1–1000)'),onChanged:(v)=>capacity=v,validator:(v){final n=int.tryParse(v??'');return n==null||n<1||n>1000?'1–1000 required':null;}),
      const Text('Owner review is required. No expense, earnings or campaign activation is authorized.')
    ]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(form.currentState?.validate()==true)Navigator.pop(ctx,{'action':'community_outreach_propose','kind':kind,'scope':scope,'title':title.trim(),'venue':venue.trim(),'starts_at':start.trim(),'ends_at':end.trim(),'capacity':int.parse(capacity)});},child:const Text('Submit for review'))])));
    if(result!=null&&mounted&&allowed)await refresh(result);
  }
  Future<void> outreachCheckin(Map event,Map outreach) async {
    if(!allowed||busy||event['id'] is! int||outreach['consent_sha256'] is! String)return;
    String code='';bool accepted=false;
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:Text('${event['title']} — check-in'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[Text('${outreach['consent']}'),TextField(maxLength:32,autocorrect:false,decoration:const InputDecoration(labelText:'Organizer’s check-in code'),onChanged:(v)=>update(()=>code=v.trim())),CheckboxListTile(value:accepted,onChanged:(v)=>update(()=>accepted=v==true),title:const Text('I consent voluntarily'))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:accepted&&RegExp(r'^[0-9a-f]{32}$').hasMatch(code)?()=>Navigator.pop(ctx,{'action':'community_outreach_checkin','event_id':event['id'],'code':code,'consent_sha256':outreach['consent_sha256'],'accepted':true}):null,child:const Text('Record check-in'))])));
    if(result!=null&&mounted&&allowed)await refresh(result);
  }
  Future<void> removeOutreachCheckin(Map event) async {
    if(!allowed||busy||event['id'] is! int)return;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Remove my check-in?'),content:const Text('Your check-in will no longer count toward event attendance. Historical audit records may be retained.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Remove'))]));
    if(ok==true&&mounted&&allowed)await refresh({'action':'community_outreach_withdraw','event_id':event['id']});
  }
  Future<void> applyFounding() async {
    const roles=['lead','growth','media','partnerships','community'];String role=roles.first,motivation='';bool adult=false;final form=GlobalKey<FormState>();
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:const Text('Apply for founding appointment'),content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[
      const Text('This is an application only. Screening, owner approval, agreement and activation remain separate.'),
      DropdownButtonFormField<String>(initialValue:role,items:roles.map((r)=>DropdownMenuItem(value:r,child:Text(r))).toList(),onChanged:(v){if(v!=null)update(()=>role=v);},decoration:const InputDecoration(labelText:'Preferred role')),
      TextFormField(maxLength:2000,maxLines:3,onChanged:(v)=>motivation=v,validator:(v)=>v==null||v.trim().isEmpty?'Motivation required':null,decoration:const InputDecoration(labelText:'Motivation')),
      CheckboxListTile(value:adult,onChanged:(v)=>update(()=>adult=v==true),title:const Text('I declare that I am at least 18 years old.')),
    ]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:adult?(){if(form.currentState?.validate()==true)Navigator.pop(ctx,{'action':'community_founding_apply','role':role,'motivation':motivation.trim(),'adult_attestation':true});}:null,child:const Text('Submit application'))])));
    if(result!=null&&mounted&&allowed)await refresh(result);
  }
  Future<void> withdrawFounding(Map application) async {
    final id=application['id'];if(id is! int)return;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Withdraw application?'),content:const Text('This withdraws the founding application only.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Withdraw'))]));
    if(ok==true&&mounted&&allowed)await refresh({'action':'community_founding_withdraw','application':id});
  }
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child){final current=data,member=current?['membership'],consent=current?['consent'],training=current?['training'],founding=current?['founding'],credentials=current?['training_credentials'],appointmentRecords=current?['appointment_credentials'],outreach=current?['outreach'],professional=current?['professional_routes'];return Scaffold(appBar:AppBar(title:const Text('Community ambassador programme'),actions:[IconButton(onPressed:busy?null:()=>refresh(),icon:const Icon(Icons.refresh),tooltip:'Refresh')]),body:!allowed?const Center(child:Text('Current verified student access required.')):ListView(padding:const EdgeInsets.all(16),children:[
    const StudyNoticeM08(message:'Free voluntary membership. Not a founding appointment, Plus subscription or commission entitlement.'),
    if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!),
    if(member is Map)...[Text('${member['university']} · ${member['state']}'),Text('Department: ${member['department']??'Unavailable'}'),if(member['role'] is String&&(member['role'] as String).isNotEmpty)Text('${member['role_scope']} · ${member['role']} (community role only)'),if(member['state']=='alumni')const Text('Alumni status recorded. Student community role and training access ended.') else Text(member['currently_eligible']==true?'Current membership eligible':'Membership is not currently eligible'),if(member['can_leave']==true)OutlinedButton(onPressed:busy?null:leave,child:const Text('Leave community membership'))],
    if(current!=null&&member==null)...[Text(current['institution_verified']==true?'Verified institution: ${current['university']}':'Verify your current academic institution before joining.'),if(consent is Map)Text('${consent['text']}'),if(current['can_join']==true&&consent is Map)FilledButton(onPressed:busy?null:()=>join(consent),child:const Text('Review and join free')) else const Text('Enrolment is not currently available for your institution, capacity or account policy.')],
    if(training is List&&training.isNotEmpty)...[
      const SizedBox(height:16),const Text('Ambassador training'),const Text('Optional learning. Choose relevant courses; all five are not required. Individual completed modules can receive reviewed records. No accredited qualification or financial entitlement.'),
      for(final module in training.whereType<Map>())ListTile(title:Text('${module['title']} · ${module['training_kind']} · Optional'),subtitle:Text(module['completed']==true?'Completed · ${module['version']}':module['last_score']==null?'Not yet assessed':'Last score ${module['last_score']}/3 · Attempts ${module['attempts']}'),trailing:const Icon(Icons.chevron_right),onTap:busy?null:()=>study(module)),
    ],
    if(credentials is Map&&credentials['records'] is List&&(credentials['records'] as List).isNotEmpty)...[
      const SizedBox(height:16),const Text('Reviewed training records'),const Text('Internal learning evidence only. Public verification does not establish identity or accreditation.'),
      for(final record in (credentials['records'] as List).whereType<Map>())Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text(record['record_kind']=='module'?'Reviewed individual module':'Full optional curriculum'),Text('${record['institution']} · ${record['version']}'),Text('${record['status']} · Issued ${record['issued_at']}'),if(record['recognition_badge'] is String&&record['status']=='valid')Chip(label:Text(record['recognition_badge'] as String),avatar:const Icon(Icons.verified_outlined)),SelectableText('${record['reference']}'),
        if(record['verify_path'] is String)OutlinedButton(onPressed:busy?null:()=>shareCredential(record,credentials,false),child:const Text('Disable public verification')) else if(record['status']=='valid')OutlinedButton(onPressed:busy?null:()=>shareCredential(record,credentials,true),child:const Text('Enable public verification')),
        TextButton(onPressed:busy?null:()=>copyTrainingRecord(record),child:const Text('Copy training record')),
      ]))),
    ],
    if(appointmentRecords is Map&&appointmentRecords['records'] is List&&appointmentRecords['portfolio'] is List&&((appointmentRecords['records'] as List).isNotEmpty||(appointmentRecords['portfolio'] as List).isNotEmpty))...[ 
      const SizedBox(height:16),const Text('Appointment letters and service portfolio'),const Text('Recorded evidence only. Public verification does not establish identity or employment.'),
      for(final record in (appointmentRecords['records'] as List).whereType<Map>())Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('${record['role']} · ${record['institution']}'),Text('${record['status']} · Issued ${record['issued_at']}'),SelectableText('${record['reference']}'),Text('Recorded activation ${record['activated_at']}'),
        if(record['verify_path'] is String)OutlinedButton(onPressed:busy?null:()=>shareCredential(record,appointmentRecords,false),child:const Text('Disable public verification')) else if(record['status']=='valid')OutlinedButton(onPressed:busy?null:()=>shareCredential(record,appointmentRecords,true),child:const Text('Enable public verification')),
      ]))),
      for(final item in (appointmentRecords['portfolio'] as List).whereType<Map>())ListTile(title:Text('${item['role']} · ${item['institution']}'),subtitle:Text(item['recorded_service_seconds'] is! num?'Recorded duration unavailable':'${item['state']} · Recorded elapsed service ${((item['recorded_service_seconds'] as num)/86400).toStringAsFixed(2)} days (not days worked)')),
      if(appointmentRecords['portfolio_truncated']==true)const Text('Older records not included; contact support.'),
      TextButton(onPressed:busy?null:()=>copyServicePortfolio(appointmentRecords),child:const Text('Copy private service record')),
    ],
    if(professional is Map&&[professional['cv'],professional['gigs'],professional['opportunities'],professional['circles']].contains(true))...[ 
      const SizedBox(height:16),const Text('Professional development'),const Text('Existing services only. Membership does not grant additional access, a job, or a mentor. You decide what service records to include in your CV.'),
      if(professional['cv']==true&&AuthApi.canOpenCvOnline)ListTile(title:const Text('Open Quick CV Builder'),onTap:busy?null:(){if(allowed&&AuthApi.canOpenCvOnline)Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const QuickCv034e()));}),
      if((professional['gigs']==true&&AuthApi.canOpenPaidOnline)||(professional['opportunities']==true&&AuthApi.canOpenCwic('opportunities/')))ListTile(title:const Text('Open existing Gigs and Opportunities'),onTap:busy?null:(){if(allowed&&((professional['gigs']==true&&AuthApi.canOpenPaidOnline)||(professional['opportunities']==true&&AuthApi.canOpenCwic('opportunities/'))))Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusCareer056()));}),
      if(professional['circles']==true&&AuthApi.canOpenCwic('circles/'))ListTile(title:const Text('Study Circles and peer mentorship'),subtitle:const Text('Select an eligible circle and use its existing mentorship request workflow.'),onTap:busy?null:(){if(allowed&&AuthApi.canOpenCwic('circles/'))Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusFeedScreen(path:'circles/',title:'Study Circles')));}),
    ],
    if(outreach is Map&&outreach['events'] is List)...[
      const SizedBox(height:16),const Text('Campus outreach and workshops'),const Text('Nonfinancial events. Code check-ins do not establish physical presence, learning or acquisition.'),
      if(outreach['can_propose']==true)FilledButton(onPressed:busy?null:()=>proposeOutreach(outreach),child:const Text('Propose event')),
      for(final event in (outreach['events'] as List).whereType<Map>())Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('${event['title']} · ${event['state']}'),Text('${event['scope']} · ${event['starts_at']} – ${event['ends_at']}'),if(event['venue'] is String)Text(event['venue'] as String),Text('${event['agenda']}'),
        if(event['owned']==true)Text('Code-confirmed check-ins: ${event['checkin_count']}'),
        if(event['checkin_code'] is String)...[const Text('Private check-in code (share only with participants):'),SelectableText(event['checkin_code'] as String)],
        if(event['can_checkin']==true)FilledButton(onPressed:busy?null:()=>outreachCheckin(event,outreach),child:const Text('Record voluntary check-in')),
        if(event['checked_in']==true)OutlinedButton(onPressed:busy?null:()=>removeOutreachCheckin(event),child:const Text('Remove my check-in')),
      ]))),
    ],
    if(!AuthApi.canOpenAmbassadorCentre&&founding is Map)...[
      const SizedBox(height:16),const Text('Founding ambassador application'),const Text('Separate owner-reviewed appointment. No automatic upgrade.'),
      if(founding['can_apply']==true)FilledButton(onPressed:busy?null:applyFounding,child:const Text('Apply for founding appointment')),
      if(founding['application'] is Map)...[
        Text('${founding['application']['preferred_role']} · ${founding['application']['state']}'),
        if(['submitted','shortlisted','reserve'].contains(founding['application']['state']))OutlinedButton(onPressed:busy?null:()=>withdrawFounding(founding['application']),child:const Text('Withdraw application')),
      ],
    ]
  ]));});
}
