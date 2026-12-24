import '../widgets/remote_feature_gate_r36.dart';
import 'package:flutter/material.dart';
import '../widgets/study_visual_m08.dart';
import 'package:url_launcher/url_launcher.dart';

/// A direct, free entry to the separate WorkLife Tools website.
/// It intentionally opens the external browser rather than embedding a WebView
/// or duplicating the tools catalogue inside Campus Walk.
class WorkLifeToolsScreen056 extends StatelessWidget {
  const WorkLifeToolsScreen056({super.key, this.onOpen});

  static final Uri website = Uri.parse('https://worklife-tools.online/');
  final Future<void> Function()? onOpen;

  Future<void> _open(BuildContext context) async {
    try {
      if (onOpen != null) {
        await onOpen!();
        return;
      }
      final opened = await launchUrl(
        website,
        mode: LaunchMode.externalApplication,
      );
      if (!opened) throw StateError('External browser did not open.');
    } catch (_) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Unable to open WorkLife Tools. Please try again.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'worklife',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('WorkLife Tools')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(18),
          children: [
            const StudyHeroM08(title:'Your everyday toolkit',subtitle:'Practical utilities for campus, work and life, available free.',icon:Icons.build_circle_outlined,eyebrow:'WORKLIFE TOOLS'),
            const SizedBox(height:12),
            Card(
              margin: EdgeInsets.zero,
              child: Padding(
                padding: const EdgeInsets.all(22),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      width: 58,
                      height: 58,
                      decoration: BoxDecoration(
                        color: theme.colorScheme.primaryContainer,
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: Icon(
                        Icons.build_circle_outlined,
                        size: 31,
                        color: theme.colorScheme.onPrimaryContainer,
                      ),
                    ),
                    const SizedBox(height: 18),
                    Text(
                      'Free tools for everyday work',
                      style: theme.textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Open the WorkLife Tools collection in your browser. It is a separate online service, so you can use it without adding another crowded section to your Campus Walk Home screen.',
                      style: theme.textTheme.bodyMedium?.copyWith(height: 1.5),
                    ),
                    const SizedBox(height: 20),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        onPressed: () => _open(context),
                        icon: const Icon(Icons.open_in_new_rounded),
                        label: const Text('Open WorkLife Tools'),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Opens worklife-tools.online in your external browser.',
                      style: theme.textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
