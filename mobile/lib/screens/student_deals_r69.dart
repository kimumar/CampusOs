import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/sponsor_placement_r70.dart';

class StudentDealsR69 extends StatefulWidget {
  const StudentDealsR69({super.key});
  @override
  State<StudentDealsR69> createState() => _StudentDealsR69State();
}

class _StudentDealsR69State extends State<StudentDealsR69> {
  final _epoch=AuthApi.sessionGeneration;
  List<Map<String,dynamic>> merchants=[];
  List<Map<String,dynamic>> offers=[];
  bool loading=true;
  bool _inFlight=false;
  String? error;
  bool get accessible => _epoch==AuthApi.sessionGeneration && AuthApi.canOpenCwic('connect/');

  @override
  void initState(){super.initState();load();}

  Future<void> load() async {
    if (!mounted || _epoch!=AuthApi.sessionGeneration || _inFlight) return;
    _inFlight=true;
    setState((){loading=true;error=null;merchants=[];offers=[];});
    try {
      await AuthApi.ensureOnline();
      if(!mounted || !accessible) throw StateError('Verify online campus access.');
      final data=await AuthApi.merchantDirectoryR69();
      if(!mounted || !accessible)return;
      final rows=(data['merchants'] as List).map((r)=>Map<String,dynamic>.from(r as Map)).toList();
      if(mounted && accessible)setState((){merchants=rows;offers=((data['offers']??[]) as List).map((r)=>Map<String,dynamic>.from(r as Map)).toList();});
    }catch(e){if(mounted && _epoch==AuthApi.sessionGeneration)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{_inFlight=false;if(mounted)setState(()=>loading=false);}
  }

  @override
  Widget build(BuildContext context)=>ValueListenableBuilder<int>(valueListenable:AuthApi.remotePolicyChanges,builder:(context,revision,child)=>_content(context));

  Widget _content(BuildContext context){
    return Scaffold(appBar:AppBar(title:const Text('Student Deals')),
      body:SafeArea(child:RefreshIndicator(onRefresh:load,child:ListView(padding:const EdgeInsets.fromLTRB(18,12,18,28),physics:const AlwaysScrollableScrollPhysics(),children:[
        const StudyHeroM08(title:'Discover your campus businesses',subtitle:'Find reviewed merchants and available student offers.',icon:Icons.storefront_outlined,eyebrow:'STUDENT DEALS'),
        const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Student Deals',steps:['Browse merchants available to your campus.','Read the public business details and confirm offers directly with the merchant.','Sponsored deals are labelled. Campus Walk does not process purchases from this directory.'])),
        if(loading)const Center(child:CircularProgressIndicator())
        else if(!accessible)const Text('Verified online campus access is required.')
        else if(error!=null)...[Text(error!),TextButton(onPressed:load,child:const Text('Try again'))]
        else ...[
          const VoluntaryListingsM27B(placement:'student_deals'),
          if(offers.isNotEmpty)Text('Reviewed student offers',style:Theme.of(context).textTheme.titleLarge),
          for(final deal in offers)StudyPanelM08(title:'${deal['title']}',icon:Icons.local_offer_outlined,children:[Text('${deal['merchant']}'),Text('${deal['description']}'),Text('Terms: ${deal['terms']}'),Text('Expires ${deal['ends_at']}'),SelectableText('${deal['contact']}')]),
          Text('Verified merchants',style:Theme.of(context).textTheme.titleLarge),
          if(merchants.isEmpty)const Padding(padding:EdgeInsets.symmetric(vertical:18),child:Text('No reviewed merchants are available for your campus yet.')),
          for(final merchant in merchants) Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text('${merchant['name']}',style:Theme.of(context).textTheme.titleMedium),const SizedBox(height:6),Text('${merchant['description']}'),const SizedBox(height:10),Text('${merchant['location']}'),SelectableText('${merchant['contact']}')]))),
        ],
      ]))));
  }
}
