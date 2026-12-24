import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/student_hub_r249.dart';
import 'package:campusos_mobile/core/app_theme.dart';
import 'package:campusos_mobile/services/auth_api.dart';
void main(){
  test('six approved routes and no WorkLife placement',(){
    expect(StudentHubRouteR249.values.map((r)=>r.title).toList(),['WorkLife Tools','Student Finance','Career Tools','My Documents','Personal Planner','Student Support']);
    expect(StudentHubRouteR249.worklife.placement,isEmpty);
  });
  testWidgets('missing account fails closed',(tester)async{
    AuthApi.account=null;
    await tester.pumpWidget(const MaterialApp(home:StudentHubR249()));
    expect(find.text('Feature unavailable'),findsOneWidget);
    expect(find.text('My Documents'),findsNothing);
  });
  testWidgets('auth-derived gradient matches theme values',(tester)async{
    for(final theme in [CampusTheme.light,CampusTheme.dark,CampusTheme.nightComfort]){
      await tester.pumpWidget(MaterialApp(theme:theme,home:Builder(builder:(context){
        final gradient=CampusTheme.authGradient(context), colors=Theme.of(context).colorScheme;
        expect(gradient.colors,[colors.primaryContainer,colors.surface,colors.tertiaryContainer]);
        expect(gradient.stops,[0,.53,1]);
        return const SizedBox();
      })));
    }
  });
}
