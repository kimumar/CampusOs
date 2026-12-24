import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../services/auth_api.dart';
import '../widgets/career_visual_r85.dart';
import '../widgets/remote_feature_gate_r36.dart';

String opportunityFundingR86(Map row) => switch(row['funding_status']) {
  'fully_funded' => 'Fully funded wording', 'partially_funded' => 'Partially funded wording',
  'stipend' => 'Stipend supported', 'unknown' || null => 'Funding not confirmed',
  _ => jobTextR85(row,'funding_status','Funding not confirmed').replaceAll('_',' '),
};
String opportunityDeadlineR86(Map row) {
  final date=DateTime.tryParse('${row['deadline']??''}');
  if(date!=null){final d=date.toLocal();return '${d.day.toString().padLeft(2,'0')}/${d.month.toString().padLeft(2,'0')}/${d.year} ${d.hour.toString().padLeft(2,'0')}:${d.minute.toString().padLeft(2,'0')} (local)';}
  return jobTextR85(row,'published_deadline','Not specified');
}
class OpportunityCardR86 extends StatelessWidget {
  const OpportunityCardR86({super.key,required this.row,required this.onOpen});
  final Map row;final VoidCallback? onOpen;
  @override Widget build(BuildContext context){
    final t=Theme.of(context);final c=t.colorScheme;
    return Card(elevation:0,margin:const EdgeInsets.only(bottom:12),color:c.surfaceContainerLow,
      shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(22),side:BorderSide(color:c.outlineVariant)),clipBehavior:Clip.antiAlias,
      child:InkWell(onTap:onOpen,child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Row(crossAxisAlignment:CrossAxisAlignment.start,children:[Container(padding:const EdgeInsets.all(11),decoration:BoxDecoration(color:c.primaryContainer,borderRadius:BorderRadius.circular(14)),child:Icon(Icons.school_outlined,color:c.onPrimaryContainer)),const SizedBox(width:12),Expanded(child:Text(jobTextR85(row,'title','Opportunity'),style:t.textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w800))),const Icon(Icons.chevron_right)]),
        const SizedBox(height:12),Wrap(spacing:8,runSpacing:8,children:[CareerTagR85(label:jobTextR85(row,'category','Opportunity').replaceAll('_',' '),icon:Icons.category_outlined),CareerTagR85(label:opportunityFundingR86(row),icon:Icons.payments_outlined,primary:row['funding_status']=='fully_funded')]),
        if(row['reasons'] is List)...[const SizedBox(height:8),Text((row['reasons'] as List).join(' · '),style:t.textTheme.bodySmall)],
        if(row['editorial_note'] is String)...[const SizedBox(height:8),Text(row['editorial_note'] as String,maxLines:3,overflow:TextOverflow.ellipsis)],
        const Divider(height:24),Row(children:[Expanded(child:Text('Deadline: ${opportunityDeadlineR86(row)}')),Text('View details',style:t.textTheme.labelLarge?.copyWith(color:c.primary))]),
      ]))));
  }
}

