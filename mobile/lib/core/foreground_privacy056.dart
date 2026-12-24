import 'dart:async';
import 'package:flutter/material.dart';

/// UI privacy boundary for the entire Navigator, including dialogs and deep routes.
/// This does not encrypt data, revoke server access or stop in-flight operations.
class ForegroundPrivacy056 extends StatefulWidget {
  const ForegroundPrivacy056({super.key, required this.authenticated,
    required this.sessionGeneration, required this.requiresUnlock,
    required this.verifyUnlock, required this.signOut, required this.child});
  final bool authenticated;
  final int sessionGeneration;
  final Future<bool> Function() requiresUnlock;
  final Future<bool> Function() verifyUnlock;
  final Future<void> Function() signOut;
  final Widget child;
  @override
  State<ForegroundPrivacy056> createState() => _ForegroundPrivacy056State();
}

class _ForegroundPrivacy056State extends State<ForegroundPrivacy056>
    with WidgetsBindingObserver {
  bool _visible = true, _locked = false, _needsCheck = false, _busy = false;
  int _cycle = 0;
  String _message = '';
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    final state = WidgetsBinding.instance.lifecycleState;
    _visible = state == null || state == AppLifecycleState.resumed;
    if (widget.authenticated && !_visible) {
      _locked = true; _needsCheck = true;
    }
  }
  @override
  void didUpdateWidget(covariant ForegroundPrivacy056 oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.authenticated != widget.authenticated ||
        oldWidget.sessionGeneration != widget.sessionGeneration) {
      _cycle++; _busy = false; _message = '';
      _locked = widget.authenticated && !_visible;
      _needsCheck = _locked;
    }
  }
  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    if (state != AppLifecycleState.resumed && widget.authenticated) {
      FocusManager.instance.primaryFocus?.unfocus();
    }
    setState(() {
      _visible = state == AppLifecycleState.resumed;
      if (widget.authenticated && (state == AppLifecycleState.paused ||
          state == AppLifecycleState.hidden || state == AppLifecycleState.detached)) {
        _cycle++; _locked = true; _needsCheck = true;
      }
    });
    if (_visible) unawaited(_resolvePolicy());
  }
  bool _current(int cycle, int generation) => mounted && widget.authenticated &&
      cycle == _cycle && generation == widget.sessionGeneration;
  Future<void> _resolvePolicy() async {
    if (!mounted || !widget.authenticated || !_visible || !_needsCheck || _busy) return;
    final cycle = _cycle, generation = widget.sessionGeneration;
    setState(() { _busy = true; _needsCheck = false; _message = ''; });
    try {
      final required = await widget.requiresUnlock();
      if (_current(cycle, generation)) setState(() => _locked = required);
    } catch (_) {
      if (_current(cycle, generation)) {
        setState(() {
          _locked = true; _message = 'Protection could not be checked. Retry or sign in again.';
        });
      }
    } finally {
      if (mounted && generation == widget.sessionGeneration && widget.authenticated) {
        setState(() => _busy = false);
        if (_needsCheck && _visible) unawaited(_resolvePolicy());
      }
    }
  }
  Future<void> _unlock() async {
    if (_busy || !_visible || !_locked || !widget.authenticated) return;
    final cycle = _cycle, generation = widget.sessionGeneration;
    setState(() { _busy = true; _message = ''; });
    try {
      final ok = await widget.verifyUnlock();
      if (_current(cycle, generation)) {
        setState(() {
          _locked = !ok;
          if (!ok) _message = 'Biometric verification was not completed. Retry or sign in again.';
        });
      }
    } catch (_) {
      if (_current(cycle, generation)) {
        setState(() {
          _message = 'Biometric protection is unavailable. Retry or sign in again.';
        });
      }
    } finally {
      if (mounted && generation == widget.sessionGeneration && widget.authenticated) {
        setState(() => _busy = false);
        if (_needsCheck && _visible) unawaited(_resolvePolicy());
      }
    }
  }
  Future<void> _signOut() async {
    if (_busy || !_visible) return;
    final generation = widget.sessionGeneration;
    setState(() => _busy = true);
    try { await widget.signOut(); }
    catch (_) {
      if (mounted && widget.authenticated && generation == widget.sessionGeneration) {
        setState(() => _message = 'Sign-out could not finish. Retry.');
      }
    } finally {
      if (mounted && widget.authenticated && generation == widget.sessionGeneration) {
        setState(() => _busy = false);
      }
    }
  }
  @override
  Widget build(BuildContext context) {
    final covered = widget.authenticated && (!_visible || _locked);
    return Stack(fit: StackFit.expand, children: [
      ExcludeSemantics(excluding: covered, child: ExcludeFocus(excluding: covered,
        child: AbsorbPointer(absorbing: covered, child: widget.child))),
      if (covered) Material(color: Theme.of(context).colorScheme.surface,
        child: SafeArea(child: Center(child: SingleChildScrollView(
          padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.lock_outline, size: 48),
              const SizedBox(height: 16),
              const Text('Campus Walk is protected', textAlign: TextAlign.center),
              if (_visible && _locked) ...[
                const SizedBox(height: 12),
                const Text('Verify your device biometrics to continue.', textAlign: TextAlign.center),
                if (_message.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 12), child: Text(_message, textAlign: TextAlign.center)),
                const SizedBox(height: 16),
                FilledButton.icon(onPressed: _busy ? null : _unlock,
                  icon: const Icon(Icons.security), label: const Text('Unlock')),
                TextButton(onPressed: _busy ? null : _signOut, child: const Text('Sign in again')),
                if (_busy) const Padding(padding: EdgeInsets.all(12), child: CircularProgressIndicator()),
              ],
            ])))),
      ),
    ]);
  }
}
