import 'package:flutter/material.dart';
import 'campus_home_navigation056.dart';

/// One root route, six lazy retained destinations. Detailed routes use the
/// existing root Navigator so account revocation still closes them globally.
class CampusTabShellR84 extends StatefulWidget {
  const CampusTabShellR84({super.key, required this.pageBuilder});
  final Widget Function(int index, bool active) pageBuilder;
  @override State<CampusTabShellR84> createState() => _CampusTabShellR84State();
}
class _CampusTabShellR84State extends State<CampusTabShellR84> {
  int selected = 0;
  final visited = <int>{0};
  void select(int index) {
    if (index == selected) return;
    FocusManager.instance.primaryFocus?.unfocus();
    setState(() { selected = index; visited.add(index); });
  }
  @override Widget build(BuildContext context) => PopScope<Object?>(
    canPop: selected == 0,
    onPopInvokedWithResult: (didPop, result) { if (!didPop && selected != 0) select(0); },
    child: Scaffold(
      body: IndexedStack(index: selected, children: [
        for (var index = 0; index < CampusHomeNavigation056.destinations.length; index++)
          TickerMode(key: ValueKey('main-tab-$index'), enabled: selected == index,
            child: visited.contains(index) ? widget.pageBuilder(index, selected == index) : const SizedBox.shrink()),
      ]),
      bottomNavigationBar: CampusHomeNavigation056(selectedIndex: selected, onDestinationSelected: select),
    ),
  );
}
