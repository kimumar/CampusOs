import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/widgets/campus_route056y.dart';

void main(){
  for(final sheet in [false,true]){
    testWidgets('controllers survive route exit (sheet=$sheet)',(tester) async {
      final controller=TextEditingController();var closed=false;
      await tester.pumpWidget(MaterialApp(home:Scaffold(body:Builder(builder:(context)=>TextButton(child:const Text('Open'),onPressed:() async {
        Widget form(BuildContext ctx)=>Material(child:Column(mainAxisSize:MainAxisSize.min,children:[TextField(controller:controller),TextButton(onPressed:()=>Navigator.of(ctx).pop(),child:const Text('Close'))]));
        if(sheet){await retainedCampusSheet<void>(context:context,builder:form);}else{await retainedCampusDialog<void>(context:context,builder:form);}
        controller.dispose();closed=true;
      })))));
      await tester.tap(find.text('Open'));await tester.pumpAndSettle();
      await tester.tap(find.text('Close'));await tester.pumpAndSettle();
      expect(closed,isTrue);expect(tester.takeException(),isNull);
    });
  }
}
