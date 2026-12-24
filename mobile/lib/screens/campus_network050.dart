import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../services/policy_refresh_m09.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/campus_section_list056.dart';
import '../widgets/campus_feedback056.dart';
import '../widgets/campus_empty_state.dart';
import 'circle_focus054.dart';
import 'opportunity_detail_r86.dart';
import 'network_search055n.dart';
import 'connect_import055.dart';
import 'online_feature056.dart';
import 'career_promo_m24.dart';
import 'academic_membership056y.dart';
import 'class_group_r182.dart';
import '../widgets/campus_route056y.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../services/auth_api.dart';
import '../services/lesson_notes_storage.dart';

/// Top-level campus destinations; feature actions stay within their own screens.
enum CampusModule055nf {
  connect('Campus Connect', 'Academic notices and updates', 'connect/', Icons.campaign_outlined),
  circles('Study Circles', 'Study and learn together', 'circles/', Icons.groups_outlined),
  opportunities('Campus Opportunities', 'Scholarships and grants', 'opportunities/', Icons.school_outlined),
  worklife('WorkLife Tools', 'Free online student tools', 'worklife/', Icons.build_outlined);

  const CampusModule055nf(this.title, this.subtitle, this.path, this.icon);
  final String title, subtitle, path;
  final IconData icon;
  bool get isFree => this == connect || this == circles || this == worklife;
  String get accessLabel => switch (this) {
    CampusModule055nf.connect || CampusModule055nf.worklife => 'Free',
    CampusModule055nf.circles => 'Free · session limits apply',
    CampusModule055nf.opportunities => 'Paid or complimentary',
  };
}

class CampusEcosystemCards extends StatelessWidget {
  const CampusEcosystemCards({super.key, this.freeOnly = false, this.onOpen});
  final bool freeOnly;
  final Future<void> Function(Widget)? onOpen;
  Future<void> open(BuildContext context, Widget screen) async {
    if (onOpen != null) {
      await onOpen!(screen);
    } else {
      await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return LayoutBuilder(builder: (context, constraints) {
      final columns = constraints.maxWidth < 300 ? 1 : 2;
      const gap = 10.0;
      final width = (constraints.maxWidth - gap * (columns - 1)) / columns;
      return Wrap(spacing: gap, runSpacing: gap, children: [
        for (final module in CampusModule055nf.values)
          if (freeOnly ? module.isFree : (module == CampusModule055nf.connect || module == CampusModule055nf.circles))
            SizedBox(width: width, child: Card(
              margin: EdgeInsets.zero,
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                key: ValueKey('campus-module-${module.name}'),
                onTap: () => open(context, CampusModuleScreen(module: module)),
                child: Padding(padding: const EdgeInsets.all(14), child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(padding: const EdgeInsets.all(9), decoration: BoxDecoration(
                      color: theme.colorScheme.primaryContainer, borderRadius: BorderRadius.circular(12)),
                      child: Icon(module.icon, color: theme.colorScheme.onPrimaryContainer)),
                    const SizedBox(height: 10),
                    Text(module.title, style: theme.textTheme.titleMedium),
                    const SizedBox(height: 4),
                    Text(module.subtitle, style: theme.textTheme.bodySmall),
                    const SizedBox(height: 8),
                    Text(module.accessLabel, style: theme.textTheme.labelSmall?.copyWith(color: theme.colorScheme.primary)),
                  ],
                )),
              ),
            )),
      ]);
    });
  }
}

class CampusNetworkScreen extends StatelessWidget {
  const CampusNetworkScreen({super.key, this.freeOnly = false});
  final bool freeOnly;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Campus ecosystem')),
    body: !AuthApi.onlineSessionVerified ? const Center(child: Text('Verify online access to Campus Walk.')) : ListView(
      padding: const EdgeInsets.all(16), children: [
const StudyHeroM08(title:'Find your campus community',subtitle:'Explore authorized campus services and study connections.',icon:Icons.groups_outlined,eyebrow:'CAMPUS COMMUNITY'),const SizedBox(height:12),
        CampusEcosystemCards(freeOnly: freeOnly),
        const SizedBox(height: 12),

      ],
    ),
  );
}

/// Dedicated module entry point. The shared feed retains the established API,
/// account checks, and write actions; it is not a second authorization service.
class CampusModuleScreen extends StatelessWidget {
  const CampusModuleScreen({super.key, required this.module});
  final CampusModule055nf module;
  @override Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(module.title)),
    body: OnlineFeature056(
      allowed: () => AuthApi.canOpenCwic(module.path),
      lockedMessage: module == CampusModule055nf.opportunities
        ? 'Campus Opportunities requires a paid subscription or active complimentary pass. Trials are not eligible.'
        : module == CampusModule055nf.circles ? 'Study Circles use the current server-configured session allowance. Academic Premium or trial access removes the limit.'
        : 'This feature is currently unavailable for your account.',
      promotion: module == CampusModule055nf.opportunities ? (_) => const CareerPromoM24(opportunities:true) : null,
      builder: (_) => CampusFeedScreen(path: module.path, title: module.title, embedded: true),
    ),
  );
}

