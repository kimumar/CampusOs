import '../core/app_theme.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import 'campus_gigs_screen.dart';
import 'campus_network050.dart';
import 'online_feature056.dart';
import 'career_promo_m24.dart';
import 'gigs_tracker055l.dart';
import 'quick_cv034e.dart';

class CampusCareer056 extends StatefulWidget {
  const CampusCareer056({super.key,this.active=true});
  final bool active;
  @override State<CampusCareer056> createState() => _CampusCareer056State();
}
class _CampusCareer056State extends State<CampusCareer056> {
  int _selected = 0;
  final Set<int> _visited = {0};
  void _open(Widget screen) {
    if(!widget.active || !AuthApi.onlineSessionVerified || !(_selected==0 ? AuthApi.canOpenPaidOnline : AuthApi.canOpenCwic('opportunities/'))) return;
    Navigator.of(context).push<void>(MaterialPageRoute<void>(builder:(_)=>screen));
  }
  @override Widget build(BuildContext context) => ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_content(context));
  Widget _content(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Gigs')),
    body: SafeArea(child: Column(children: [
      Padding(padding: const EdgeInsets.fromLTRB(12, 4, 12, 8), child: DecoratedBox(
        decoration: BoxDecoration(color: Theme.of(context).colorScheme.surface,
          borderRadius: BorderRadius.circular(18), border: Border.all(color: Theme.of(context).dividerColor)),
        child: Padding(padding: const EdgeInsets.all(4), child: Row(children: [
          for (var i = 0; i < 2; i++) Expanded(child: Semantics(selected: _selected == i,
            button: true, child: AnimatedContainer(duration: CampusTheme.motion(context, CampusTheme.motionFast),
              decoration: BoxDecoration(borderRadius: BorderRadius.circular(14),
                color: _selected == i ? Theme.of(context).colorScheme.primary : Colors.transparent),
              child: TextButton(onPressed: () { if (_selected != i) setState(() { _selected = i; _visited.add(i); }); },
                style: TextButton.styleFrom(minimumSize: const Size(0, 52), padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 8),
                  foregroundColor: _selected == i ? Theme.of(context).colorScheme.onPrimary : Theme.of(context).colorScheme.onSurface),
                child: Text(i == 0 ? 'Campus Gigs' : 'Campus Opportunities', textAlign: TextAlign.center)),
            ))),
        ])))),
      if (AuthApi.onlineSessionVerified && (_selected==0 ? AuthApi.canOpenPaidOnline : AuthApi.canOpenCwic('opportunities/')))
        Padding(padding:const EdgeInsets.symmetric(horizontal:12),child:SingleChildScrollView(scrollDirection:Axis.horizontal,child:Row(children:[
          if(_selected==0) ...[
            TextButton.icon(icon:const Icon(Icons.bookmark_border),label:const Text('Saved jobs'),onPressed:()=>_open(const CampusGigsScreen(initialSection:5))),
            TextButton.icon(icon:const Icon(Icons.assignment_outlined),label:const Text('Applications'),onPressed:()=>_open(const GigsTracker055l())),
            TextButton.icon(icon:const Icon(Icons.description_outlined),label:const Text('Quick CV'),onPressed:()=>_open(const QuickCv034e())),
          ] else ...[
            TextButton.icon(icon:const Icon(Icons.auto_awesome_outlined),label:const Text('Recommended'),onPressed:()=>_open(const CampusFeedScreen(path:'opportunities/recommendations/',title:'Recommended opportunities'))),
            TextButton.icon(icon:const Icon(Icons.assignment_outlined),label:const Text('Applications'),onPressed:()=>_open(const CampusFeedScreen(path:'opportunities/applications/',title:'My opportunity applications'))),
          ],
        ]))),
      Expanded(child: IndexedStack(index: _selected, children: [
        TickerMode(enabled: _selected == 0, child: OnlineFeature056(allowed: () => AuthApi.canOpenPaidOnline,
          lockedMessage: 'Campus Gigs requires paid or active complimentary access. Free trials do not include jobs.',
          promotion: (_) => const CareerPromoM24(opportunities:false),
          builder: (_) => const CampusGigsScreen(embedded: true))),
        if (_visited.contains(1)) TickerMode(enabled: _selected == 1, child: OnlineFeature056(allowed: () => AuthApi.canOpenCwic('opportunities/'),
          lockedMessage: 'Campus Opportunities requires paid or active complimentary access and must be enabled for your account. Free trials are not eligible.',
          promotion: (_) => const CareerPromoM24(opportunities:true),
          builder: (_) => CampusFeedScreen(path: 'opportunities/', title: 'Campus Opportunities', embedded: true, active: widget.active && _selected==1)))
        else const SizedBox.shrink(),
      ])),
    ])),
  );
}
