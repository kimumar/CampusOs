import 'package:flutter/material.dart';
import '../core/app_theme.dart';

/// A bounded, non-networked visual loading state. It conveys no fabricated data.
class CampusLoading056 extends StatelessWidget {
  const CampusLoading056({super.key, this.label = 'Loading…'});
  final String label;
  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Semantics(liveRegion: true, label: label, child: ExcludeSemantics(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Padding(padding: const EdgeInsets.all(12), child: Text(label,
          style: Theme.of(context).textTheme.bodyMedium)),
        for (var i = 0; i < 3; i++) Card(child: Padding(padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (final fraction in [.68, .92, .43]) Padding(
              padding: const EdgeInsets.only(bottom: 9), child: FractionallySizedBox(
                widthFactor: fraction, child: Container(height: 12, decoration: BoxDecoration(
                  color: colors.onSurface.withValues(alpha: .09), borderRadius: BorderRadius.circular(6)))),
            ),
          ]))),
      ]),
    ));
  }
}

/// Motion is visual only; accessibility reads the actual value immediately.
class CampusProgress056 extends StatelessWidget {
  const CampusProgress056({super.key, required this.value, required this.color});
  final double value;
  final Color color;
  @override
  Widget build(BuildContext context) {
    final actual = value.clamp(0.0, 1.0).toDouble();
    return Semantics(label: 'Mission completion', value: '${(actual * 100).round()}%',
      child: ExcludeSemantics(child: TweenAnimationBuilder<double>(
        duration: CampusTheme.motion(context), curve: Curves.easeOutCubic,
        tween: Tween<double>(begin: 0, end: actual),
        builder: (context, display, child) => Stack(alignment: Alignment.center, children: [
          SizedBox.expand(child: CircularProgressIndicator(value: display, strokeWidth: 9,
            strokeCap: StrokeCap.round, color: color, backgroundColor: color.withValues(alpha: .25))),
          Padding(padding: const EdgeInsets.all(12), child: FittedBox(fit: BoxFit.scaleDown,
            child: Text('${(actual * 100).round()}%', style: TextStyle(color: color,
              fontWeight: FontWeight.w900, fontSize: 22)))),
        ]),
      )));
  }
}
