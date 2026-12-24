import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/widgets/campus_tab_shell_r84.dart';
import 'package:campusos_mobile/screens/academic_directory_r84.dart';
void main(){
  testWidgets('main tabs retain the original state and mount lazily',(tester) async {
    final builds=<int>{};
    await tester.pumpWidget(MaterialApp(home:CampusTabShellR84(pageBuilder:(index,active){builds.add(index);return Scaffold(body:TextField(key:ValueKey('tab-$index')));} )));
    expect(builds,{0});
    await tester.enterText(find.byKey(const ValueKey('tab-0')),'retained');
    await tester.tap(find.text('Profile'));await tester.pumpAndSettle();expect(builds,{0,5});
    await tester.tap(find.text('Home'));await tester.pumpAndSettle();
    expect(find.text('retained'),findsOneWidget);
  });
  testWidgets('academic directory searches aliases and returns selected tool',(tester)async{
    AcademicToolR84? selected;
    await tester.pumpWidget(MaterialApp(home:Builder(builder:(context)=>Scaffold(body:TextButton(onPressed:()async{selected=await Navigator.of(context).push<AcademicToolR84>(MaterialPageRoute(builder:(_)=>const AcademicDirectoryR84()));},child:const Text('Open directory'))))));
    await tester.tap(find.text('Open directory'));await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField),'wrong answers');await tester.pumpAndSettle();
    await tester.tap(find.text('Mistake Bank'));await tester.pumpAndSettle();expect(selected,AcademicToolR84.mistakes);
  });
}