class OpportunityDetailR86 extends StatefulWidget {
  const OpportunityDetailR86({super.key,required this.id});final int id;
  @override State<OpportunityDetailR86> createState()=>_OpportunityDetailR86State();
}
class _OpportunityDetailR86State extends State<OpportunityDetailR86>{
  final epoch=AuthApi.sessionGeneration;Map<String,dynamic>? row;Map<String,dynamic>? match;
  bool busy=false;String? error;String? action;
  bool get allowed=>mounted&&epoch==AuthApi.sessionGeneration&&AuthApi.canOpenCwic('opportunities/');
  Future<Map<String,dynamic>> _fresh()async{
    final data=await AuthApi.cwic('opportunities/${widget.id}/detail/');
    if(!allowed||data['id']!=widget.id)throw StateError('Opportunity access changed.');
    return data;
  }
  @override void initState(){super.initState();_load();}
  Future<void> _load()async{
    if(busy||!allowed)return;setState((){busy=true;row=null;error=null;match=null;action=null;});
    try{final data=await _fresh();if(allowed)setState(()=>row=data);}
    catch(e){if(allowed)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _apply()async{
    if(!allowed||busy||row==null)return;final old=row!['source_url'];
    setState((){busy=true;error=null;action=null;});
    try{
      final data=await _fresh();if(!allowed)return;setState(()=>row=data);
      final uri=jobApplicationUriR85(data['source_url']);
      if(uri==null)throw StateError('Official link unavailable.');
      if(old!=data['source_url']){setState(()=>action='The official link changed. Review the updated details and tap again.');return;}
      if(!mounted||!allowed)return;final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Open official source?'),content:Text('You are leaving Campus Walk for ${uri.host}. Check the full requirements and deadline.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]));
      if(confirmed!=true||!allowed)return;
      final last=await _fresh();if(!allowed)return;
      if(last['source_url']!=data['source_url']){setState((){row=last;action='The official link changed. Review before opening.';});return;}
      if(!await launchUrl(uri,mode:LaunchMode.externalApplication))throw StateError('Unable to open official source.');
    }catch(e){if(allowed)setState((){row=null;error=AuthApi.verificationMessage(e);});}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _review()async{
    if(!allowed||busy||row==null)return;setState((){busy=true;action=null;});
    try{final result=await AuthApi.cwic('opportunities/${widget.id}/match/');if(allowed)setState(()=>match=result);}
    catch(e){if(allowed)setState(()=>action=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _save()async{
    if(!allowed||busy||row==null)return;setState((){busy=true;action=null;});
    try{
      // The current server endpoint must still permit access before creating a record.
      await _fresh();if(!allowed)return;
      final data=await AuthApi.cwic('opportunities/applications/',method:'POST',data:{'id':widget.id,'status':'saved','preserve_existing':true});
      if(allowed)setState(()=>action=data['status'] is String?'Application status: ${data['status']}':'Opportunity saved.');
    }catch(e){if(allowed)setState(()=>action=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Widget _panel(BuildContext context,String title,List<Widget> children){final c=Theme.of(context).colorScheme;return Card(elevation:0,color:c.surfaceContainerLow,shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(20),side:BorderSide(color:c.outlineVariant)),child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(title,style:Theme.of(context).textTheme.titleLarge),const SizedBox(height:10),...children])));}
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,_,child)=>RemoteFeatureGateR36(feature:'opportunities',builder:_content));
  Widget _content(BuildContext context){
    final data=row;final t=Theme.of(context);final c=t.colorScheme;
    return Scaffold(appBar:AppBar(title:const Text('Opportunity details'),actions:[IconButton(tooltip:'Refresh',onPressed:busy||!allowed?null:_load,icon:const Icon(Icons.refresh))]),
      body:!allowed?const Center(child:Text('Opportunity access unavailable.')):data==null?Center(child:busy?const CircularProgressIndicator():Padding(padding:const EdgeInsets.all(20),child:Column(mainAxisSize:MainAxisSize.min,children:[Text(error??'Opportunity unavailable.'),TextButton(onPressed:_load,child:const Text('Retry'))]))):ListView(padding:const EdgeInsets.all(16),children:[
        Container(padding:const EdgeInsets.all(20),decoration:BoxDecoration(color:c.primaryContainer,borderRadius:BorderRadius.circular(24)),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Icon(Icons.school_outlined,color:c.onPrimaryContainer,size:36),const SizedBox(height:12),Text(jobTextR85(data,'title','Opportunity'),style:t.textTheme.headlineSmall?.copyWith(color:c.onPrimaryContainer,fontWeight:FontWeight.w800)),const SizedBox(height:8),Text(jobTextR85(data,'category','Opportunity').replaceAll('_',' '),style:TextStyle(color:c.onPrimaryContainer))])),
        _panel(context,'Funding & deadline',[CareerTagR85(label:opportunityFundingR86(data),icon:Icons.payments_outlined),const SizedBox(height:10),Text('Deadline: ${opportunityDeadlineR86(data)}'),for(final key in ['funding_excerpt','deadline_excerpt','editorial_note','source_attribution'])if(jobTextR85(data,key,'').isNotEmpty)Padding(padding:const EdgeInsets.only(top:8),child:Text(data[key].toString()))]),
        _panel(context,'Academic eligibility',[const Text('Review the official criteria. Verification of a listing is not a guarantee of your individual eligibility.'),TextButton.icon(onPressed:busy?null:_review,icon:const Icon(Icons.fact_check_outlined),label:const Text('Check my academic eligibility')),if(match?['reasons'] is List)for(final reason in match!['reasons'] as List)Text(reason.toString()),if(match?['minimum_cgpa']!=null)Text('Published CGPA threshold: ${match!['minimum_cgpa']} / ${match!['cgpa_scale']}')]),
        _panel(context,'Your application',[OutlinedButton.icon(onPressed:busy?null:_save,icon:const Icon(Icons.bookmark_border),label:const Text('Save opportunity')),if(action!=null)Text(action!)]),
        if(busy)const LinearProgressIndicator(),
      ]),bottomNavigationBar:allowed&&data!=null?SafeArea(child:Padding(padding:const EdgeInsets.all(16),child:FilledButton.icon(onPressed:busy?null:_apply,icon:const Icon(Icons.open_in_new),label:const Text('Open official source')))):null);
  }
}
