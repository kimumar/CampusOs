import 'package:flutter/material.dart';

import 'campus_responsive.dart';

/// Standardized page header for Campus Walk screens.
///
/// Provides consistent typography, spacing, and layout across all
/// application screens while supporting compact and wide displays.
class CampusPageHeader extends StatelessWidget {
  const CampusPageHeader({
    super.key,
    required this.title,
    this.subtitle,
    this.actions,
    this.leading,
  });

  final String title;
  final String? subtitle;
  final List<Widget>? actions;
  final Widget? leading;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    final compact = MediaQuery.sizeOf(context).width < 600 || MediaQuery.textScalerOf(context).scale(16) > 20;
    final heading = Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (leading != null) ...[
            leading!,
            const SizedBox(width: 12),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  title,
                  semanticsLabel: title,
                  style: theme.textTheme.headlineMedium,
                ),
                if (subtitle != null && subtitle!.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    subtitle!,
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (!compact && actions != null && actions!.isNotEmpty) ...[
            const SizedBox(width: 12),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: actions!,
            ),
          ],
        ],
      );
    return Padding(padding: CampusResponsive.pageInsets(context), child: compact
      ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [heading,
          if (actions != null && actions!.isNotEmpty) ...[
            const SizedBox(height: 10), Wrap(spacing: 8, runSpacing: 8, children: actions!),
          ],
        ]) : heading);
  }
}