import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:campusos_mobile/services/auth_api.dart';
import 'release056_auth_test.dart' show accountFixture, first;
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/campus_life_screen056.dart';
import 'package:campusos_mobile/screens/campus_network050.dart';
import 'package:campusos_mobile/screens/worklife_tools_screen056.dart';
import 'package:campusos_mobile/widgets/campus_home_navigation056.dart';

Future<void> loginFixture(WidgetTester tester) async {
  FlutterSecureStorage.setMockInitialValues({});
  await tester.runAsync(() async {
    await http.runWithClient(() => AuthApi.login('fixture@example.invalid','fixture-password'), () => MockClient((request) async {
      final body = request.url.path.endsWith('/login/') ? {'access':'fixture-access','refresh':'fixture-refresh'} : accountFixture(first,'paid');
      return http.Response(jsonEncode(body),200,headers:{'content-type':'application/json'});
    }));
  });
  addTearDown(() async { await http.runWithClient(AuthApi.logout, () => MockClient((_) async => http.Response('{}',200))); });
}
void main() {
  testWidgets('main navigation exposes only the six major destinations', (tester) async {
    int? selected;
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        bottomNavigationBar: CampusHomeNavigation056(
          selectedIndex: 0,
          onDestinationSelected: (value) => selected = value,
        ),
      ),
    ));

    expect(find.text('Home'), findsOneWidget);
    expect(find.text('Campus\nLife'), findsOneWidget);
    expect(find.text('Student\nHub'), findsOneWidget);
    expect(find.text('Gigs'), findsOneWidget);
    expect(find.text('Campus\nAI'), findsOneWidget);
    expect(find.text('Profile'), findsOneWidget);
    expect(find.text('Courses'), findsNothing);
    expect(find.text('Timetable'), findsNothing);

    await tester.tap(find.text('Student\nHub'));
    expect(selected, 2);
    await tester.tap(find.text('Campus\nLife'));
    expect(selected, 1);
  });

  testWidgets('Campus Life retains direct Connect and Study Circles routes', (tester) async {
    await loginFixture(tester);
    Widget? opened;
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await http.runWithClient(() async {
      await tester.pumpWidget(MaterialApp(
        home: CampusLifeScreen056(onOpen: (screen) async { opened = screen; }),
      ));
      await tester.pumpAndSettle();
    }, () => MockClient((request) async {
      if(request.url.path.contains('commercial-placement')){
        return http.Response('{"availability":{},"placement":null}',200,
          headers:{'content-type':'application/json'});
      }
      return http.Response('{}',404);
    }));

    expect(find.text('Campus Connect'), findsOneWidget);
    expect(find.text('Study Circles'), findsOneWidget);
    expect(find.text('Campus Opportunities'), findsNothing);
    expect(find.text('WorkLife Tools'), findsNothing);

    await tester.ensureVisible(find.byKey(const ValueKey('connect')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('connect')));
    expect(opened, isA<CampusModuleScreen>());
    expect((opened as CampusModuleScreen).module, CampusModule055nf.connect);
    await tester.ensureVisible(find.byKey(const ValueKey('circles')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('circles')));
    expect((opened as CampusModuleScreen).module, CampusModule055nf.circles);
    expect(tester.takeException(), isNull);
  });

  testWidgets('WorkLife Tools opens the separate website action', (tester) async {
    await loginFixture(tester);
    var opened = false;
    await tester.pumpWidget(MaterialApp(
      home: WorkLifeToolsScreen056(onOpen: () async { opened = true; }),
    ));
    expect(find.text('WorkLife Tools'), findsOneWidget);
    expect(find.text('Open WorkLife Tools'), findsOneWidget);
    await tester.tap(find.text('Open WorkLife Tools'));
    await tester.pump();
    expect(opened, isTrue);
    expect(tester.takeException(), isNull);
  });
}
