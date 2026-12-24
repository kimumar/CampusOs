import 'package:flutter/material.dart';

/// Evidence-backed presentation only. Never upgrades eligibility or grants access.
String jobTextR85(Map job, String key, String fallback) {
  final value = job[key]?.toString().trim() ?? '';
  return value.isEmpty ? fallback : value;
}
String jobPayR85(Map job) => switch (job['payment_status']) {
  'paid' => 'Paid', 'unpaid' => 'Unpaid — Experience Only', _ => 'Compensation not disclosed',
};
String jobEligibilityR85(Map job) => switch (job['nigeria_eligibility_status']) {
  'confirmed' => 'Nigeria confirmed', 'potential' => 'Potentially eligible', _ => 'Eligibility needs review',
};
String jobVerificationR85(Map job) => job['engine_verified'] == true ? 'Independently checked' :
    job['verification_method'] == 'provider_status_api' && job['provider_status_verified'] == true
        ? 'Provider status checked' : 'Awaiting independent re-verification';
String jobLocationR85(Map job) {
  final parts = [jobTextR85(job, 'city', ''), jobTextR85(job, 'state', '')].where((v) => v.isNotEmpty).toSet();
  return parts.isEmpty ? 'Location not specified' : parts.join(', ');
}
Uri? jobApplicationUriR85(Object? raw) {
  final uri = Uri.tryParse(raw?.toString() ?? '');
  if (uri == null || uri.scheme != 'https' || uri.host.isEmpty || uri.userInfo.isNotEmpty) return null;
  return uri;
}
class CareerTagR85 extends StatelessWidget {
  const CareerTagR85({super.key, required this.label, required this.icon, this.primary = false});
  final String label;
  final IconData icon;
  final bool primary;
  @override Widget build(BuildContext context) {
    final theme = Theme.of(context); final c = theme.colorScheme;
    return DecoratedBox(decoration: BoxDecoration(color: primary ? c.primaryContainer : c.surfaceContainerHighest,
      borderRadius: BorderRadius.circular(12)), child: Padding(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      child: Row(mainAxisSize: MainAxisSize.min, children: [Icon(icon, size: 16, color: primary ? c.onPrimaryContainer : c.onSurfaceVariant),
        const SizedBox(width: 6), Flexible(child: Text(label, style: theme.textTheme.labelMedium?.copyWith(color: primary ? c.onPrimaryContainer : c.onSurfaceVariant)))])));
  }
}
class CareerJobCardR85 extends StatelessWidget {
  const CareerJobCardR85({super.key, required this.job, required this.onTap, this.recommended = false});
  final Map job;
  final VoidCallback? onTap;
  final bool recommended;
  @override Widget build(BuildContext context) {
    final theme = Theme.of(context); final c = theme.colorScheme;
    final reasons = job['recommendation_reasons'];
    return Card(margin: const EdgeInsets.only(bottom: 12), elevation: 0, color: c.surfaceContainerLow,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22), side: BorderSide(color: c.outlineVariant)),
      clipBehavior: Clip.antiAlias, child: InkWell(onTap: onTap, child: Padding(padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Container(padding: const EdgeInsets.all(11), decoration: BoxDecoration(color: c.primaryContainer, borderRadius: BorderRadius.circular(14)),
              child: Icon(Icons.business_outlined, color: c.onPrimaryContainer)),
            const SizedBox(width: 12), Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(jobTextR85(job, 'title', 'Untitled vacancy'), style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w800)),
              const SizedBox(height: 4), Text(jobTextR85(job, 'employer', 'Employer not specified'), style: theme.textTheme.bodyMedium?.copyWith(color: c.onSurfaceVariant)),
            ])), const SizedBox(width: 4), const Icon(Icons.chevron_right_rounded),
          ]), const SizedBox(height: 14),
          Wrap(spacing: 7, runSpacing: 7, children: [
            CareerTagR85(label: jobTextR85(job, 'arrangement_label', jobTextR85(job, 'arrangement', 'Arrangement unconfirmed')), icon: Icons.work_outline),
            CareerTagR85(label: jobPayR85(job), icon: Icons.payments_outlined),
            CareerTagR85(label: jobEligibilityR85(job), icon: Icons.public, primary: job['nigeria_eligibility_status'] == 'confirmed'),
            if (job['experience_status'] == 'experience_not_stated') const CareerTagR85(label: 'Experience not stated', icon: Icons.school_outlined),
            if (job['sponsored_recruitment'] == true) const CareerTagR85(label: 'Sponsored recruitment', icon: Icons.campaign_outlined),
          ]), const SizedBox(height: 12),
          if (jobLocationR85(job) != 'Location not specified') Text(jobLocationR85(job), style: theme.textTheme.bodyMedium),
          Text(jobVerificationR85(job), style: theme.textTheme.bodySmall?.copyWith(color: c.onSurfaceVariant)),
          if (recommended && reasons is List && reasons.isNotEmpty) ...[const SizedBox(height: 8), Text(reasons.join(' • '), style: theme.textTheme.bodySmall)],
          if (recommended && job['match_checks'] is List) Text((job['match_checks'] as List).whereType<String>().join(' • '), style:theme.textTheme.bodySmall),
          const Divider(height: 24), Row(children: [Expanded(child: Text('Deadline: ${jobTextR85(job, 'deadline', 'Not specified')}', style: theme.textTheme.labelMedium)),
            const SizedBox(width: 8), Text('View job', style: theme.textTheme.labelLarge?.copyWith(color: c.primary, fontWeight: FontWeight.w700))]),
        ]))));
  }
}
