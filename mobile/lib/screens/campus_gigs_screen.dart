import '../widgets/career_visual_r85.dart';
import '../widgets/study_visual_m08.dart';
import '../services/academic_quota_m24.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/campus_section_list056.dart';
import '../widgets/campus_feedback056.dart';
import '../widgets/campus_empty_state.dart';
import 'package:printing/printing.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:flutter/material.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:pdf/pdf.dart';
import '../services/auth_api.dart';
import '../services/skill_match046.dart';
import 'quick_cv034e.dart';
import 'application_readiness046.dart';
import 'gigs_tracker055l.dart';

class CampusGigsScreen extends StatefulWidget {
  const CampusGigsScreen({super.key, this.embedded = false, this.initialSection = 6});
  final bool embedded;
  final int initialSection;
  @override
  State<CampusGigsScreen> createState() => _CampusGigsScreenState();
}

class _CampusGigsScreenState extends State<CampusGigsScreen> {
  final sections = const ['General Jobs', 'My Department', 'Jobs in My State', 'Explore Careers', 'AI Work Platforms', 'Saved Jobs', 'Recommended Jobs', 'Gain Experience', 'Sponsored Recruitment'];
  final sectionKeys = const ['general', 'department', 'state', 'explore', '', 'saved', 'recommended', 'experience', 'promoted'];
  final String? accountId = AuthApi.account?['id']?.toString();
  final _generation = AuthApi.sessionGeneration;
  bool get sameAccount => _generation == AuthApi.sessionGeneration && accountId != null && accountId == AuthApi.account?['id']?.toString();
  bool _refreshing = false;
  bool _openingJob = false;
  String _appliedQuery = '';
  int selected = 6;
  bool busy = true;
  String? error;
  String residence = '';
  String? lastRefresh;
  String? matchNotice;
  List<dynamic> jobs = [];
  List<dynamic> aiPlatforms = [];
  int? nextOffset;
  bool loadingMore = false;
  List<String> states = [];
  bool entitled = false;
  bool recruitmentEnabled = false;
  final search = TextEditingController();
  String eligibility = '';
  String arrangement = '';
  final department = TextEditingController();
  int total = 0;
  int? verifiedTotal;
  String get filters => '&q=${Uri.encodeQueryComponent(search.text.trim())}&eligibility=$eligibility&arrangement=$arrangement&department=${Uri.encodeQueryComponent(department.text.trim())}';
  @override
  void dispose() { search.dispose(); department.dispose(); super.dispose(); }

  @override
  void initState() { super.initState(); selected=widget.initialSection>=0 && widget.initialSection<sectionKeys.length ? widget.initialSection : 6; _load(); }

  Future<void> _load() async {
    if (!mounted || _refreshing || loadingMore || !sameAccount) return;
    _refreshing = true;
    var section = selected;
    var query = 'section=${sectionKeys[section]}$filters';
    setState(() { busy = true; error = null; });
    try {
      await AuthApi.ensureOnline();
      if (!mounted || !sameAccount) return;
      final access = await AuthApi.gigs('access/');
      if (!mounted || !sameAccount) return;
      entitled = access['allowed'] == true;
      recruitmentEnabled = access['recruitment_enabled'] == true;
      if (!recruitmentEnabled && sectionKeys[section] == 'promoted') { section = 6; selected = section; query = 'section=${sectionKeys[section]}$filters'; }
      residence = (access['residence_state'] ?? '').toString();
      states = (access['states'] as List?)?.map((e) => e.toString()).toList() ?? [];
      if (entitled && section == 4) {
        final result = await AuthApi.gigs('ai-platforms/');
        if (!mounted || !sameAccount) return;
        aiPlatforms = result['platforms'] as List? ?? [];
        jobs = []; nextOffset = null; total = 0; verifiedTotal = null;
      } else if (entitled) {
        final result = await AuthApi.gigs('jobs/?$query');
        if (!mounted || !sameAccount) return;
        _appliedQuery = query;
        total = result['total'] is int ? result['total'] as int : 0;
        verifiedTotal = result['verified_total'] is int ? result['verified_total'] as int : null;
        jobs = (result['results'] as List? ?? []).whereType<Map>().where((j) => j['id'] != null).toList();
        nextOffset = result['next_offset'] is int ? result['next_offset'] as int : null;
        lastRefresh = result['last_refresh']?.toString();
        matchNotice = result['refresh_notice']?.toString();
      } else { jobs = []; nextOffset = null; total = 0; verifiedTotal = null; }
    } catch (exception) {
      if (!mounted || !sameAccount) return;
      // Show a meaningful diagnostic instead of treating every HTTP response
      // (including missing routes) as a connectivity failure.
      error = AuthApi.verificationMessage(exception);
      jobs = []; nextOffset = null; total = 0; verifiedTotal = null;
    } finally { _refreshing = false; if (mounted && sameAccount) setState(() => busy = false); }
  }

