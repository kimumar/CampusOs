import 'package:url_launcher/url_launcher.dart';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import '../services/auth_api.dart';
import '../screens/subscription055i_screen.dart';

/// One stable selection per mounted host, with no placeholder or retry loop.
class SponsorPlacementR70 extends StatefulWidget {
  const SponsorPlacementR70({super.key,required this.placement});
  final String placement;
  @override State<SponsorPlacementR70> createState()=>_SponsorPlacementR70State();
}
class _SponsorPlacementR70State extends State<SponsorPlacementR70> with WidgetsBindingObserver{
  static const _video=MethodChannel('campuswalk/sponsored-video-m27b');
  final epoch=AuthApi.sessionGeneration;
  final authority=AuthApi.remoteAccessFingerprint;
  final visit=AuthApi.newIdempotencyKey();
  final _cardKey=GlobalKey();
  ScrollPosition? _scroll;
  bool viewed=false,viewQueued=false;
  Map<String,dynamic>? offer;
  Uint8List? image;
  bool interacted=false,requested=false,loading=false,expanded=false,videoLoading=false,revoked=false;
  bool get accessible=>epoch==AuthApi.sessionGeneration && authority==AuthApi.remoteAccessFingerprint && AuthApi.mayDisplayUnsolicitedAds && (['weekly_report','daily_missions','exam_rescue','home'].contains(widget.placement)?AuthApi.onlineAcademicTools:const {'student_hub','student_finance_overview','career_tools_overview','documents_overview','personal_planner_overview','student_support_overview','profile_overview','notifications_centre'}.contains(widget.placement)?AuthApi.remoteFeatureEnabled('account'):AuthApi.canOpenCwic('connect/'));
  bool get visibleHost=>mounted&&WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed&&ModalRoute.isCurrentOf(context)!=false;
  bool get nativeVideo=>!kIsWeb&&(defaultTargetPlatform==TargetPlatform.android||defaultTargetPlatform==TargetPlatform.iOS);
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.remotePolicyChanges.addListener(_policyChanged);WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted&&visibleHost)_load();});}
  @override void didChangeDependencies(){super.didChangeDependencies();if(ModalRoute.isCurrentOf(context)==false){_stopVideo();revoked=true;offer=null;image=null;}final next=Scrollable.maybeOf(context)?.position;if(next!=_scroll){_scroll?.removeListener(_queueView);_scroll=next;_scroll?.addListener(_queueView);}_queueView();}
  void _queueView(){if(viewed||viewQueued||offer==null||!mounted)return;viewQueued=true;WidgetsBinding.instance.addPostFrameCallback((_){viewQueued=false;if(mounted)_measureView();});}
  Future<void> _measureView() async {
    if(viewed||!accessible||revoked||offer==null||WidgetsBinding.instance.lifecycleState!=AppLifecycleState.resumed||ModalRoute.of(context)?.isCurrent==false)return;
    final render=_cardKey.currentContext?.findRenderObject();
    if(render is! RenderBox||!render.attached||!render.hasSize)return;
    final bounds=render.localToGlobal(Offset.zero)&render.size;
    final viewport=Scrollable.maybeOf(context)?.context.findRenderObject();
    final screen=Offset.zero&MediaQuery.sizeOf(context);
    final area=viewport is RenderBox&&viewport.attached&&viewport.hasSize?screen.intersect(viewport.localToGlobal(Offset.zero)&viewport.size):screen;
    final visible=bounds.intersect(area);
    if(visible.isEmpty||bounds.isEmpty||visible.width*visible.height<bounds.width*bounds.height*.5)return;
    viewed=true;
    try{await AuthApi.commercialPlacementR70(widget.placement,token:offer!['token'].toString(),action:offer!['kind']=='internal_plus'?'internal_impression':'impression');}catch(_){/* measurement is optional, no retry loop */}
  }
  void _stopVideo(){if(nativeVideo)_video.invokeMethod<void>('stop').catchError((_){});}
  void _policyChanged(){if(!accessible&&mounted){_stopVideo();setState((){revoked=true;offer=null;image=null;});}}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state!=AppLifecycleState.resumed){_stopVideo();if(mounted)setState((){revoked=true;offer=null;image=null;});}else {
    _queueView();
  }}
  @override void dispose(){_scroll?.removeListener(_queueView);WidgetsBinding.instance.removeObserver(this);AuthApi.remotePolicyChanges.removeListener(_policyChanged);_stopVideo();super.dispose();}
  Future<void> _load() async {
    if(!accessible || !visibleHost || revoked || loading || requested)return;
    requested=true;loading=true;
    try{final data=await AuthApi.commercialPlacementR70(widget.placement,visit:visit);
      if(mounted&&visibleHost&&accessible&&!revoked&&data['promotion'] is Map){setState(()=>offer=Map<String,dynamic>.from(data['promotion'] as Map));_queueView();}
    }catch(_){/* optional content never blocks academic access */}finally{loading=false;}
  }
  Future<void> _interact() async {
    if(!accessible||!visibleHost||revoked||offer==null||interacted||offer?['kind']=='internal_plus')return;
    final token=offer!['token'].toString();interacted=true;
    try {
      await AuthApi.commercialPlacementR70(widget.placement,token:token);
      final creative=offer?['creative'];
      if(creative is Map&&(creative['image']!=null||creative['logo']!=null)){
        final bytes=await AuthApi.commercialMediaM27B(token,creative['image']!=null?'image':'logo');
        if(mounted&&visibleHost&&accessible&&!revoked)setState(()=>image=bytes);
      }
    }catch(_){if(mounted)setState((){revoked=true;offer=null;image=null;});}
  }
  Future<void> _openCta(String field) async {
    if(!accessible||!visibleHost||revoked||offer==null)return;
    try{final data=await AuthApi.commercialPlacementR70(widget.placement,token:offer!['token'].toString(),action:'cta',field:field);
      final uri=Uri.tryParse('${data['url']??''}');
      if(mounted&&visibleHost&&accessible&&!revoked&&uri!=null&&uri.scheme=='https'&&uri.host.isNotEmpty)await launchUrl(uri,mode:LaunchMode.externalApplication);
    }catch(_){/* no unverified destination */}
  }
  Future<void> _play() async {
    if(!accessible||!visibleHost||revoked||videoLoading||!nativeVideo||offer==null)return;
    setState(()=>videoLoading=true);
    try{final bytes=await AuthApi.commercialMediaM27B(offer!['token'].toString(),'video');if(mounted&&visibleHost&&accessible&&!revoked)await _video.invokeMethod<void>('play',bytes);}
    catch(_){/* no automatic retry or external media */}finally{if(mounted)setState(()=>videoLoading=false);}
  }
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,rev,child){
    final item=offer;
    if(!accessible||revoked||ModalRoute.isCurrentOf(context)==false)return const SizedBox.shrink();
    if(item==null)return const SizedBox.shrink();
    if(item['kind']=='internal_plus') {
      return Card(key:_cardKey,child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Campus Walk Plus · Internal promotion',style:Theme.of(context).textTheme.labelSmall),
      const SizedBox(height:6),Text('${item['title']}',style:Theme.of(context).textTheme.titleMedium),Text('${item['copy']}'),
      if(item['benefits'] is List)for(final benefit in item['benefits'] as List)Text('• $benefit'),
      TextButton(onPressed:() async {if(!accessible || !visibleHost || revoked)return;try{await AuthApi.commercialPlacementR70(widget.placement,token:item['token'].toString(),action:'internal_click');}catch(_){return;}if(mounted&&context.mounted&&visibleHost&&accessible)Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const Subscription055iScreen()));},child:const Text('Explore Campus Walk Plus')),
    ])));
    }
    final creative=item['creative'];
    return Card(key:_cardKey,child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Sponsored · ${item['advertiser']??'Reviewed advertiser'}',style:Theme.of(context).textTheme.labelSmall),const SizedBox(height:6),Text('${item['title']}',style:Theme.of(context).textTheme.titleLarge),
      ExpansionTile(tilePadding:EdgeInsets.zero,title:const Text('View sponsor details'),onExpansionChanged:(open){expanded=open;if(open) {
        _interact();
      } else {
        _stopVideo();
      }},children:[
        if((item['copy']??'').toString().isNotEmpty)Align(alignment:Alignment.centerLeft,child:Text('${item['copy']}')),
        if(creative is Map)for(final field in ['cta_url','website','whatsapp'])if((creative[field]??'').toString().isNotEmpty)TextButton(onPressed:()=>_openCta(field),child:Text(field=='cta_url'?'${creative['cta_label']??'Visit advertiser'}':field=='website'?'Website':'WhatsApp')),
        if(image!=null)ClipRRect(borderRadius:BorderRadius.circular(16),child:ConstrainedBox(constraints:const BoxConstraints(maxHeight:420),child:Center(child:Image.memory(image!,width:double.infinity,fit:BoxFit.contain,cacheWidth:800,errorBuilder:(_,_,_)=>const SizedBox.shrink())))),
        if(creative is Map&&creative['video']!=null&&nativeVideo)TextButton(onPressed:videoLoading?null:_play,child:const Text('Open video controls')),
      ])])));
  });
}


