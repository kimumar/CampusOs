import 'screens/student_hub_r249.dart';
import 'services/subscription055i.dart';
import 'services/study_draft_storage.dart';
import 'package:flutter/material.dart';

import 'core/app_theme.dart';
import 'core/image_memory_r108.dart';
import 'core/foreground_privacy056.dart';
import 'core/release_notice_r18.dart';
import 'screens/auth_screen.dart';
import 'screens/campus_network050.dart';
import 'screens/manual_backup051_screen.dart';
import 'services/auth_api.dart';
import 'services/session_recheck_r350.dart';
import 'services/academic_quota_m24.dart';
import 'services/play_recovery_r79.dart';
import 'screens/home_screen.dart';
import 'screens/profile_screen.dart';
import 'screens/campus_life_screen056.dart';
import 'screens/campus_career056.dart';
import 'screens/campus_ai_r161.dart';
import 'widgets/campus_tab_shell_r84.dart';
import 'services/course_storage.dart';
import 'services/lecture_storage.dart';
import 'services/profile_storage.dart';
import 'services/cloud_sync.dart';
import 'services/check_in_storage.dart';
import 'services/study_mission_storage.dart';
import 'services/academic_notifications.dart';
import 'services/academic_recovery_m08.dart';
import 'screens/restricted_campus_home.dart';
import 'dart:async';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  CampusImageMemoryR108.instance.start();

  try {
    await CourseStorage.initialize();
    await LectureStorage.initialize();
    await ProfileStorage.initialize();
    await StudyMissionStorage.initialize();
    await CheckInStorage.initialize();
    await StudyDraftStorage.initialize();
    await AcademicNotifications.initialize();
  } catch (_) {
    debugPrint('Campus Walk storage initialization failed.');

    runApp(
      const MaterialApp(
        debugShowCheckedModeBanner: false,
        home: Scaffold(
          body: SafeArea(
            child: Center(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.storage_rounded,
                      size: 52,
                      color: Colors.deepPurple,
                    ),
                    SizedBox(height: 18),
                    Text(
                      'Campus Walk could not open local storage.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    SizedBox(height: 12),
                    Text(
                      'Please restart the app. Your stored records '
                      'have not been intentionally cleared.',
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
    return;
  }

  runApp(const CampusOSApp());
}

enum CampusAppearance {
  system,
  light,
  dark,
  nightComfort,
}

class CampusOSApp extends StatefulWidget {
  const CampusOSApp({super.key});

  @override
  State<CampusOSApp> createState() => _CampusOSAppState();
}

class _CampusOSAppState extends State<CampusOSApp> {
  final GlobalKey<NavigatorState> _navigatorKey = GlobalKey<NavigatorState>();
  CampusAppearance _appearance = CampusAppearance.system;
  bool _ready = false;
  bool _authenticated = false;
  bool _loggingOut = false;
  @override void initState() {
    super.initState();
    PlayRecoveryR79.instance.start();
    AuthApi.sessionEnded.addListener(_sessionEnded);
    AuthApi.restore().then((ok) {
      if (ok) CloudSync.start();
      if(mounted) setState(() { _ready=true; _authenticated=ok; });
    }).catchError((Object _) {
      if(mounted) setState(() { _ready=true; _authenticated=false; });
    });
  }
  void _sessionEnded() {
    if (!mounted || !_authenticated || _loggingOut) return;
    CloudSync.stop();
    unawaited(AcademicNotifications.cancel().catchError((Object _) {}));
    unawaited(AcademicNotifications.clearHistory().catchError((Object _) {}));
    _navigatorKey.currentState?.popUntil((route) => route.isFirst);
    setState(() => _authenticated = false);
  }
  @override void dispose() {
    PlayRecoveryR79.instance.stop();
    AuthApi.sessionEnded.removeListener(_sessionEnded);
    super.dispose();
  }
  Future<void> _logout() async {
    if (_loggingOut) return;
    setState(()=>_loggingOut = true);
    AuthApi.beginSignOut();
    try {
      _navigatorKey.currentState?.popUntil((route) => route.isFirst);
      CloudSync.stop();
      try { await AcademicNotifications.cancel(); await AcademicNotifications.clearHistory(); }
      finally { await AuthApi.logout(); }
    } finally {
      if(mounted) {
        setState(() { _authenticated=false;_loggingOut=false; });
      } else {
        _loggingOut=false;
      }
    }
  }
  Future<void> _enter() async {
    CloudSync.start();
    if(mounted) setState(() => _authenticated=true);
  }

  void _changeAppearance(CampusAppearance appearance) {
    setState(() {
      _appearance = appearance;
    });
  }

  @override
  Widget build(BuildContext context) {
    ThemeData selectedTheme;
    ThemeMode selectedMode;

    switch (_appearance) {
      case CampusAppearance.system:
        selectedTheme = CampusTheme.light;
        selectedMode = ThemeMode.system;
        break;
      case CampusAppearance.light:
        selectedTheme = CampusTheme.light;
        selectedMode = ThemeMode.light;
        break;
      case CampusAppearance.dark:
        selectedTheme = CampusTheme.dark;
        selectedMode = ThemeMode.dark;
        break;
      case CampusAppearance.nightComfort:
        selectedTheme = CampusTheme.nightComfort;
        selectedMode = ThemeMode.dark;
        break;
    }

    return MaterialApp(
      navigatorKey: _navigatorKey,
      builder: (context, child) => ForegroundPrivacy056(
        authenticated: _authenticated, sessionGeneration: AuthApi.sessionGeneration,
        requiresUnlock: () async {
          try { await AuthApi.loadMe(); } catch (_) { /* Existing verified offline fallback or restricted gate. */ }
          return AuthApi.requiresForegroundUnlock();
        },
        verifyUnlock: AuthApi.verifyForegroundUnlock, signOut: _logout,
        child: CampusTheme.backdrop(context, ReleaseNotice(child: child ?? const SizedBox.shrink())),
      ),
      title: 'Campus Walk',
      debugShowCheckedModeBanner: false,
      theme: selectedTheme,
      darkTheme: _appearance == CampusAppearance.system
          ? CampusTheme.dark
          : selectedTheme,
      themeMode: selectedMode,
      home: !_ready || _loggingOut ? Scaffold(body:Center(child:Column(mainAxisSize:MainAxisSize.min,children:[Image.asset('assets/branding/campusos_icon_transparent.png',cacheWidth:360,height:120),SizedBox(height:16),Text('Campus Walk',style:TextStyle(fontSize:26,fontWeight:FontWeight.bold)),SizedBox(height:20),CircularProgressIndicator()])))
          : !_authenticated ? AuthScreen(onAuthenticated:_enter)
          : CampusAccessGate(appearance:_appearance,onAppearanceChanged:_changeAppearance,onLogout:_logout),
    );
  }
}
class CampusAccessGate extends StatefulWidget {
  const CampusAccessGate({super.key,required this.appearance,required this.onAppearanceChanged,required this.onLogout});
  final CampusAppearance appearance;
  final ValueChanged<CampusAppearance> onAppearanceChanged;
  final Future<void> Function() onLogout;
  @override State<CampusAccessGate> createState()=>_CampusAccessGateState();
}
class _CampusAccessGateState extends State<CampusAccessGate> with WidgetsBindingObserver {
  bool checking=true; String error='';
  bool _checkingNow=false;
  bool _previousAccess=false, _previousOnline=false, _previousPaid=false, _previousIntelligence=false, _previousUnlimited=false;
  void _closeRevokedRoutes() {
    final access=AuthApi.hasUsableAccess, online=AuthApi.onlineSessionVerified, paid=AuthApi.canOpenPaidOnline, intelligence=AuthApi.hasAcademicIntelligence, unlimited=AuthApi.hasUnlimitedAcademicUsage;
    if((_previousAccess && !access) || (_previousOnline && !online) || (_previousPaid && !paid) || (_previousIntelligence && !intelligence) || (_previousUnlimited && !unlimited)) {
      Navigator.of(context).popUntil((route)=>route.isFirst);
      if(!access)AcademicNotifications.cancel();
    }
    final fingerprint=AuthApi.remoteAccessFingerprint;
    if (_accessFingerprint!=null && _accessFingerprint!=fingerprint) {
      Navigator.of(context).popUntil((route)=>route.isFirst);
      unawaited(AcademicNotifications.reschedule().catchError((Object _) {}));
    }
    _accessFingerprint=fingerprint;
    _armDisplayBoundary();
    _previousAccess=access; _previousOnline=online; _previousPaid=paid; _previousIntelligence=intelligence; _previousUnlimited=unlimited;
  }
  final Stopwatch _lastCheck=Stopwatch();
  final Stopwatch _recheckClock=Stopwatch()..start();
  final SessionRecheckR350 _recheckPolicy=SessionRecheckR350();
  bool get _foreground=>WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed;
  Timer? _expiryTicker, _displayBoundary;
  void _armDisplayBoundary(){
    _displayBoundary?.cancel();
    final delay=AuthApi.nextDisplayBoundary;
    if(delay!=null) {
      _displayBoundary=Timer(delay+const Duration(milliseconds:50),(){
      if(!mounted)return;
      AuthApi.remotePolicyChanges.value++;
      _policyChanged();
    });
    }
  }
  String? _remoteRevision;
  String? _accessFingerprint;
  bool _remoteChecking=false;
  Future<void> _checkRemoteRevision() async {
    if(_remoteChecking||!mounted||_checkingNow||!_recheckPolicy.probeDue(_recheckClock.elapsedMilliseconds,foreground:_foreground))return;
    _remoteChecking=true;
    _recheckPolicy.probeStarted(_recheckClock.elapsedMilliseconds);
    final epoch=AuthApi.sessionGeneration;
    try{
      final state=await AuthApi.releaseStatus();
      final token=state['sync_revision'];
      if(token is! String||token.isEmpty){_recheckPolicy.probeFailed(_recheckClock.elapsedMilliseconds);return;}
      _recheckPolicy.probeSucceeded(_recheckClock.elapsedMilliseconds);
      if(!mounted||AuthApi.sessionGeneration!=epoch||_checkingNow||!_foreground)return;
      if(_recheckPolicy.shouldVerifyAfterProbe(_recheckClock.elapsedMilliseconds,foreground:_foreground,verified:AuthApi.onlineSessionVerified,changedRevision:_remoteRevision!=token)){
        await check(background:true);
        if(mounted&&AuthApi.sessionGeneration==epoch&&AuthApi.onlineSessionVerified)_remoteRevision=token;
      }
    }catch(_){_recheckPolicy.probeFailed(_recheckClock.elapsedMilliseconds);/* Existing access expiry and server enforcement remain authoritative. */}
    finally{_remoteChecking=false;}
  }
  void _policyChanged() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if(!mounted || checking || _checkingNow)return;
      _closeRevokedRoutes();
      setState(() {});
    });
    WidgetsBinding.instance.ensureVisualUpdate();
  }
  @override void initState(){
    super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.remotePolicyChanges.addListener(_policyChanged);check(alreadyVerified: AuthApi.onlineSessionVerified);
    _expiryTicker = Timer.periodic(const Duration(seconds: 30), (_) async {
      if (!mounted || checking || _checkingNow) return;
      try {await AuthApi.checkpointOfflineClock();} catch (_) {try {await AuthApi.suspendUnverifiedAccess();} catch (_) {/* In-memory access remains suspended. */}}
      if (!mounted || checking || _checkingNow) return;
      await _checkRemoteRevision();
      if(!mounted||checking||_checkingNow)return;
      if(_recheckPolicy.periodicVerificationDue(_lastCheck.elapsedMilliseconds,foreground:_foreground,verificationDue:AuthApi.onlineCheckDue)) {await check(background:true);if(!mounted)return;}
      final beforeFingerprint=_accessFingerprint;
      final changed=_previousAccess!=AuthApi.hasUsableAccess || _previousOnline!=AuthApi.onlineSessionVerified || _previousPaid!=AuthApi.canOpenPaidOnline || _previousIntelligence!=AuthApi.hasAcademicIntelligence || _previousUnlimited!=AuthApi.hasUnlimitedAcademicUsage;
      _closeRevokedRoutes();
      if(WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed) unawaited(AcademicRecoveryM08.tick());
      if(changed || beforeFingerprint!=_accessFingerprint) setState(() {});
    });
  }
  @override void dispose(){_expiryTicker?.cancel();_displayBoundary?.cancel();AuthApi.remotePolicyChanges.removeListener(_policyChanged);WidgetsBinding.instance.removeObserver(this);super.dispose();}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.resumed)check(background:true);}
  Future<void> check({bool background=false, bool alreadyVerified=false}) async {
    if(!mounted || _checkingNow)return;
    _checkingNow=true;_lastCheck..reset()..start();
    if (!background) {
      setState(() { checking = true; error = ''; });
    } else {
      error = '';
    }
    var transportFailure=false;
    try {if (!alreadyVerified) await AuthApi.loadMe();}
    on AuthSessionExpiredException {
      // An invalid server session is NOT a subscription-expiry signal.
      // Return to sign-in without deleting locally stored academic work.
      _checkingNow=false;
      if (mounted) await widget.onLogout();
      return;
    }
    catch(e){
      transportFailure=e is CampusAuthHttpException && e.status==0;
      if (e is! AuthSessionExpiredException && (e is! CampusAuthHttpException || Subscription055i.recoverableVerification(e.status))) {
        // AuthApi has already attempted a verified offline fallback. Preserve
        // the secure cache and keep local records open during transient outages.
        if (!AuthApi.hasUsableAccess) error=AuthApi.verificationMessage(e);
      } else {
        try {await AuthApi.suspendUnverifiedAccess();} catch (_) {/* In-memory access remains suspended. */}
        error=AuthApi.verificationMessage(e);
      }
    }
    _recheckPolicy.verificationFinished(_recheckClock.elapsedMilliseconds,verified:AuthApi.onlineSessionVerified,transportFailure:transportFailure);
    if(error.isEmpty && AuthApi.hasUsableAccess) {
      CloudSync.queueSync();
      AcademicNotifications.reschedule();
      if(AuthApi.onlineSessionVerified) {
        unawaited(PlayRecoveryR79.instance.recover());
        if(WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed)unawaited(AcademicQuotaM24.reconcileOnReconnect(reconnected:!_previousOnline).catchError((Object _){}));
      }
    }
    _checkingNow=false;
    if(mounted) {
      _closeRevokedRoutes();
      setState(()=>checking=false);
    }
  }
  @override Widget build(BuildContext context){
    if(checking)return const Scaffold(body:Center(child:CircularProgressIndicator()));
    if(AuthApi.account == null) return Scaffold(body:Center(child:FilledButton(onPressed:widget.onLogout,child:const Text('Sign in again'))));
    if(AuthApi.legalReviewRequired && AuthApi.onlineSessionVerified){
      return Scaffold(appBar:AppBar(title:const Text('Policy review required')),body:ListView(padding:const EdgeInsets.all(24),children:[const Text('Review the latest published Terms and Privacy Policy. Account rights and saved data remain protected.'),FilledButton(onPressed:()async{await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusFeedScreen(path:'policies/',title:'Published policies')));if(mounted)await check(background:true);},child:const Text('Review policies')),TextButton(onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const ManualBackup051Screen())),child:const Text('Export academic backup')),TextButton(onPressed:widget.onLogout,child:const Text('Sign out')),TextButton(onPressed:() => Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>RestrictedCampusHome(onRetry:check,onLogout:widget.onLogout))),child:const Text('Account and recovery options'))]));
    }
    if(error.isNotEmpty||!AuthApi.hasUsableAccess){
      return RestrictedCampusHome(onRetry:check,onLogout:widget.onLogout,verificationError:error);
    }
    return CampusTabShellR84(
      key: ValueKey((AuthApi.sessionGeneration, AuthApi.account?['id'], AuthApi.remoteAccessFingerprint,
        AuthApi.onlineSessionVerified, AuthApi.canOpenPaidOnline, AuthApi.hasAcademicIntelligence, AuthApi.hasUnlimitedAcademicUsage)),
      pageBuilder: (index, active) => switch (index) {
        0 => HomeScreen(active: active, appearance:widget.appearance,onAppearanceChanged:widget.onAppearanceChanged,onLogout:widget.onLogout),
        1 => CampusLifeScreen056(active: active),
        2 => StudentHubR249(active: active),
        3 => CampusCareer056(active: active),
        4 => CampusAiR161(active:active),
        5 => ProfileScreen(active: active, appearance:widget.appearance,onAppearanceChanged:widget.onAppearanceChanged,onLogout:widget.onLogout),
        _ => const SizedBox.shrink(),
      });
  }
}
