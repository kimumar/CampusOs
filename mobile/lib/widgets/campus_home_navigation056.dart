import 'package:flutter/material.dart';

/// The six main destinations. Detailed tools remain inside their parent areas.
class CampusHomeNavigation056 extends StatelessWidget {
  const CampusHomeNavigation056({
    super.key,
    required this.selectedIndex,
    required this.onDestinationSelected,
  });

  final int selectedIndex;
  final ValueChanged<int> onDestinationSelected;

  static const destinations = [
    NavigationDestination(icon: Icon(Icons.home_rounded), label: 'Home'),
    NavigationDestination(icon: Icon(Icons.groups_2_outlined), label: 'Campus\nLife'),
    NavigationDestination(icon: Icon(Icons.build_outlined), label: 'Student\nHub'),
    NavigationDestination(icon: Icon(Icons.work_outline_rounded), label: 'Gigs'),
    NavigationDestination(icon: Icon(Icons.psychology_outlined), label: 'Campus\nAI'),
    NavigationDestination(icon: Icon(Icons.person_outline_rounded), label: 'Profile'),
  ];

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.textScalerOf(context).scale(16) > 20 || MediaQuery.sizeOf(context).width < 480) {
      // Preserve all six named destinations without clipping scaled labels.
      return Material(color: Theme.of(context).colorScheme.surface, child: SafeArea(top: false,
        child: SingleChildScrollView(scrollDirection: Axis.horizontal, child: Row(children: [
          for (var i = 0; i < destinations.length; i++) Semantics(selected: i == selectedIndex,
            child: TextButton(onPressed: () => onDestinationSelected(i), child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              child: Column(mainAxisSize: MainAxisSize.min, children: [destinations[i].icon,
                Text(destinations[i].label, textAlign: TextAlign.center),
                if (i == selectedIndex) const Icon(Icons.check, size: 16),
              ])))),
        ]))));
    }
    return NavigationBar(selectedIndex: selectedIndex,
      onDestinationSelected: onDestinationSelected, destinations: destinations);
  }
}
