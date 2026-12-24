import 'package:flutter/material.dart';
import '../widgets/feature_help_m01.dart';
import '../services/auth_api.dart';
import '../widgets/sponsor_placement_r70.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import 'worklife_tools_screen056.dart';
import 'shared_materials034e.dart';
import 'quick_cv034e.dart';
import 'campus_career056.dart';
import 'academic_coach_m02.dart';
import 'support_chat_r182.dart';
import 'subscription055i_screen.dart';
import 'local_search055n.dart';

/// Stable navigation identifiers only. Existing destination widgets own data,
/// authorization and mutations; this directory is not an intelligence engine.
enum StudentHubRouteR249 {
  worklife('WorkLife Tools','Free everyday utilities',Icons.build_outlined,''),
  finance('Student Finance','Budgeting utilities and account guidance',Icons.account_balance_wallet_outlined,'student_finance_overview'),
  career('Career Tools','CV and career opportunities',Icons.work_outline,'career_tools_overview'),
  documents('My Documents','Private local academic materials',Icons.folder_open_outlined,'documents_overview'),
  planner('Personal Planner','Personal organization and study commitments',Icons.event_note_outlined,'personal_planner_overview'),
  support('Student Support','Guidance and private human assistance',Icons.support_agent,'student_support_overview');
  const StudentHubRouteR249(this.title,this.description,this.icon,this.placement);
  final String title,description,placement;
  final IconData icon;
}

class ServiceGridR249 extends StatelessWidget {
  const ServiceGridR249({super.key,required this.items,required this.open});
  final List<({String id,String title,String detail,IconData icon})> items;
  final void Function(String) open;
  @override Widget build(BuildContext context)=>LayoutBuilder(builder:(context,c){
    final columns=c.maxWidth<300||MediaQuery.textScalerOf(context).scale(16)>20?1:2;
    const gap=12.0;
    final width=(c.maxWidth-gap*(columns-1))/columns;
    return Wrap(spacing:gap,runSpacing:gap,children:[for(final item in items)
      SizedBox(width:width,child:Card(margin:EdgeInsets.zero,clipBehavior:Clip.antiAlias,
        child:InkWell(key:ValueKey(item.id),onTap:()=>open(item.id),child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Icon(item.icon,color:Theme.of(context).colorScheme.primary,size:30),const SizedBox(height:12),Text(item.title,style:Theme.of(context).textTheme.titleMedium),const SizedBox(height:5),Text(item.detail,style:Theme.of(context).textTheme.bodySmall),const SizedBox(height:8),const Icon(Icons.chevron_right,size:20),
        ]))))),]);
  });
}

class StudentHubR249 extends StatelessWidget {
  const StudentHubR249({super.key,this.active=true});
  final bool active;
  @override Widget build(BuildContext context)=>RemoteFeatureGateR36(feature:'account',builder:(context)=>Scaffold(appBar:AppBar(title:const Text('Student Hub'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Student Hub',steps:['Choose a service category.','Open the available tools for your account.','Review the specific tool instructions before acting.'])))),body:StudyPageM08(children:[
    const StudyHeroM08(title:'Your everyday toolkit',subtitle:'Organize your student life, prepare for work and find support.',icon:Icons.build_circle_outlined,eyebrow:'STUDENT HUB'),
    _grid(context,StudentHubRouteR249.values.take(4)),
    Column(children:[if(active)const SponsorPlacementR70(placement:'student_hub'),_grid(context,StudentHubRouteR249.values.skip(4))]),
  ])));
  Widget _grid(BuildContext context,Iterable<StudentHubRouteR249> routes)=>ServiceGridR249(items:[for(final route in routes)(id:route.name,title:route.title,detail:route.description,icon:route.icon)],open:(id){
    if(!active||!AuthApi.hasUsableAccess)return;
    final route=StudentHubRouteR249.values.byName(id);
    Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>route==StudentHubRouteR249.worklife?const WorkLifeToolsScreen056():StudentHubOverviewR249(route:route)));
  });
}

class StudentHubOverviewR249 extends StatelessWidget {
  const StudentHubOverviewR249({super.key,required this.route});
  final StudentHubRouteR249 route;
  List<({String title,String detail,IconData icon,Widget page})> get actions=>switch(route){
    StudentHubRouteR249.finance=>[
      (title:'Everyday finance utilities',detail:'Open the separate free toolkit; no automatic transfer of account or financial information.',icon:Icons.calculate_outlined,page:const WorkLifeToolsScreen056()),
      (title:'Campus Walk access',detail:'Review your existing subscription and access status.',icon:Icons.workspace_premium_outlined,page:const Subscription055iScreen()),
    ],
    StudentHubRouteR249.career=>[
      (title:'Quick CV Builder',detail:'Create and export your own CV.',icon:Icons.description_outlined,page:const QuickCv034e()),
      (title:'Gigs and Opportunities',detail:'Plus access required for listings; Free preview remains available.',icon:Icons.work_outline,page:const CampusCareer056()),
    ],
    StudentHubRouteR249.documents=>[
      (title:'Open My Documents',detail:'Manage and review files in the existing encrypted local library.',icon:Icons.folder_open_outlined,page:const SharedMaterials034e()),
      (title:'Search my academic records',detail:'Search authorized local records privately.',icon:Icons.search,page:const LocalSearch055n()),
    ],
    StudentHubRouteR249.planner=>[
      (title:'Personal organization utilities',detail:'Open the separate everyday toolkit.',icon:Icons.event_note_outlined,page:const WorkLifeToolsScreen056()),
      (title:'Coordinate with my study plan',detail:'Review available study time and other commitments in the academic planner.',icon:Icons.school_outlined,page:const AcademicCoachM02()),
    ],
    StudentHubRouteR249.support=>[
      (title:'Chat Support',detail:'Private support, including a request for human assistance.',icon:Icons.chat_outlined,page:const SupportChatR182()),
      (title:'Account access guidance',detail:'Review the current access status. For a dispute use Chat Support.',icon:Icons.info_outline,page:const Subscription055iScreen()),
    ],
    StudentHubRouteR249.worklife=>[],
  };
  @override Widget build(BuildContext context)=>RemoteFeatureGateR36(feature:'account',builder:(context){
    final links=actions;
    return Scaffold(appBar:AppBar(title:Text(route.title),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Student Hub',steps:['Choose a service category.','Open the available tools for your account.','Review the specific tool instructions before acting.'])))),body:StudyPageM08(children:[
      StudyHeroM08(title:route.title,subtitle:route.description,icon:route.icon,eyebrow:'STUDENT HUB'),
      if(route==StudentHubRouteR249.finance)const Text('Budgeting guidance and utilities only. Campus Walk does not provide banking, transfers or student loans.'),
      if(route==StudentHubRouteR249.planner)const Text('Personal organization is separate from your academic study plan. Changes require your own review.'),
      for(var i=0;i<links.length;i++) ...[
        if(i==1&&route.placement.isNotEmpty)SponsorPlacementR70(placement:route.placement),
        Card(child:ListTile(leading:Icon(links[i].icon),title:Text(links[i].title),subtitle:Text(links[i].detail),trailing:const Icon(Icons.chevron_right),onTap:(){if(AuthApi.hasUsableAccess)Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>links[i].page));})),
      ],
    ]));
  });
}