class VoluntaryListingsM27B extends StatefulWidget {
  const VoluntaryListingsM27B({super.key,required this.placement});
  final String placement;
  @override State<VoluntaryListingsM27B> createState()=>_VoluntaryListingsM27BState();
}
class _VoluntaryListingsM27BState extends State<VoluntaryListingsM27B>{
  final epoch=AuthApi.sessionGeneration;
  final authority=AuthApi.remoteAccessFingerprint;
  List<Map<String,dynamic>> items=[];
  bool get available=>epoch==AuthApi.sessionGeneration&&authority==AuthApi.remoteAccessFingerprint&&AuthApi.onlineSessionVerified&&AuthApi.canOpenCwic('connect/');
  @override void initState(){super.initState();_load();}
  Future<void> _load()async{if(!available)return;try{final r=await AuthApi.commercialPlacementR70(widget.placement,action:'browse');if(mounted&&available&&r['listings'] is List)setState(()=>items=(r['listings'] as List).whereType<Map>().map((e)=>Map<String,dynamic>.from(e)).toList());}catch(_){}}
  @override Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,rev,child){if(!available||items.isEmpty)return const SizedBox.shrink();return Column(children:[for(final item in items) Card(child:ListTile(title:Text('${item['title']}'),subtitle:Text('Commercial listing · ${item['advertiser']}\n${item['copy']??''}')))]);});
}