  Future<void> _loadMore() async {
    if (busy || loadingMore || nextOffset == null || selected == 4 || !sameAccount || _appliedQuery.isEmpty) return;
    final offset = nextOffset!;
    final query = _appliedQuery;
    setState(() => loadingMore = true);
    try {
      final result = await AuthApi.gigs('jobs/?$query&offset=$offset');
      if (!mounted || !sameAccount) return;
      final incoming = result['results'] as List? ?? [];
      final seen = jobs.map((j) => (j as Map)['id']).toSet();
      setState(() {
        jobs.addAll(incoming.whereType<Map>().where((j) => j['id'] != null && seen.add(j['id'])));
        final next = result['next_offset'];
        nextOffset = next is int && next > offset ? next : null;
      });
    } catch (_) {
      if (mounted && sameAccount) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('More jobs could not load. Retry.')));
    } finally {
      if (mounted && sameAccount) setState(() => loadingMore = false);
    }
  }

  Future<void> _chooseState() async {
    final selectedState = await showModalBottomSheet<String>(context: context,
      isScrollControlled: true, showDragHandle: true, builder: (context) => SafeArea(
        child: SizedBox(height: MediaQuery.sizeOf(context).height * .72,
          child: ListView(children: [
            const ListTile(title: Text('Current state of residence')),
            for (final state in states) ListTile(title: Text(state), onTap: () => Navigator.pop(context,state)),
          ]))));
    if (selectedState == null || !mounted || !sameAccount || busy || loadingMore) return;
    try {
      await AuthApi.gigs('preference/', method: 'PATCH', data: {'residence_state': selectedState});
      if (!mounted || !sameAccount) return;
      residence = selectedState;
      await _load();
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Could not save your state. Retry when online.')));
    }
  }

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'gigs',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if(!sameAccount || !AuthApi.onlineSessionVerified) return Scaffold(body: Center(child: Column(mainAxisSize: MainAxisSize.min, children: [const Text('Verify your online account to use Campus Gigs.'), if (sameAccount) TextButton(onPressed: busy ? null : _load, child: const Text('Retry'))])));
    final visibleJobs = List<dynamic>.of(jobs, growable: false);
    return Scaffold(appBar: widget.embedded ? null : AppBar(title: const Text('Campus Gigs')),
      body: SafeArea(child: RefreshIndicator(onRefresh: _load, child: CampusSectionList056(
        key: const PageStorageKey('campus-gigs-list'),
        padding: const EdgeInsets.all(16), header: [
          if (entitled && selected==6) const Text('Recommended search: remote internship; skills: Python, SQL; hours: 15. Share only optional skills and available hours you choose to enter.'),
          if (entitled && selected==6 && matchNotice!=null) Text(matchNotice!),
          CampusFeatureBanner056(icon: Icons.work_outline_rounded,
            title: 'Build your career while studying',
            description: 'Explore qualifying opportunities and apply on the employer or trusted recruitment platform. Confirm current eligibility and never pay a recruitment fee.',
            details: [if (entitled && AuthApi.canOpenPaidOnline && !busy && selected != 4) ...[
                Text('$total matching opportunities', style: Theme.of(context).textTheme.titleMedium),
                if (verifiedTotal != null) Text('$verifiedTotal independently reverified'),
              ],
              Text(lastRefresh == null ? 'Last successful refresh: Not yet available' : 'Last successful refresh: ${lastRefresh!.split("T").first}'),
            ]),
          const FeatureHelpM01(feature: 'Campus Gigs', steps: ['Open a job section with Plus access.', 'Filter roles by location and eligibility.', 'Open the listing to review and apply on the official site.']),
          const SizedBox(height: 12),
          if (busy) const CampusLoading056(label: 'Checking available jobs…')
          else if (error != null) ...[
            CampusEmptyState(icon: Icons.cloud_off_outlined, title: 'Jobs could not load', message: error, action: _load, actionLabel: 'Retry'),
          ] else if (!entitled || !AuthApi.canOpenPaidOnline) const Card(child: Padding(padding: EdgeInsets.all(20),
            child: Text('Campus Gigs requires an active paid subscription or complimentary pass. Trial-only accounts cannot access jobs.')))
          else ...[
            if(!widget.embedded) OutlinedButton.icon(onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const QuickCv034e())), icon: const Icon(Icons.description_outlined), label: const Text('Quick CV Builder')),
            if(!widget.embedded) OutlinedButton.icon(onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const GigsTracker055l())), icon: const Icon(Icons.assignment_outlined), label: const Text('My applications')),
            const SizedBox(height: 8),
            TextField(controller: search, textInputAction: TextInputAction.search, onSubmitted: (_) { if (!loadingMore && !busy) _load(); }, decoration: InputDecoration(labelText: 'Search roles, companies or skills', helperText: 'Submit to apply a new search', prefixIcon: const Icon(Icons.search), suffixIcon: IconButton(onPressed: loadingMore || busy ? null : _load, icon: const Icon(Icons.arrow_forward)), border: const OutlineInputBorder())),
            Card(child: ExpansionTile(title: const Text('Filters'), subtitle: Text('${eligibility.isEmpty ? "All eligibility" : eligibility} • ${arrangement.isEmpty ? "All work modes" : arrangement}'), leading: const Icon(Icons.tune), children: [Padding(padding: const EdgeInsets.all(12), child: Wrap(spacing: 8, runSpacing: 4, children: [
              ChoiceChip(label: const Text('All eligibility'), selected: eligibility.isEmpty, onSelected: loadingMore || busy ? null : (_) { eligibility = ''; _load(); }),
              ChoiceChip(label: const Text('Nigeria confirmed'), selected: eligibility == 'confirmed', onSelected: loadingMore || busy ? null : (_) { eligibility = 'confirmed'; _load(); }),
              ChoiceChip(label: const Text('Potentially eligible'), selected: eligibility == 'potential', onSelected: loadingMore || busy ? null : (_) { eligibility = 'potential'; _load(); }),
              for (final mode in const ['', 'remote', 'hybrid', 'onsite']) ChoiceChip(label: Text(mode.isEmpty ? 'All work modes' : mode == 'onsite' ? 'On-site' : mode == 'hybrid' ? 'Hybrid' : 'Remote'), selected: arrangement == mode, onSelected: loadingMore || busy ? null : (_) { arrangement = mode; _load(); }),
            ])),
            ListTile(title: Text(residence.isEmpty ? 'Select your state of residence' : 'Your state: $residence'),
              trailing: const Icon(Icons.edit_location_alt_outlined), onTap: busy || loadingMore ? null : _chooseState),
            ])),
            Wrap(spacing: 7, runSpacing: 4, children: [
              for (final index in [6, 0, 1, 2, 3, 4, 5, 7, if (recruitmentEnabled) 8])
                Padding(padding: const EdgeInsets.only(right: 7), child: ChoiceChip(
                  label: Text(sections[index]), selected: selected == index,
                  onSelected: loadingMore || busy ? null : (_) { selected = index; _load(); })),
            ]),
            if (selected == 4) ...[
              const Card(child: Padding(padding: EdgeInsets.all(16), child: Text(
                'AI work platforms: these are official platform links, NOT verified open jobs. Confirm current openings, pay, assessments and eligibility for Nigeria before applying. Never pay an application fee.'))),
              for (final item in aiPlatforms)
                Card(child: ListTile(
                  title: Text((item['name'] ?? '').toString()),
                  subtitle: Text(((item['specialties'] as List?) ?? const []).join(' • ')),
                  trailing: const Icon(Icons.open_in_new),
                  onTap: () async {
                    if(!sameAccount||!AuthApi.canOpenPaidOnline)return;
                    try {
                      final latest=await AuthApi.gigs('ai-platforms/');
                      if(!mounted||!sameAccount||!AuthApi.canOpenPaidOnline)return;
                      final rows=latest['platforms'];
                      if(rows is! List||!rows.whereType<Map>().any((row)=>row['url']==item['url']&&row['name']==item['name']))return;
                      final uri=Uri.tryParse((item['url']??'').toString());
                      if(uri!=null&&uri.scheme=='https'&&uri.host.isNotEmpty&&uri.userInfo.isEmpty)await launchUrl(uri,mode:LaunchMode.externalApplication);
                    }catch(_){/* No stale platform navigation. */}
                  },
                )),
            ] else ...[
              if (selected == 8) const Padding(padding: EdgeInsets.symmetric(vertical: 8), child: Text("Optional sponsored recruitment. Payment does not buy verification. Ordinary job rankings are unchanged.")),
              if (selected == 6) const Padding(padding: EdgeInsets.symmetric(vertical: 8), child: Text("Opportunities ranked by your department, Nigeria eligibility, selected state and verification freshness. Always check the employer’s requirements.")),
              if (selected == 3) TextField(controller: department, textInputAction: TextInputAction.search, onSubmitted: (_) { if (!loadingMore && !busy) _load(); }, decoration: const InputDecoration(labelText: "Explore a department", prefixIcon: Icon(Icons.school_outlined))),
              if (jobs.isEmpty) const Card(child: Padding(padding: EdgeInsets.all(20),
              child: Text('No eligible jobs are available in this section right now. Discovery runs automatically. Pull down to refresh or explore other careers.'))),
            ],
          ],
        ],
        itemCount: !busy && error == null && entitled && AuthApi.canOpenPaidOnline && selected != 4 ? visibleJobs.length : 0,
        itemBuilder: (context, index) {
          final value = visibleJobs[index];
          return CareerJobCardR85(job: value as Map, recommended: selected == 6,
                onTap: () async {
                  if (!sameAccount || !AuthApi.canOpenPaidOnline || _openingJob) return;
                  _openingJob = true;
                  try {
                  if (value['sponsored_recruitment'] == true) {
                    try {
                      final fresh = await AuthApi.gigs('jobs/${value['id']}/promotion-click/', method: 'POST', data: {'token': value['promotion_token']});
                      if (!mounted || !context.mounted || !sameAccount) return;
                      await Navigator.push(context, MaterialPageRoute(builder: (_) => CampusJobDetail(job: {...Map<String,dynamic>.from(fresh), 'sponsored_recruitment': true})));
                    } catch (_) { if (mounted && context.mounted && sameAccount) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('This promotion is no longer available. Refresh jobs.'))); }
                  } else {
                    await Navigator.push(context, MaterialPageRoute(builder: (_) => CampusJobDetail(job: Map<String,dynamic>.from(value))));
                  }
                  if (mounted && sameAccount && selected == 5) await _load();
                  } finally { _openingJob = false; }
                }
              );
        },
        footer: [
          if (!busy && error == null && entitled && AuthApi.canOpenPaidOnline && selected != 4 && nextOffset != null)
            Padding(padding: const EdgeInsets.symmetric(vertical: 12), child:
              OutlinedButton(onPressed: loadingMore ? null : _loadMore,
                child: Text(loadingMore ? 'Loading jobs...' : 'Load more jobs'))),
        ]))));
  }
}