class CampusFeedScreen extends StatefulWidget {
  const CampusFeedScreen({super.key, required this.path, required this.title, this.embedded = false, this.active = true});
  final bool embedded;
  final bool active;
  final String path;
  final String title;
  @override State<CampusFeedScreen> createState() => _CampusFeedScreenState();
}
class _CampusFeedScreenState extends State<CampusFeedScreen> {
  List<Map<String,dynamic>> rows = [];
  Object? cursor;
  String notice = '';
  String? error;
  List<Map<String,dynamic>> grants=[];
  Map<String,dynamic>? sessionQuota;
  bool legacyGrant=false;
  bool canEditObjectives=false;
  bool busy = false;
  bool academicReviewRequired = false;
  bool sending = false;
  String loadedFilter = '';
  String opportunityQuery = '';
  String opportunityCategory = '';
  final opportunitySearch = TextEditingController();
  PolicyRefreshM09? _policyRefresh;
  @override void didUpdateWidget(covariant CampusFeedScreen oldWidget) { super.didUpdateWidget(oldWidget); if(widget.active&&!oldWidget.active) WidgetsBinding.instance.addPostFrameCallback((_) {if(mounted&&widget.active) _policyRefresh?.refreshOnReveal();}); }
  @override void dispose() { _policyRefresh?.dispose(); opportunitySearch.dispose(); super.dispose(); }
  CampusModule055nf? get rootModule {
    for (final module in CampusModule055nf.values) {
      if (module.path == widget.path) return module;
    }
    return null;
  }
  Iterable<Map<String, dynamic>> get visibleRows {
    final query = loadedFilter.trim().toLowerCase();
    if (query.isEmpty) return rows;
    return rows.where((r) => ['title', 'name', 'body', 'category', 'funding_status'].any((key) => (r[key] ?? '').toString().toLowerCase().contains(query)));
  }
  final String accountId = AuthApi.account?['id']?.toString() ?? '';
  final _generation = AuthApi.sessionGeneration;
  bool get accountMatches => _generation == AuthApi.sessionGeneration && accountId.isNotEmpty && AuthApi.account?['id']?.toString() == accountId;
  bool get sameAccount => accountMatches && AuthApi.canOpenCwic(widget.path);
  @override void initState() { super.initState();
    if(AuthApi.onlineSessionVerified){
      _policyRefresh=PolicyRefreshM09(visible:()=>mounted&&widget.active&&ModalRoute.of(context)?.isCurrent==true,
        reload:()async{if(busy||sending)return false;await AuthApi.loadMe();if(!mounted||!sameAccount)return false;await load();return mounted&&sameAccount&&error==null;},
        invalidate:(){if(mounted)setState(()=>rows=[]);},
        onVerified:(){if(mounted)setState((){});});
      _policyRefresh!.start();
    }else{load();}
  }
  Future<void> load({bool more = false}) async {
    if (busy || !accountMatches || (more && cursor == null)) return;
    final previousCursor = cursor;
    setState(() {busy=true; error=null; academicReviewRequired=false; if (!more) { rows=[]; cursor=null; if(widget.path.endsWith('/sessions/'))sessionQuota=null; }});
    try {
      await AuthApi.ensureOnline();
      if (!mounted || !sameAccount) return;
      if (widget.path=='circles/' && !more) {
        final membership=await AuthApi.cwic('connect/membership/');
        if(!mounted||!sameAccount)return;
        if(membership['status']!='verified') {
          setState(() { academicReviewRequired=true; error=membership['status']=='pending'?'Your academic membership is awaiting owner verification.':'Request academic membership verification to access this feature.'; });
          return;
        }
      }
      if (widget.path=='connect/'&&!more) {
        final available=await AuthApi.cwic('connect/grants/');
        if(!mounted||!sameAccount)return;
        final raw=available['results'];
        setState((){grants=raw is List?raw.whereType<Map>().where((r)=>r['permissions'] is List&&(r['permissions'] as List).contains('announcements')).map((r)=>Map<String,dynamic>.from(r)).toList():[];legacyGrant=available['legacy_class_grant']==true;});
      }
      final params = <String,String>{};
      if(widget.path=='opportunities/') {
        if(opportunityQuery.isNotEmpty)params['q']=opportunityQuery;
        if(opportunityCategory.isNotEmpty)params['category']=opportunityCategory;
      }
      if(more && previousCursor!=null)params['cursor']=previousCursor.toString();
      final separator = widget.path.contains('?') ? '&' : '?';
      final data = await AuthApi.cwic(widget.path + (params.isEmpty?'':separator+Uri(queryParameters:params).query));
      if (!mounted || !sameAccount) return;
      final list = data['results'];
      if (list is! List) throw Exception('Invalid feed');
      final next = list.whereType<Map>().map((r)=>Map<String,dynamic>.from(r)).toList();
      setState(() {rows=[...rows,...next];cursor=more && data['next_cursor']==previousCursor ? null : data['next_cursor'];notice=(data['notice']??'').toString();canEditObjectives=data['can_edit']==true;if(widget.path.endsWith('/sessions/')){final q=data['session_quota'];sessionQuota=q is Map?Map<String,dynamic>.from(q):null;}});
    } catch (exception) { if (mounted && accountMatches) setState(() {if (!more) {rows=[];cursor=null;grants=[];legacyGrant=false;} error=AuthApi.verificationMessage(exception);}); }
    finally { if (mounted && accountMatches) setState(()=>busy=false); }
  }
  Future<void> send(String path, Map<String,dynamic> data) async {
    if (!sameAccount || busy || sending) return;
    sending=true;
    try { await AuthApi.cwic(path,method:'POST',data:data); if (!mounted || !sameAccount) return; if(path=='policies/')await AuthApi.loadMe();if(mounted&&sameAccount)await load(); }
    catch (exception) { if (mounted && accountMatches) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(AuthApi.verificationMessage(exception)))); }
    finally {sending=false;}
  }
  Future<void> openLink(String raw,{int? opportunityId}) async {
    final url=Uri.tryParse(raw);
    if (url==null || url.scheme!='https' || url.host.isEmpty || url.userInfo.isNotEmpty || (widget.path.startsWith('worklife/') && (url.host!='worklife-tools.online' || url.hasPort))) return;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Open external website?"), SizedBox.shrink()]),content:Text('Verify the original source. You are leaving Campus Walk for ${url.host}.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]));
    if (ok==true && mounted && sameAccount) { try { await AuthApi.loadMe(); if(!mounted||!sameAccount)return; if(widget.path.startsWith('opportunities/')){if(opportunityId==null)return;final fresh=await AuthApi.cwic('opportunities/$opportunityId/detail/');if(!mounted||!sameAccount||fresh['source_url']!=raw)return;} await launchUrl(url,mode:LaunchMode.externalApplication); } catch (_) { if(mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Unable to open link'))); } }
  }
  Future<T?> retainedDialog<T>(WidgetBuilder builder) async {
    return retainedCampusDialog<T>(context:context,builder:builder);
  }
  Future<void> compose() async {
    final c=TextEditingController(); final b=TextEditingController(); bool cross=false,private=false;
    int? grant = grants.isNotEmpty ? (grants.first['id'] as int?) : null;
    try {
      final result=await retainedDialog<Map<String,dynamic>>((ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:Text(widget.path=='connect/'?'Publish within authorized scope':widget.path=='circles/'?'Create a study circle':'Post discussion'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[if (!widget.path.endsWith('/posts/')) TextField(controller:c,maxLength:widget.path=='circles/'?120:160,decoration:const InputDecoration(labelText:'Title')),if(widget.path!='circles/')TextField(controller:b,maxLength:widget.path=='connect/'?4000:2000,maxLines:4,decoration:const InputDecoration(labelText:'Content')),if(widget.path=='connect/'&&grants.isNotEmpty) DropdownButton<int>(value:grant,items:[for(final g in grants)DropdownMenuItem<int>(value:g['id'] as int,child:Text('${g['kind']} ${g['faculty']??''} ${g['level']??''} (#${g['id']})'))],onChanged:(v)=>update(()=>grant=v)),if(widget.path=='circles/')SwitchListTile(value:cross,onChanged:(v)=>update(()=>cross=v),title:const Text('Cross-university')),if(widget.path=='circles/')SwitchListTile(value:private,onChanged:(v)=>update(()=>private=v),title:const Text('Invitation only'))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,<String,dynamic>{if(!widget.path.endsWith('/posts/'))'title':c.text.trim(),if(widget.path!='circles/')'body':b.text.trim(),if(widget.path=='connect/'&&grant!=null)'grant_id':grant,if(widget.path=='circles/')'cross_university':cross,if(widget.path=='circles/')'private':private}),child:const Text('Submit'))])));
      if (result!=null && mounted && sameAccount) await send(widget.path,result);
    } finally {c.dispose();b.dispose();}
  }
  Future<String?> askText(String title,String hint,{int max=400}) async {
    final controller=TextEditingController();
    try{return await retainedDialog<String>((ctx)=>AlertDialog(title:Text(title),content:TextField(controller:controller,maxLength:max,decoration:InputDecoration(labelText:hint)),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,controller.text.trim()),child:const Text('Continue'))]));}finally{controller.dispose();}
  }
  Future<void> report(String path) async {
    final reason=await askText('Report content','Reason');if(reason!=null&&reason.isNotEmpty&&mounted)await send(path,{'reason':reason});
  }
  Future<void> contextualTools() async {
    final context=await askText('Find a student tool','Tool or category (e.g. PDF, image, calculator)',max:80);
    if(context==null||!mounted||!sameAccount||context.trim().length<2)return;
    await Navigator.of(this.context).push(MaterialPageRoute<void>(builder:(_)=>CampusFeedScreen(path:'worklife/context/?context=${Uri.encodeQueryComponent(context.trim())}',title:'Recommended tools')));
  }
  Future<void> claimRepresentative() async {
    final token=await askText('Representative invitation','Invitation code',max:43);
    if(token!=null&&mounted&&sameAccount)await send('connect/claim-invitation/',{'token':token});
  }
  Future<void> requestMentorship() async {
    final id=await askText('Request mentorship','Account identifier of a circle member',max:36);
    if(id==null||!mounted||!sameAccount)return;
    final objective=await askText('Learning objective','What would you like help with?',max:160);
    if(objective!=null&&mounted&&sameAccount)await send(widget.path,{'action':'request','account_id':id,'objective':objective});
  }
  Future<void> joinInvite() async {
    final token=await askText('Join private circle','Invitation token',max:43);if(token!=null&&mounted)await send('circles/join-invite/',{'token':token});
  }
  Future<void> invite(int id) async {
    final target=await askText('Invite a student','Student account identifier',max:36);
    if(target==null||!mounted||!sameAccount)return;
    try{
      final result=await AuthApi.cwic('circles/$id/invite/',method:'POST',data:{'account_id':target});
      if(!mounted||!sameAccount)return;
      await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Single-use invitation"), SizedBox.shrink()]),content:SelectableText('Share privately with the invited student. Expires in 72 hours.\n${result['invite_token']}'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));
    }catch(_){if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Invitation denied or unavailable.')));}
  }
  Future<void> changeApplication(int id) async {
    final status=await showDialog<String>(context:context,builder:(ctx)=>SimpleDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Application status"), SizedBox.shrink()]),children:[for(final s in ['saved','preparing','applied','accepted','rejected','withdrawn'])SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,s),child:Text(s))]));
    if(status!=null&&mounted)await send('opportunities/applications/',{'id':id,'status':status});
  }
  Future<void> scheduleSession() async {
    final title=await askText('Schedule session','Session title',max:120);if(title==null||title.isEmpty||!mounted)return;
    final now=DateTime.now();final day=await showDatePicker(context:context,initialDate:now,firstDate:now,lastDate:now.add(const Duration(days:29)));if(day==null||!mounted)return;
    final time=await showTimePicker(context:context,initialTime:TimeOfDay.now());if(time==null||!mounted)return;
    final minutes=await askText('Session duration','Minutes (5–180)',max:3);if(minutes==null||!mounted)return;
    final n=int.tryParse(minutes);final start=DateTime(day.year,day.month,day.day,time.hour,time.minute);
    if(n==null||n<5||n>180||!start.isAfter(DateTime.now())){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Choose a future start and valid duration.')));return;}
    await send(widget.path,{'title':title,'starts_at':start.toUtc().toIso8601String(),'minutes':n});
  }
  Future<void> addObjective() async {
    final title=await askText('Revision objective','Objective',max:160);
    if(title!=null&&title.isNotEmpty&&mounted) await send(widget.path,{'title':title});
  }
  Future<void> acceptPeerMaterial(int id) async {
    if(!sameAccount||busy||sending||AuthApi.protectedStudyBlocked||!AuthApi.remoteFeatureEnabled('smart_notes'))return;
    final path='${widget.path}$id/material-preview/';
    bool current()=>mounted&&sameAccount&&AuthApi.onlineSessionVerified&&!AuthApi.protectedStudyBlocked&&AuthApi.remoteFeatureEnabled('smart_notes');
    try{
      await AuthApi.ensureOnline();if(!current())return;
      final reviewed=await AuthApi.cwic(path);
      if(!current()||reviewed['requires_student_confirmation']!=true||reviewed['verified_academic_evidence']!=false||reviewed['text'] is! String||reviewed['revision'] is! String||reviewed['post_id']!=id)return;
      if(!mounted||!current())return;final accepted=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Review peer study material'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('Unverified peer text. Check accuracy and permission to use it. Accepting creates an independent private note; it does not share your records or verify learning.'),const SizedBox(height:8),SelectableText(reviewed['text'] as String)])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Accept as private note'))]));
      if(accepted!=true||!current())return;
      await AuthApi.requireProtectedStudyAccess();
      final fresh=await AuthApi.cwic(path);
      if(!current()||fresh['revision']!=reviewed['revision']||fresh['text']!=reviewed['text']||fresh['post_id']!=id||fresh['circle_id']!=reviewed['circle_id'])throw StateError('Shared material changed.');
      await LessonNotesStorage.save(id:'circle_material_${fresh['circle_id']}_$id',title:'Study circle material #$id',text:'Unverified peer material — review independently.\n\n${fresh['text']}',createOnly:true,beforeWrite:(){if(!current())throw StateError('Access changed.');});
      if(mounted&&current())ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Accepted into your private Smart Notes.')));
    }catch(_){if(mounted&&current())ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Material not accepted. It may already exist, have changed, or access is unavailable.')));}
  }
  Future<void> previewNotice(int id) async {
    try {
      final data=await AuthApi.cwic('connect/$id/import-preview/');
      if(!mounted||!sameAccount)return;
      await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>ConnectImport055(noticeId:id,preview:data,account:accountId)));
    } catch (_) {
      if(mounted&&sameAccount) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Academic import preview requires active premium access and an authorized announcement.')));
    }
  }
  Future<void> showMatch(int id) async {
    try {
      final result=await AuthApi.cwic('opportunities/$id/match/');
      if(!mounted||!sameAccount)return;
      final reasons=result['reasons'];
      final text=[if(reasons is List)...reasons.map((e)=>e.toString()),if(result['minimum_cgpa']!=null)'Published CGPA threshold: ${result['minimum_cgpa']} / ${result['cgpa_scale']}',if(result['evidence_excerpt']!=null)result['evidence_excerpt'].toString(),'Check the official source. This is not a guarantee of eligibility.'].join('\n\n');
      await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Academic eligibility review"), SizedBox.shrink()]),content:SingleChildScrollView(child:Text(text)),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));
    }catch(_){if(mounted&&sameAccount)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Eligibility review unavailable.')));}
  }
  Widget featureHeader(CampusModule055nf module) {
    return CampusFeatureBanner056(icon: module.icon, title: module.subtitle,
      description: switch (module) {
        CampusModule055nf.connect => 'See notices for your verified academic audience. Review any academic import before saving it.',
        CampusModule055nf.circles => 'Find compatible circles. Open a circle for its discussion, focus sessions, revision objectives and mentorship.',
        CampusModule055nf.opportunities => 'Discover verified opportunities, review eligibility and track your applications. Always check the official source.',
        CampusModule055nf.worklife => 'Find relevant free utilities. Tools open in your external browser.',
      }, details: [Text(module.accessLabel)]);
  }
  void openOpportunitySection(String path, String title) {
    if (!sameAccount || !AuthApi.canOpenCwic(path)) return;
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => CampusFeedScreen(path: path, title: title)));
  }
  @override Widget build(BuildContext context) {
    final root=widget.path.split('/').first;
    if(const {'connect','circles','opportunities','worklife'}.contains(root) && widget.path!='connect/membership/')return RemoteFeatureGateR36(feature:root,builder:_buildContent);
    return _buildContent(context);
  }
  Widget _buildContent(BuildContext context) {
    if(!sameAccount)return Scaffold(appBar:widget.embedded?null:AppBar(title:Text(widget.title)),body:Center(child:Column(mainAxisSize:MainAxisSize.min,children:[const Text('Verify authorized access to this feature.'),if(accountMatches)TextButton(onPressed:busy?null:()=>load(),child:const Text('Retry verification'))])));
    if (academicReviewRequired) {
      return Scaffold(appBar:widget.embedded?null:AppBar(title:Text(widget.title)),body:Center(child:Padding(padding:const EdgeInsets.all(24),child:Column(mainAxisSize:MainAxisSize.min,children:[
      const Icon(Icons.school_outlined,size:48),const SizedBox(height:12),Text(error??'Academic membership required',textAlign:TextAlign.center),const SizedBox(height:16),
      FilledButton(onPressed:() async { await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const AcademicMembership056Y())); if(mounted&&sameAccount) await load(); },child:const Text('Academic membership')),
      TextButton(onPressed:busy?null:()=>load(),child:const Text('Refresh verification')),
    ]))));
    }
    final module = rootModule;
    final visible = _policyRefresh != null && !_policyRefresh!.isVerified ? <Map<String,dynamic>>[] : visibleRows.toList(growable: false);
    return Scaffold(appBar:widget.embedded?null:AppBar(title:Text(widget.title),actions:[IconButton(onPressed:busy?null:()=>load(),icon:const Icon(Icons.refresh))]),floatingActionButton:widget.path.endsWith('/posts/')?FloatingActionButton(onPressed:busy?null:compose,child:const Icon(Icons.add)):null,body:RefreshIndicator(onRefresh:()=>load(),child:CampusSectionList056(key:PageStorageKey(widget.path),padding:const EdgeInsets.all(16),header:[
      if (widget.path != 'policies/' && widget.path != 'notices/') FeatureHelpM01(feature: widget.title, steps: widget.path=='opportunities/applications/' ? const ['Review your saved opportunities and application history.', 'Open the official source to apply.', 'Update the recorded status when it changes.'] : widget.path=='opportunities/recommendations/' ? const ['Review the suggested matches and their reasons.', 'Confirm eligibility and deadlines on the official source.', 'Save suitable opportunities for follow-up.'] : widget.path.startsWith('opportunities/') ? const ['Browse available verified opportunities.', 'Review eligibility and deadlines before opening the source.', 'Save or track an application where available.'] : widget.path.startsWith('circles/') ? const ['Browse available study circles.', 'Join an eligible circle or use a private invitation.', 'Participate in the authorized study activities.'] : widget.path.startsWith('connect/') ? const ['Browse notices for your academic scope.', 'Search or open an entry to view details.', 'Publish only if you have an authorized representative grant.'] : const ['Browse the available entries.', 'Open an entry to review its details.', 'Use the actions displayed for your account.']),
      if(widget.embedded) Align(alignment:Alignment.centerRight,child:TextButton.icon(onPressed:busy?null:()=>load(),icon:const Icon(Icons.refresh),label:const Text('Refresh'))),
      if (module != null) ...[
        featureHeader(module),
        const SizedBox(height: 12),
        if (module == CampusModule055nf.connect) ListTile(leading:const Icon(Icons.group_add_outlined),title:const Text('Join or manage class group'),onTap:()async{await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const ClassGroupR182()));if(mounted&&sameAccount)await load();}),
        if (module == CampusModule055nf.connect) ListTile(leading:const Icon(Icons.search),title:const Text('Search campus notices'),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const NetworkSearch055n(kind: 'notice')))),
        if (module == CampusModule055nf.connect) ListTile(leading:const Icon(Icons.school_outlined),title:const Text('My academic registry'),subtitle:const Text('Reviewed departmental courses and enrollments'),onTap:()=>openOpportunitySection('connect/registry/','Academic registry')),
        if (module == CampusModule055nf.circles) ListTile(leading:const Icon(Icons.auto_awesome_outlined),title:const Text('Recommended study circles'),subtitle:const Text('Based on your verified academic scope'),onTap:()=>openOpportunitySection('circles/recommendations/','Recommended study circles')),
        if (module == CampusModule055nf.opportunities) const SizedBox.shrink(),
      if (module == CampusModule055nf.opportunities && !widget.embedded) Card(child: Column(children: [
          ListTile(leading: const Icon(Icons.auto_awesome_outlined), title: const Text('Recommended for me'), subtitle: const Text('Advisory academic matches'), trailing: const Icon(Icons.chevron_right), onTap: () => openOpportunitySection('opportunities/recommendations/', 'Recommended opportunities')),
          ListTile(leading: const Icon(Icons.assignment_outlined), title: const Text('My opportunity applications'), trailing: const Icon(Icons.chevron_right), onTap: () => openOpportunitySection('opportunities/applications/', 'My opportunity applications')),
        ])),
        if (module == CampusModule055nf.connect) const SizedBox.shrink(),
      if (module == CampusModule055nf.connect) Card(child: Column(children: [
          ListTile(leading: const Icon(Icons.badge_outlined), title: const Text('Representative Centre'), subtitle: Text((legacyGrant || grants.isNotEmpty) ? 'Publish only within your authorized scope' : 'Claim an authorized publishing invitation')),
          if (legacyGrant || grants.isNotEmpty) ListTile(leading: const Icon(Icons.edit_note), title: const Text('Publish a notice'), onTap: busy ? null : compose),
          ListTile(leading: const Icon(Icons.vpn_key_outlined), title: const Text('Claim representative invitation'), onTap: busy ? null : claimRepresentative),
        ])),
        if (module == CampusModule055nf.circles) const SizedBox.shrink(),
      if (module == CampusModule055nf.circles) Card(child: Column(children: [
          ListTile(leading: const Icon(Icons.group_add_outlined), title: const Text('Create a study circle'), onTap: busy ? null : compose),
          ListTile(leading: const Icon(Icons.key_outlined), title: const Text('Join with private invitation'), onTap: busy ? null : joinInvite),
        ])),
        if (module == CampusModule055nf.worklife) FilledButton.tonalIcon(onPressed: busy ? null : contextualTools, icon: const Icon(Icons.auto_awesome_outlined), label: const Text('Recommend a tool')),
        const SizedBox(height: 12),
        if(module == CampusModule055nf.opportunities) ...[
          const SizedBox.shrink(),
          TextField(controller:opportunitySearch,enabled:!busy,maxLength:100,decoration:const InputDecoration(prefixIcon:Icon(Icons.search),labelText:'Search all verified opportunities')),
          DropdownButtonFormField<String>(initialValue:opportunityCategory,isExpanded:true,decoration:const InputDecoration(labelText:'Category'),items:[for(final c in const {'':'All categories','scholarship':'Scholarships','fellowship':'Fellowships','grant':'Grants','research':'Research','exchange':'Exchange','competition':'Competitions','hackathon':'Hackathons','certification':'Certification','conference':'Conferences','entrepreneurship':'Entrepreneurship','innovation':'Innovation','academic_development':'Academic development'}.entries) DropdownMenuItem(value:c.key,child:Text(c.value))],onChanged:busy?null:(v){setState(()=>opportunityCategory=v??'');load();}),
          FilledButton.tonalIcon(onPressed:busy?null:(){setState(()=>opportunityQuery=opportunitySearch.text.trim());load();},icon:const Icon(Icons.search),label:const Text('Search')),
        ] else TextField(onChanged: (value) => setState(() => loadedFilter = value), decoration: const InputDecoration(prefixIcon: Icon(Icons.search), labelText: 'Filter loaded results', helperText: 'Load more to search additional results')),
        const SizedBox(height: 12),
      ],
      if(widget.path.endsWith('/mentorship/')) const SizedBox.shrink(),
      if(widget.path.endsWith('/mentorship/'))TextButton(onPressed:busy?null:requestMentorship,child:const Text('Request peer mentorship')),
      if(widget.path.endsWith('/milestones/')) const SizedBox.shrink(),
      if(widget.path.endsWith('/milestones/'))TextButton(onPressed:busy?null:() async { final title=await askText('Add milestone','Agreed learning objective',max:160); if(title!=null&&mounted&&sameAccount)await send(widget.path,{'title':title}); },child:const Text('Add learning milestone')),
      if(widget.path.endsWith('/objectives/')) const SizedBox.shrink(),
      if(widget.path.endsWith('/objectives/')&&canEditObjectives)TextButton(onPressed:busy?null:addObjective,child:const Text('Add revision objective')),
      if(widget.path.endsWith('/sessions/')) const SizedBox.shrink(),
      if(widget.path.endsWith('/sessions/'))TextButton(onPressed:busy?null:scheduleSession,child:const Text('Schedule a study session')),
      if(widget.path.endsWith('/sessions/') && sessionQuota != null) Card(child:Padding(padding:const EdgeInsets.all(12),child:Text(sessionQuota!['limited']==true ? 'Free access includes ${sessionQuota!['limit']} collaborative study sessions per ${sessionQuota!['window_days']} days. ${sessionQuota!['remaining']} remaining in this window.' : 'Your current access includes unlimited collaborative study sessions.'))),
      if(notice.isNotEmpty) Card(child:Padding(padding:const EdgeInsets.all(12),child:Text(notice))),
      if(error!=null) CampusEmptyState(icon: Icons.cloud_off_outlined, title: 'Unable to load results', message: error, action: busy ? null : () => load(more: rows.isNotEmpty && cursor != null), actionLabel: 'Retry'),
      if(busy && rows.isEmpty) const CampusLoading056(label: 'Loading results…') else if(busy) const LinearProgressIndicator(),
      if(!busy && error==null && visible.isEmpty) CampusEmptyState(icon: Icons.search_off_rounded, title: widget.path == 'opportunities/' && rows.isEmpty ? 'No verified opportunities yet' : 'No matching results', message: widget.path == 'opportunities/' && rows.isEmpty ? 'Only verified, eligible opportunities are shown. Refresh to check for newly published listings.' : 'Refresh or change the filter.', action: () => load(), actionLabel: 'Refresh'),
    ], itemCount: visible.length, itemBuilder: (context, index) {
      final r = visible[index];
      if((widget.path=='opportunities/'||widget.path=='opportunities/recommendations/')&&r['id'] is int){
        return OpportunityCardR86(row:r,onOpen:busy||!sameAccount?null:()async{
          if(!sameAccount)return;
          await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>OpportunityDetailR86(id:r['id'] as int)));
        });
      }
      return Card(child:ListTile(title:Text((r['title']??r['name']??'Discussion').toString(),style:Theme.of(context).textTheme.titleMedium),subtitle:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[if(widget.path=='policies/' && r['current_price_disclosure'] is Map)...[const Text('Current subscription pricing (new purchases)'),if((r['current_price_disclosure'] as Map)['paragraphs'] is List)Text(((r['current_price_disclosure'] as Map)['paragraphs'] as List).join('\n')),Text((r['current_price_disclosure'] as Map)['notice'].toString())],if(r['body']!=null)Text(r['body'].toString()),if(r['category']!=null)Text(r['category'].toString()),if(r['editorial_note'] is String)Text(r['editorial_note'] as String),if(r['source_attribution'] is String)Text(r['source_attribution'] as String),if(r['source'] is String)Text('Source: ${r['source']}'),if(r['last_verified']!=null)Text('Last verified: ${r['last_verified']}'),if(r['nigeria_eligibility_status'] is String)Text('Nigeria eligibility evidence: ${r['nigeria_eligibility_status']} — verify official criteria.'),if(r['published_deadline'] is String)Text('Provider deadline: ${r['published_deadline']}') else if(r['deadline_excerpt'] is String && (r['deadline_excerpt'] as String).isNotEmpty)Text('Official deadline wording: ${r['deadline_excerpt']}') else if(r['deadline']!=null)Text('Deadline: ${r['deadline']}'),if(r['funding_status']!=null)Text('Funding wording: ${r['funding_status']=='unknown'?'Not confirmed':r['funding_status'].toString().replaceAll('_',' ')}'),if(r['funding_excerpt'] is String && (r['funding_excerpt'] as String).isNotEmpty)Text('Official page wording: ${r['funding_excerpt']}'),if(widget.path=='opportunities/applications/' && r['published']==false)const Text('No longer in the current verified catalogue; your application history is preserved.'),if(widget.path=='opportunities/recommendations/' && r['reasons'] is List)Text((r['reasons'] as List).join(' · ')),if(r['url']!=null || r['source_url']!=null)TextButton(onPressed:()=>openLink((r['url']??r['source_url']).toString(),opportunityId:r['id'] is int?r['id'] as int:null),child:const Text('Open source')),if((widget.path=='circles/' || widget.path=='circles/recommendations/') && r['id'] is int)Wrap(children:[TextButton(onPressed:()=>send('circles/${r['id']}/membership/',{}),child:const Text('Join')),TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>CampusFeedScreen(path:'circles/${r['id']}/posts/',title:'Discussion'))),child:const Text('Discussion')),TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>CampusFeedScreen(path:'circles/${r['id']}/sessions/',title:'Study sessions'))),child:const Text('Sessions')),TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>CampusFeedScreen(path:'circles/${r['id']}/objectives/',title:'Revision objectives'))),child:const Text('Objectives')),TextButton(onPressed:()=>invite(r['id'] as int),child:const Text('Invite student')),TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>CampusFeedScreen(path:'circles/${r['id']}/mentorship/',title:'Peer mentorship'))),child:const Text('Mentorship'))]),if(widget.path.endsWith('/mentorship/'))Wrap(children:[Text('Status: ${r['status']}'),if(r['role']=='mentor'&&r['status']=='requested')...['accept','decline'].map((a)=>TextButton(onPressed:()=>send(widget.path,{'id':r['id'],'action':a}),child:Text(a))),if(r['status']=='accepted'&&r['id'] is int)TextButton(onPressed:()=>openOpportunitySection('${widget.path}${r['id']}/milestones/','Mentorship milestones'),child:const Text('Milestones')),if(r['status']=='requested'||r['status']=='accepted')TextButton(onPressed:()=>send(widget.path,{'id':r['id'],'action':'close'}),child:const Text('Close'))]),if(widget.path.endsWith('/milestones/'))CheckboxListTile(contentPadding:EdgeInsets.zero,title:const Text('Learner self-reported completion'),value:r['completed']==true,onChanged:r['can_complete']==true&&!busy?(v)=>send(widget.path,{'id':r['id'],'completed':v==true}):null),if(widget.path.endsWith('/objectives/'))CheckboxListTile(contentPadding:EdgeInsets.zero,title:const Text('My personal completion'),value:r['my_completed']==true,onChanged:busy?null:(v)=>send(widget.path.replaceFirst(RegExp(r'objectives/$'),'personal-progress/'),{'id':r['id'],'completed':v==true})),if(widget.path.endsWith('/objectives/'))CheckboxListTile(contentPadding:EdgeInsets.zero,title:const Text('Group completed'),value:r['completed']==true,onChanged:canEditObjectives&&!busy?(v)=>send(widget.path,{'id':r['id'],'completed':v==true}):null),if((widget.path=='opportunities/' || widget.path=='opportunities/recommendations/')&&r['id'] is int)TextButton(onPressed:()=>showMatch(r['id'] as int),child:const Text('Check my academic eligibility')),if((widget.path=='opportunities/' || widget.path=='opportunities/recommendations/')&&r['id'] is int)TextButton(onPressed:()=>send('opportunities/applications/',{'id':r['id'],'status':'saved'}),child:const Text('Save opportunity')),if(widget.path=='opportunities/applications/'&&r['id'] is int)Wrap(children:[Text('Status: ${r['status']}'),TextButton(onPressed:()=>changeApplication(r['id'] as int),child:const Text('Update status'))]),if(widget.path.endsWith('/sessions/'))Text('Starts: ${r['starts_at']} • Ends: ${r['ends_at']}'),if(widget.path.endsWith('/sessions/')&&r['id'] is int)TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>CircleFocus054(path:widget.path,sessionId:r['id'] as int))),child:const Text('Open synchronized focus timer')),if(widget.path=='connect/'&&r['id'] is int)TextButton(onPressed:()=>previewNotice(r['id'] as int),child:const Text('Preview academic import')),if(widget.path=='connect/'&&r['id'] is int)TextButton(onPressed:()=>report('connect/${r['id']}/report/'),child:const Text('Report announcement')),if(widget.path.endsWith('/posts/')&&r['id'] is int)Wrap(children:[TextButton(onPressed:()=>acceptPeerMaterial(r['id'] as int),child:const Text('Review as study material')),TextButton(onPressed:()=>report('${widget.path}${r['id']}/report/'),child:const Text('Report')),TextButton(onPressed:()=>send('${widget.path}${r['id']}/block/',{}),child:const Text('Block author'))]),if(widget.path=='policies/'&&r['accepted']!=true&&r['id'] is int)TextButton(onPressed:()=>send('policies/',{'id':r['id'],'document_sha256':r['document_sha256']}),child:const Text('Acknowledge policy'))])));
    }, footer: [
      if(cursor!=null) TextButton(onPressed:busy?null:()=>load(more:true),child:const Text('Load more')),
    ])));
  }
}
