import 'package:flutter/material.dart';

/// A single scroll surface: static controls plus lazily constructed records.
/// Keeps the existing page-storage key, keyboard dismissal and refresh gesture.
class CampusSectionList056 extends StatelessWidget {
  const CampusSectionList056({super.key, required this.header,
    required this.itemCount, required this.itemBuilder,
    this.footer = const [], this.padding = const EdgeInsets.all(16)});
  final List<Widget> header, footer;
  final int itemCount;
  final IndexedWidgetBuilder itemBuilder;
  final EdgeInsetsGeometry padding;
  @override
  Widget build(BuildContext context) => ListView.builder(
    padding: padding,
    physics: const AlwaysScrollableScrollPhysics(),
    keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
    itemCount: header.length + itemCount + footer.length,
    itemBuilder: (context, index) {
      if (index < header.length) return header[index];
      final row = index - header.length;
      if (row < itemCount) return itemBuilder(context, row);
      return footer[row - itemCount];
    },
  );
}

/// A compact feature summary with theme-derived contrast and no fixed text height.
class CampusFeatureBanner056 extends StatelessWidget {
  const CampusFeatureBanner056({super.key, required this.icon,
    required this.title, required this.description, this.details = const []});
  final IconData icon;
  final String title, description;
  final List<Widget> details;
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final c = theme.colorScheme;
    return Card(clipBehavior: Clip.antiAlias, child: DecoratedBox(
      decoration: BoxDecoration(gradient: LinearGradient(
        begin: Alignment.topLeft, end: Alignment.bottomRight,
        colors: [c.primaryContainer, c.surface])),
      child: Padding(padding: const EdgeInsets.all(16), child: Column(
        crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            DecoratedBox(decoration: BoxDecoration(color: c.primary,
              borderRadius: BorderRadius.circular(12)), child: Padding(
                padding: const EdgeInsets.all(10), child: Icon(icon, color: c.onPrimary))),
            const SizedBox(width: 12), Expanded(child: Text(title,
              style: theme.textTheme.titleLarge?.copyWith(color: c.onSurface))),
          ]),
          const SizedBox(height: 10), Text(description,
            style: theme.textTheme.bodyMedium?.copyWith(color: c.onSurface)),
          if (details.isNotEmpty) ...[const SizedBox(height: 8), ...details],
        ],
      )),
    ));
  }
}