class CampusJobDetail extends StatefulWidget {
  const CampusJobDetail({super.key, required this.job});
  final Map<String,dynamic> job;
  @override State<CampusJobDetail> createState() => _CampusJobDetailState();
}

class _CampusJobDetailState extends State<CampusJobDetail> {
  final _owner = AuthApi.account?['id'];
  final _epoch = AuthApi.sessionGeneration;
  bool get allowed => _owner != null && _owner == AuthApi.account?['id'] && _epoch == AuthApi.sessionGeneration && AuthApi.canOpenPaidOnline;
  Map<String,dynamic>? _current;
  String? _error;
  bool _checking = false, _opening = false, _reporting = false;
  bool reported = false, saved = false, savingJob = false, tracking = false;
  bool _savedKnown = false, _trackingKnown = false;
  String? applicationStatus;
  static const applicationStages = ['preparing', 'applied', 'interview', 'offer', 'closed'];
  String get _path => 'jobs/${widget.job['id']}/';
  @override void initState() { super.initState(); _refresh(); }
  Future<Map<String,dynamic>> _readCurrent() async {
    if (!allowed) throw StateError('Account access changed');
    final data = await AuthApi.gigs(_path);
    if (!mounted || !allowed || '${data['id']}' != '${widget.job['id']}') throw StateError('Listing or account changed');
    return {...data, if (widget.job['sponsored_recruitment'] == true) 'sponsored_recruitment': true};
  }
  Future<void> _refresh() async {
    if (!allowed || _checking || _opening || savingJob || tracking) return;
    setState(() { _checking = true; _error = null; _current = null; _savedKnown = false; _trackingKnown = false; });
    try {
      final fresh = await _readCurrent();
      if (!mounted || !allowed) return;
      setState(() => _current = fresh);
      await Future.wait([_readSaved(), _readApplication()]);
    } catch (_) {
      if (mounted && allowed) setState(() => _error = 'This listing could not be confirmed. It may be unavailable or your connection may have changed.');
    } finally { if (mounted) setState(() => _checking = false); }
  }
  Future<void> _readSaved() async {
    try {
      final result = await AuthApi.gigs('${_path}saved/');
      if (mounted && allowed && !savingJob && result['saved'] is bool) setState(() { saved = result['saved'] == true; _savedKnown = true; });
    } catch (_) { /* Unknown is not unsaved. */ }
  }
  Future<void> _readApplication() async {
    try {
      final result = await AuthApi.gigs('${_path}application/');
      if (mounted && allowed && !tracking) setState(() { final stage = result['status']; applicationStatus = applicationStages.contains(stage) ? stage as String : null; _trackingKnown = true; });
    } catch (_) { /* Unknown is not an application status. */ }
  }
  void _message(String value) { if (mounted && allowed) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(value))); }
  Future<void> _toggleSaved() async {
    if (savingJob || !allowed || !_savedKnown || _checking) return;
    setState(() => savingJob = true);
    try {
      final result = await AuthApi.gigs('${_path}saved/', method: saved ? 'DELETE' : 'POST');
      if (mounted && allowed) setState(() { saved = result['saved'] == true; _savedKnown = result['saved'] is bool; });
    } catch (_) { if (mounted && allowed) setState(() => _savedKnown = false); _message('Could not confirm saved status. Refresh before retrying.'); }
    finally { if (mounted) setState(() => savingJob = false); }
  }
  Future<void> _setApplication(String stage) async {
    if (tracking || !allowed || !_trackingKnown || _checking || !applicationStages.contains(stage)) return;
    setState(() => tracking = true);
    try {
      final result = await AuthApi.gigs('${_path}application/', method: 'POST', data: {'status': stage});
      if (mounted && allowed) setState(() { final value = result['status']; applicationStatus = applicationStages.contains(value) ? value as String : null; _trackingKnown = applicationStatus != null; });
    } catch (_) { if (mounted && allowed) setState(() => _trackingKnown = false); _message('Could not confirm application status. Refresh before retrying.'); }
    finally { if (mounted) setState(() => tracking = false); }
  }
  Future<void> _apply() async {
    if (!allowed || _opening || _checking || _current == null) return;
    setState(() => _opening = true);
    try {
      final fresh = await _readCurrent();
      if (!mounted || !allowed) return;
      final previous = jobApplicationUriR85(_current?['application_url']);
      final uri = jobApplicationUriR85(fresh['application_url']);
      setState(() => _current = fresh);
      if (uri == null) { _message('No valid official application link is available.'); return; }
      if (uri != previous) { _message('The application link changed. Review the updated listing before opening it.'); return; }
      if (!await launchUrl(uri, mode: LaunchMode.externalApplication)) _message('Could not open application page.');
    } catch (_) {
      if (mounted && allowed) setState(() { _current = null; _error = 'The listing could not be reconfirmed. Refresh before applying.'; });
    } finally { if (mounted) setState(() => _opening = false); }
  }
  Future<void> _report() async {
    if (!allowed || reported || _reporting || _current == null) return;
    setState(() => _reporting = true);
    try { await AuthApi.gigs('${_path}report/', method: 'POST'); if (mounted && allowed) setState(() => reported = true); }
    catch (_) { _message('Could not send report. Try again when online.'); }
    finally { if (mounted) setState(() => _reporting = false); }
  }
  @override Widget build(BuildContext context) => ValueListenableBuilder<int>(valueListenable: AuthApi.remotePolicyChanges, builder: (context, revision, child) => _content(context));
  Widget _content(BuildContext context) {
    if (!allowed) return Scaffold(appBar: AppBar(title: const Text('Job details')), body: const Center(child: Padding(padding: EdgeInsets.all(24), child: Text('An active paid subscription or complimentary pass and verified online access are required.'))));
    final job = _current;
    if (job == null) return Scaffold(appBar: AppBar(title: const Text('Job details')), body: _checking ? const SingleChildScrollView(child: CampusLoading056(label: 'Confirming vacancy…')) : Center(child: CampusEmptyState(icon: Icons.work_off_outlined, title: 'Listing unavailable', message: _error ?? 'Refresh to confirm this vacancy.', action: _refresh, actionLabel: 'Retry')));
    final uri = jobApplicationUriR85(job['application_url']);
    final theme = Theme.of(context); final colors = theme.colorScheme;
    return Scaffold(appBar: AppBar(title: const Text('Job details'), actions: [IconButton(tooltip: 'Refresh vacancy', onPressed: _checking || _opening || savingJob || tracking ? null : _refresh, icon: const Icon(Icons.refresh))]),
      bottomNavigationBar: SafeArea(top: false, child: Material(color: colors.surface, elevation: 3, child: Padding(padding: const EdgeInsets.fromLTRB(16, 10, 16, 12), child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (uri != null) Text('External application • ${uri.host}', textAlign: TextAlign.center, maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.labelSmall),
        const SizedBox(height: 6), FilledButton.icon(onPressed: _opening || _checking || uri == null ? null : _apply, icon: const Icon(Icons.open_in_new_rounded), label: Text(_opening ? 'Checking listing…' : 'Open application page')),
      ])))),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        StudyHeroM08(title: jobTextR85(job, 'title', 'Untitled vacancy'), subtitle: jobTextR85(job, 'employer', 'Employer not specified'), icon: Icons.business_outlined, eyebrow: 'VACANCY DETAILS'),
        const SizedBox(height: 12), Wrap(spacing: 8, runSpacing: 8, children: [
          CareerTagR85(label: jobPayR85(job), icon: Icons.payments_outlined), CareerTagR85(label: jobEligibilityR85(job), icon: Icons.public, primary: job['nigeria_eligibility_status'] == 'confirmed'),
          CareerTagR85(label: jobVerificationR85(job), icon: Icons.fact_check_outlined),
          if (job['sponsored_recruitment'] == true) const CareerTagR85(label: 'Sponsored recruitment', icon: Icons.campaign_outlined),
        ]), const SizedBox(height: 12),
        StudyPanelM08(title: 'Job overview', icon: Icons.work_outline, children: [
          _fact('Work arrangement', jobTextR85(job, 'arrangement_label', 'Unconfirmed')),
          _fact('Location', jobLocationR85(job)), _fact('Payment', jobPayR85(job)),
          if (jobTextR85(job, 'compensation', '').isNotEmpty) _fact('Compensation wording', jobTextR85(job, 'compensation', 'Not disclosed')),
          _fact('Deadline', jobTextR85(job, 'deadline', 'Not specified')),
          _fact('Source', jobTextR85(job, 'source', 'Not specified')),
          _fact('Last checked', jobTextR85(job, 'last_verified', 'Pending').split('T').first),
        ]),
        StudyPanelM08(title: 'Eligibility & requirements', icon: Icons.checklist_rounded, children: [
          if (job['experience_status'] == 'experience_not_stated') const StudyNoticeM08(message: 'Experience not stated. Confirm your suitability with the employer.'),
          for (final key in ['payment_disclaimer', 'experience_notice', 'location_notice']) if (jobTextR85(job, key, '').isNotEmpty) Text(jobTextR85(job, key, '')),
          if (job['engine_verified'] != true && job['provider_status_verified'] != true) const Text('Independent re-verification pending. Check current eligibility and pay at the source.'),
          if (job['skill_evidence'] is List && (job['skill_evidence'] as List).isNotEmpty) ...[const Text('Skills identified from listing evidence'), Wrap(spacing: 6, runSpacing: 6, children: [for (final skill in vacancySkills046d(job['skill_evidence'], '').take(20)) CareerTagR85(label: '${skill.skill} · ${skill.level}', icon: Icons.check_circle_outline)])],
          if (job['recommendation_reasons'] is List) Text((job['recommendation_reasons'] as List).whereType<String>().join(' • ')),
          if (job['match_checks'] is List) Text((job['match_checks'] as List).whereType<String>().join(' • ')),
        ]),
        StudyPanelM08(title: 'About the role', icon: Icons.description_outlined, children: [Text(jobTextR85(job, 'description', 'A full description is not available in Campus Walk. Read the original vacancy on the application page.'), style: theme.textTheme.bodyMedium?.copyWith(height: 1.55)), if (uri != null) SelectableText(uri.toString(), style: theme.textTheme.bodySmall)]),
        StudyPanelM08(title: 'Your application', icon: Icons.bookmark_border, children: [
          OutlinedButton.icon(onPressed: !_savedKnown || savingJob || _checking ? null : _toggleSaved, icon: Icon(saved && _savedKnown ? Icons.bookmark : Icons.bookmark_border), label: Text(savingJob ? 'Updating…' : !_savedKnown ? 'Saved status unconfirmed' : saved ? 'Remove saved job' : 'Save job')),
          PopupMenuButton<String>(enabled: !tracking && _trackingKnown && !_checking, onSelected: _setApplication,
            itemBuilder: (_) => applicationStages.map((stage) => PopupMenuItem(value: stage, child: Text(stage))).toList(), child: ListTile(contentPadding: EdgeInsets.zero, leading: const Icon(Icons.assignment_outlined), title: Text('Application: ${_trackingKnown ? applicationStatus ?? 'not tracked' : 'status unconfirmed'}'), subtitle: const Text('Private progress only; does not submit an application.'), trailing: const Icon(Icons.expand_more))),
          OutlinedButton.icon(onPressed: () { if (allowed) Navigator.push(context, MaterialPageRoute(builder: (_) => ApplicationReadiness046(job: job))); }, icon: const Icon(Icons.checklist), label: const Text('Application readiness & tracker')),
          OutlinedButton.icon(onPressed: () { if (allowed) Navigator.push(context, MaterialPageRoute(builder: (_) => CampusCvBuilder(job: job))); }, icon: const Icon(Icons.description_outlined), label: const Text('Create CV for this job')),
        ]),
        const StudyNoticeM08(message: 'Never pay a recruitment fee. Verify the employer and its current requirements before sharing personal information.'),
        OutlinedButton.icon(onPressed: reported || _reporting ? null : _report, icon: const Icon(Icons.flag_outlined), label: Text(reported ? 'Reported for review' : _reporting ? 'Sending report…' : 'Report closed or suspicious job')),
      ]));
  }
  Widget _fact(String label, String value) => Padding(padding: const EdgeInsets.symmetric(vertical: 3), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(label, style: Theme.of(context).textTheme.labelMedium), const SizedBox(height: 3), Text(value, style: Theme.of(context).textTheme.bodyLarge)]));
}

