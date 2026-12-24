import 'package:flutter/material.dart';
import '../core/app_theme.dart';
import '../services/auth_api.dart';
import '../services/subscription055i.dart';
import 'subscription055i_screen.dart';

class CareerPromoM24 extends StatelessWidget {
  const CareerPromoM24({super.key, required this.opportunities});
  final bool opportunities;
  @override Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final features = opportunities
      ? const ['Scholarships and funding','Fellowships and exchange programmes','Competitions and professional development']
      : const ['Nigeria-eligible remote work','Internships and graduate opportunities','Entry-level career discovery'];
    return ListView(padding: const EdgeInsets.all(18), children: [
      Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 540), child: Container(
        padding: const EdgeInsets.all(24),
        decoration: BoxDecoration(borderRadius: BorderRadius.circular(28),
          gradient: const LinearGradient(begin: Alignment.topLeft,end: Alignment.bottomRight,
            colors: [Color(0xFF51336E), CampusTheme.royal]),
          border: Border.all(color: CampusTheme.gold.withValues(alpha:.6))),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Align(alignment:Alignment.center,child:CircleAvatar(radius:38,backgroundColor:Colors.white12,
            child:Icon(opportunities?Icons.school_outlined:Icons.work_outline_rounded,color:CampusTheme.champagne,size:38))),
          const SizedBox(height:20),
          Text(opportunities?'Your ambition deserves more.':'Your career starts here.',textAlign:TextAlign.center,
            style:theme.textTheme.headlineMedium?.copyWith(color:CampusTheme.champagne)),
          const SizedBox(height:10),
          Text(opportunities?'Explore educational and professional possibilities with Plus.':'Explore ways to gain experience and build your career while studying.',
            textAlign:TextAlign.center,style:theme.textTheme.bodyLarge?.copyWith(color:Colors.white)),
          const SizedBox(height:20),
          for(final feature in features) Padding(padding:const EdgeInsets.symmetric(vertical:8),child:Row(children:[
            const Icon(Icons.check_circle_outline,color:CampusTheme.champagne,size:20),const SizedBox(width:12),
            Expanded(child:Text(feature,style:const TextStyle(color:Colors.white))),])),
          const SizedBox(height:20),
          FilledButton(style:FilledButton.styleFrom(backgroundColor:CampusTheme.champagne,foregroundColor:CampusTheme.royal),
            onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const Subscription055iScreen())),
            child:const Text('Explore with Campus Walk Plus')),
          const SizedBox(height:8),
          Text(AuthApi.onlineSessionVerified?Subscription055i.prices(AuthApi.account):'Connect to confirm current Plus pricing',textAlign:TextAlign.center,style:const TextStyle(color:Colors.white70)),
        ]),
      ))),
    ]);
  }
}
