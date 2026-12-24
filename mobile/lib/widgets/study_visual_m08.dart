import 'package:flutter/material.dart';

/// Presentation only. No session, network, storage or reward decisions.
class StudyPageM08 extends StatelessWidget {
  const StudyPageM08({super.key, required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Center(
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 760),
      child: SafeArea(top:false,child:ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          for (final child in children) ...[child, const SizedBox(height: 12)],
        ],
      )),
    ),
  );
}

enum StudyToneM08 { violet, secondary, tertiary }

class StudyHeroM08 extends StatelessWidget {
  const StudyHeroM08({super.key, required this.title, required this.subtitle,
    required this.icon, required this.eyebrow, this.tone = StudyToneM08.violet});
  final String title, subtitle, eyebrow;
  final StudyToneM08 tone;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final (background, foreground, accent, onAccent) = switch (tone) {
      StudyToneM08.violet => (colors.primaryContainer, colors.onPrimaryContainer, colors.primary, colors.onPrimary),
      StudyToneM08.secondary => (colors.secondaryContainer, colors.onSecondaryContainer, colors.secondary, colors.onSecondary),
      StudyToneM08.tertiary => (colors.tertiaryContainer, colors.onTertiaryContainer, colors.tertiary, colors.onTertiary),
    };
    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        gradient: LinearGradient(begin:Alignment.topLeft,end:Alignment.bottomRight,colors:[background,Color.alphaBlend(accent.withValues(alpha:.10),background)]),
        borderRadius: BorderRadius.circular(26),
        border: Border.all(color: colors.outlineVariant),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        DecoratedBox(
          decoration: BoxDecoration(color: accent, borderRadius: BorderRadius.circular(16)),
          child: Padding(padding: const EdgeInsets.all(12), child: Icon(icon, color: onAccent, size: 28)),
        ),
        const SizedBox(height: 14),
        Text(eyebrow, style: theme.textTheme.labelLarge?.copyWith(color: foreground, letterSpacing: 1.1)),
        const SizedBox(height: 5),
        Text(title, style: theme.textTheme.headlineSmall?.copyWith(color: foreground, fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        Text(subtitle, style: theme.textTheme.bodyMedium?.copyWith(color: foreground, height: 1.45)),
      ]),
    );
  }
}

class StudyPanelM08 extends StatelessWidget {
  const StudyPanelM08({super.key, required this.title, required this.icon, required this.children});
  final String title;
  final IconData icon;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      elevation: 0,
      color: colors.surfaceContainerLow,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22), side: BorderSide(color: colors.outlineVariant)),
      child: Padding(padding: const EdgeInsets.all(16), child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Icon(icon, color: colors.primary, size: 24),
            const SizedBox(width: 10),
            Expanded(child: Text(title, style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700))),
          ]),
          const SizedBox(height: 12),
          for (final child in children) ...[child, const SizedBox(height: 9)],
        ],
      )),
    );
  }
}

class StudyProgressM08 extends StatelessWidget {
  const StudyProgressM08({super.key, required this.value, required this.target, required this.label});
  final num value, target;
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final measurable = target > 0 && value.isFinite && target.isFinite;
    final fraction = measurable
        ? (value / target).clamp(0.0, 1.0).toDouble() : 0.0;
    final percent = measurable ? '${(fraction * 100).round()}%' : '—';
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: colors.surfaceContainerHighest, borderRadius: BorderRadius.circular(16)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Expanded(child: Text(label, style: theme.textTheme.bodyMedium)),
          const SizedBox(width: 10),
          Text(percent, style: theme.textTheme.titleMedium?.copyWith(color: colors.primary, fontWeight: FontWeight.w800)),
        ]),
        if (measurable) ...[
          const SizedBox(height: 12),
          ClipRRect(borderRadius: BorderRadius.circular(10), child: LinearProgressIndicator(value: fraction, minHeight: 9, semanticsLabel: label)),
        ],
      ]),
    );
  }
}

class StudyNoticeM08 extends StatelessWidget {
  const StudyNoticeM08({super.key, required this.message, this.icon = Icons.info_outline, this.error = false});
  final String message;
  final IconData icon;
  final bool error;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final foreground = error ? colors.onErrorContainer : colors.onSurfaceVariant;
    return Semantics(liveRegion:true,child:Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: error ? colors.errorContainer : colors.surfaceContainerHighest, borderRadius: BorderRadius.circular(16)),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Icon(icon, size: 21, color: foreground), const SizedBox(width: 10),
        Expanded(child: Text(message, style: TextStyle(color: foreground, height: 1.4))),
      ]),
    ));
  }
}

class StudyAccessM08 extends StatelessWidget {
  const StudyAccessM08({super.key, required this.message});
  final String message;
  @override
  Widget build(BuildContext context) => StudyPageM08(children: [
    StudyHeroM08(title: 'Your study space', subtitle: message, icon: Icons.lock_outline, eyebrow: 'ACCESS REQUIRED'),
  ]);
}

/// Full-width, wrapping answer option; selection remains owned by the caller.
class StudyAnswerM08 extends StatelessWidget {
  const StudyAnswerM08({super.key, required this.index, required this.label,
    required this.selected, required this.onPressed});
  final int index;
  final String label;
  final bool selected;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Semantics(
      selected: selected,
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
          minimumSize: const Size(0, 52),
          backgroundColor: selected ? colors.primaryContainer : null,
          foregroundColor: selected ? colors.onPrimaryContainer : colors.onSurface,
          side: BorderSide(color: selected ? colors.primary : colors.outlineVariant),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        ),
        child: Row(children: [
          Text(String.fromCharCode(65 + index)),
          const SizedBox(width: 12),
          Expanded(child: Text(label, textAlign: TextAlign.start)),
          const SizedBox(width: 8),
          Icon(selected ? Icons.check_circle : Icons.radio_button_unchecked, size: 20),
        ]),
      ),
    );
  }
}