class CampusCvBuilder extends StatefulWidget {
  const CampusCvBuilder({super.key, required this.job});
  final Map<String,dynamic> job;
  @override State<CampusCvBuilder> createState() => _CampusCvBuilderState();
}

class _CampusCvBuilderState extends State<CampusCvBuilder> {
  final name = TextEditingController();
  final email = TextEditingController();
  final phone = TextEditingController();
  final education = TextEditingController();
  final skills = TextEditingController();
  final projects = TextEditingController();
  final experience = TextEditingController();
  final _owner = AuthApi.account?['id'];
  final _epoch = AuthApi.sessionGeneration;
  bool get allowed => _owner != null && _owner == AuthApi.account?['id'] && _epoch == AuthApi.sessionGeneration && AuthApi.canOpenCvOnline;
  bool allowProfile = false;
  bool saving = false;
  @override void dispose() { for (final c in [name,email,phone,education,skills,projects,experience]) { c.dispose(); } super.dispose(); }

  Future<void> _fill() async {
    if (!allowProfile || !allowed) return;
    final account = AuthApi.account ?? {};
    name.text = (account['full_name'] ?? account['name'] ?? '').toString();
    email.text = (account['email'] ?? '').toString();
    final profile = account['profile'];
    if (profile is Map) {
      education.text = '${profile['department'] ?? ''}, ${profile['level'] ?? ''}';
    }
  }

