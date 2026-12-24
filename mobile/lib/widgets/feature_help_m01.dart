import 'package:flutter/material.dart';

/// Local, reusable guidance. Instructions are supplied by the feature owner.
/// Opening help never performs the feature action or makes a network request.
class FeatureHelpM01 extends StatelessWidget {
  const FeatureHelpM01({super.key, required this.feature, required this.steps});
  final String feature;
  final List<String> steps;

  static double barHeight(BuildContext context) {
    final height = MediaQuery.textScalerOf(context).scale(15) * 1.5 + 12;
    return height < 48 ? 48 : height;
  }

  @override
  Widget build(BuildContext context) => Tooltip(
    message: 'How to use $feature',
    child: TextButton.icon(
      style: TextButton.styleFrom(minimumSize: const Size(48, 48),
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        tapTargetSize: MaterialTapTargetSize.padded),
      icon: const Icon(Icons.help_outline, size: 18),
      label: const Text('How to use'),
      onPressed: () => showModalBottomSheet<void>(
        context: context, showDragHandle: true, isScrollControlled: true,
        useSafeArea: true,
        constraints: const BoxConstraints(maxWidth: 560),
        builder: (sheetContext) => SafeArea(child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheetContext).height * .82),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [Text('How to use $feature', style: Theme.of(sheetContext).textTheme.titleLarge),
                for (var i = 0; i < steps.length; i++) Padding(
                  padding: const EdgeInsets.only(top: 12), child: Text('${i + 1}. ${steps[i]}')),
                const SizedBox(height: 12),
                Align(alignment: Alignment.centerRight, child: TextButton(
                  onPressed: () => Navigator.of(sheetContext).pop(), child: const Text('Close'))),
              ],
            ),
          ),
        )),
      ),
    ),
  );
}
