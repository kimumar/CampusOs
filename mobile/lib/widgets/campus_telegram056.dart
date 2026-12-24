import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

/// Voluntary community link; no account data or credentials are passed out.
class CampusTelegram056 extends StatelessWidget {
  const CampusTelegram056({super.key, this.launcher});

  static final Uri invitation = Uri.parse('https://t.me/+eiphrpLnYXk0M2Rk');
  static final Uri telegramApp = Uri(
    scheme: 'tg', host: 'join', queryParameters: {'invite': 'eiphrpLnYXk0M2Rk'},
  );
  final Future<bool> Function(Uri uri)? launcher;

  Future<bool> _launch(Uri uri) async {
    try {
      return await (launcher?.call(uri) ??
          launchUrl(uri, mode: LaunchMode.externalApplication));
    } catch (_) {
      return false;
    }
  }

  Future<void> _open(BuildContext context) async {
    if (await _launch(telegramApp)) return;
    if (!context.mounted) return;
    if (await _launch(invitation)) return;
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
      content: Text('Unable to open Telegram. Check your connection and try again.'),
    ));
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return ListTile(
      leading: Icon(Icons.send_outlined, color: colors.primary),
      title: const Text('Join Campus Walk Telegram'),
      subtitle: Text('Connect with fellow students, receive updates and stay informed.',
          style: TextStyle(fontSize: 12, color: colors.onSurfaceVariant)),
      trailing: const Icon(Icons.open_in_new_rounded),
      onTap: () => _open(context),
    );
  }
}