  Future<void> _export() async {
    if (!allowed) return;
    if (name.text.trim().isEmpty || email.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Name and email are required.'))); return;
    }
    setState(() => saving = true);
    try {
      if ([name, email, phone, education, skills, projects, experience].any((c) => c.text.trim().length > 400) || [name, email, phone, education, skills, projects, experience].fold<int>(0, (n,c) => n + c.text.trim().length) > 1300) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text("Shorten your CV content to fit one page.")));
        return;
      }
      final doc = pw.Document();
      pw.Widget section(String title, String value) => pw.Column(crossAxisAlignment: pw.CrossAxisAlignment.start,
        children: [pw.SizedBox(height: 12), pw.Text(title, style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 12)),
          pw.SizedBox(height: 3), pw.Text(value)]);
      doc.addPage(pw.Page(pageFormat: PdfPageFormat.a4, margin: const pw.EdgeInsets.all(36),
        build: (_) => pw.Column(crossAxisAlignment: pw.CrossAxisAlignment.start, children: [pw.Text(name.text.trim(), style: pw.TextStyle(fontSize: 20, fontWeight: pw.FontWeight.bold)),
          pw.Text('${email.text.trim()} | ${phone.text.trim()}'),
          section('TARGET ROLE', (widget.job['title'] ?? '').toString()),
          if (education.text.trim().isNotEmpty) section('EDUCATION', education.text.trim()),
          if (skills.text.trim().isNotEmpty) section('SKILLS', skills.text.trim()),
          if (projects.text.trim().isNotEmpty) section('PROJECTS & COURSEWORK', projects.text.trim()),
          if (experience.text.trim().isNotEmpty) section('EXPERIENCE', experience.text.trim()),
        ])));
      final bytes = await doc.save();
      if (!mounted || !allowed) return;
      await AcademicQuotaM24.use('cv_export');
      if (!mounted || !allowed) return;
      await Navigator.push(context, MaterialPageRoute(builder: (_) => Scaffold(appBar: AppBar(title: const Text('CV preview')), body: PdfPreview(build: (_) async => bytes, canChangePageFormat: false, canChangeOrientation: false, allowPrinting: false, allowSharing: true, pdfFileName: 'CampusWalk_CV.pdf'))));
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('CV preview closed.')));
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Could not generate CV. Please try again.')));
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  @override Widget build(BuildContext context) => Scaffold(appBar: AppBar(title: const Text('Quick CV Builder'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Quick CV Builder", steps: ["Enter relevant experience, education and skills.", "Review any profile details you choose to autofill.", "Preview and share the exported CV PDF."])))),
    body: ListView(padding: const EdgeInsets.all(18), children: [
const StudyHeroM08(title:'Make your application personal',subtitle:'Tailor a truthful CV to the skills and requirements of this role.',icon:Icons.description_outlined,eyebrow:'CAREER CV'),const SizedBox(height:12),
      Text('Tailoring for: ${widget.job['title'] ?? ''}'),
      const Text('Include only information that is true. No experience? Emphasize actual coursework and projects.'),
      SwitchListTile(title: const Text('Allow academic profile auto-fill'), value: allowProfile,
        onChanged: (yes) { setState(() => allowProfile = yes); if (yes) _fill(); }),
      for (final pair in <(String, TextEditingController)>[
        ('Full name', name), ('Email', email), ('Phone', phone), ('Education', education),
        ('Genuine skills', skills), ('Projects and coursework', projects), ('Experience (optional)', experience),
      ]) Padding(padding: const EdgeInsets.only(top: 10), child: TextField(
        controller: pair.$2, maxLines: pair.$1.contains('Projects') || pair.$1.contains('Experience') ? 3 : 1,
        decoration: InputDecoration(labelText: pair.$1, border: const OutlineInputBorder()))),
      const SizedBox(height: 18),
      FilledButton.icon(onPressed: saving ? null : _export, icon: const Icon(Icons.picture_as_pdf_outlined),
        label: Text(saving ? 'Preparing...' : 'Preview and share CV PDF')),
    ]));
}
