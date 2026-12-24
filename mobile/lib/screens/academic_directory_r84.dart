import 'package:flutter/material.dart';

enum AcademicToolR84 {
  start('Start studying','Study & revision','study workspace focus timer',Icons.play_arrow_rounded),
  quick('Quick Study','Study & revision','focus fast timer',Icons.bolt),
  notes('Smart Notes','Study & revision','ocr photo pdf notebook',Icons.note_alt_outlined),
  recall('Smart Recall','Study & revision','active recall revision history',Icons.psychology_outlined),
  mastery('Topic Mastery','Study & revision','weak topics mastery revision',Icons.insights),
  materials('Study Materials','Study & revision','library document pdf photo',Icons.folder_open),
  courses('My Courses','Planning','subjects course registration',Icons.menu_book),
  timetable('Lecture Timetable','Planning','schedule classes calendar',Icons.calendar_month),
  planner('Study Planner','Planning','academic planner assignment deadlines',Icons.event_note),
  assistant('Academic Assistant','Planning','academic brain coach questions intelligence intervention',Icons.psychology_outlined),
  autopilot('Academic Autopilot','Planning','plan day schedule',Icons.auto_awesome),
  tomorrow('Tomorrow Plan','Planning','one tap next day plan',Icons.event_available),
  catchup('Exam Catch-Up','Exams','automatic catch-up missed blocks replan',Icons.history),
  practice('Past Questions & Mocks','Exams','mock examinations quiz practice',Icons.quiz_outlined),
  rescue('Exam Rescue','Exams','exam revision preparation rescue',Icons.school_outlined),
  mistakes('Mistake Bank','Exams','wrong answers revision',Icons.fact_check_outlined),
  questions('University Question Bank','Exams','institutional official questions',Icons.library_books_outlined),
  cgpa('CGPA Goal Simulator','Performance','grade forecast simulation',Icons.calculate_outlined),
  gpa('Free GPA Calculator','Performance','grade credits calculator',Icons.calculate),
  report('Weekly Academic Report','Performance','weekly insights performance',Icons.bar_chart),
  comeback('30-Day Comeback','Performance','recovery consistency',Icons.restart_alt),
  growth('Personal Study Challenges','Performance','goals growth challenges',Icons.flag_outlined),
  allowances('Academic Allowances','Performance','usage quota offline reservations',Icons.offline_bolt_outlined);
  const AcademicToolR84(this.label,this.group,this.aliases,this.icon);
  final String label,group,aliases;
  final IconData icon;
  bool matches(String query) {
    final terms=query.toLowerCase().trim().split(RegExp(r'\s+'));
    final text='$label $group $aliases'.toLowerCase();
    return terms.every(text.contains);
  }
}

/// Selects a tool, then closes. The Home dispatcher opens the original guarded
/// route, so Back returns directly to Home instead of stacking more hubs.
class AcademicDirectoryR84 extends StatefulWidget {
  const AcademicDirectoryR84({super.key});
  @override State<AcademicDirectoryR84> createState()=>_AcademicDirectoryR84State();
}
class _AcademicDirectoryR84State extends State<AcademicDirectoryR84> {
  String query='';
  @override Widget build(BuildContext context) {
    final matches=AcademicToolR84.values.where((tool)=>tool.matches(query)).toList();
    return Scaffold(appBar:AppBar(title:const Text('All academic tools')),body:SafeArea(child:Column(children:[
      Padding(padding:const EdgeInsets.all(16),child:TextField(onChanged:(value)=>setState(()=>query=value),
        decoration:const InputDecoration(labelText:'Find a tool',prefixIcon:Icon(Icons.search)))),
      Expanded(child:matches.isEmpty ? const Center(child:Text('No matching tools. Try a different search.')) :
        ListView(padding:const EdgeInsets.fromLTRB(16,0,16,24),children:[
          for(final group in const ['Planning','Study & revision','Exams','Performance'])
            if(matches.any((tool)=>tool.group==group)) ...[
              Padding(padding:const EdgeInsets.symmetric(vertical:8),child:Text(group,style:Theme.of(context).textTheme.titleMedium)),
              for(final tool in matches.where((tool)=>tool.group==group)) Card(child:ListTile(
                key:ValueKey('academic-tool-${tool.name}'),leading:Icon(tool.icon),title:Text(tool.label),
                trailing:const Icon(Icons.chevron_right),onTap:()=>Navigator.of(context).pop(tool))),
            ],
        ])),
    ])));
  }
}

class PinnedAcademicToolsR84 extends StatefulWidget {
  const PinnedAcademicToolsR84({super.key,required this.initial});
  final List<AcademicToolR84> initial;
  @override State<PinnedAcademicToolsR84> createState()=>_PinnedAcademicToolsR84State();
}
class _PinnedAcademicToolsR84State extends State<PinnedAcademicToolsR84> {
  late final List<AcademicToolR84> selected=[...widget.initial];
  @override Widget build(BuildContext context)=>SafeArea(child:SizedBox(height:MediaQuery.sizeOf(context).height*.75,
    child:Column(children:[
      Padding(padding:const EdgeInsets.all(12),child:Text('Choose up to 6 quick tools · ${selected.length}/6',style:Theme.of(context).textTheme.titleMedium)),
      Expanded(child:ListView(children:[for(final tool in AcademicToolR84.values.where((t)=>t!=AcademicToolR84.start))
        CheckboxListTile(value:selected.contains(tool),title:Text(tool.label),secondary:Icon(tool.icon),
          onChanged:!selected.contains(tool)&&selected.length>=6?null:(value)=>setState((){if(value==true) {
            selected.add(tool);
          } else {
            selected.remove(tool);
          }}))])),
      Padding(padding:const EdgeInsets.all(12),child:FilledButton(onPressed:selected.isEmpty?null:()=>Navigator.of(context).pop([...selected]),child:const Text('Save quick tools'))),
    ])));
}
