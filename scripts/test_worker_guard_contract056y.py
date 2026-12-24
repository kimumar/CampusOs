from pathlib import Path
import unittest
import json
import re
import importlib.util

ROOT = Path(__file__).resolve().parents[1]


class WorkerGuardScriptContracts(unittest.TestCase):
    def test_guard_is_scoped_and_cooperative(self):
        script = (ROOT / "scripts" / "CampusWalk-WorkerGuard056y.ps1").read_text(encoding="utf-8")
        for name in ("CampusWalk-CampusGigs-Daily", "CampusWalk-CampusGigs-Weekly", "CampusWalk-CWIC-Autopilot"):
            self.assertIn(name, script)
        self.assertIn("Disable-ScheduledTask", script)
        self.assertIn("Enable-ScheduledTask", script)
        self.assertIn("Start-ScheduledTask", script)
        self.assertNotIn("Stop-Process", script)
        self.assertNotIn("Stop-Computer", script)
        self.assertIn("maintenance.lock", script)
        self.assertIn("IgnoreNew", script)
        self.assertIn("WasRunning", script)
        self.assertIn("WasEnabled", script)

    def test_all_worker_runners_honor_maintenance_lock(self):
        for name in ("Run-CampusGigs-Daily.ps1", "Run-CampusGigs-Weekly.ps1", "Run-CampusWalk-Autopilot.ps1"):
            text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            self.assertIn("maintenance.lock", text)
            self.assertIn("exit 0", text)

    def test_collector_metadata_not_in_live_baseline(self):
        baseline_path = ROOT / "BASELINE_SOURCE_SHA256.json"
        historical = ROOT / "baseline/M08_HISTORICAL_SOURCE_SHA256.json"
        if historical.is_file():
            from incremental_baseline_r56 import baseline
            baseline(ROOT)
            baseline_path = historical
        manifest = json.loads(baseline_path.read_text(encoding="utf-8"))
        from verify_target05612 import validate_manifest
        validate_manifest(manifest)
        # Audited R11 corrected the old 923-file collector baseline to the exact R10 source.
        import hashlib
        self.assertEqual(len(manifest), 1188)
        self.assertEqual(hashlib.sha256(baseline_path.read_bytes()).hexdigest(),
                         "ada75ec08d9d135904b8145b44d702ad5dc39e1c9f2734dbad25db67e67955c6")
        self.assertNotIn("SHA256_MANIFEST.txt", manifest)
        self.assertNotIn("SOURCE_INFO.txt", manifest)
        for path in ("backend/manage.py", "mobile/pubspec.yaml", "scripts/Run-CampusGigs-Daily.ps1"):
            self.assertIn(path, manifest)

    def test_validation_does_not_pause_workers(self):
        script = (ROOT / "scripts/Install-CampusWalk-05611B.ps1").read_text(encoding="utf-8")
        self.assertNotIn("& $Guard -Action Pause", script)
        validation = script.split("if ($ValidateOnly) {", 1)[1].split("return", 1)[0]
        self.assertNotIn("-Action Resume", validation)
        unified = (ROOT / "scripts/Install-CampusWalk-M08-Unified.ps1").read_text()
        self.assertLess(unified.index("-ValidationReceiptPath $receiptPath"), unified.index("-Action Pause"))
        self.assertLess(script.index("Complete Flutter test suite"), script.index("    Apply-Patch $patchFiles"))
        self.assertIn("$baselineFailures", script)

    def test_empty_worker_process_result_is_array(self):
        script = (ROOT / "scripts/CampusWalk-WorkerGuard056y.ps1").read_text(encoding="utf-8")
        self.assertIn("$processes = @(Get-RunnerProcesses $row)", script)

    def test_sdk_discovery_keeps_full_paths_and_checks_required_tools(self):
        script = (ROOT / "scripts/Install-CampusWalk-05611B.ps1").read_text(encoding="utf-8")
        fn = script.split("function Find-AndroidTools {", 1)[1].split("function Find-ReferenceApk", 1)[0]
        self.assertNotIn("$sdkCandidates[0]", fn)
        for token in ("foreach ($candidate in $sdkCandidates)", "Resolve-Path -LiteralPath $candidate", "aapt.exe", r"lib\apksigner.jar", "[version]$_.Name", "$sdk = $resolved"):
            self.assertIn(token, fn)
        self.assertIn("$androidEnvironmentSnapshot.Keys", script)

    def test_scheduler_registered_arguments_match_exact_identity(self):
        script = (ROOT / "scripts/CampusWalk-WorkerGuard056y.ps1").read_text(encoding="utf-8")
        prefix = re.search(r"\$pattern = '\(\?i\)(.*?)' \+ \$escaped", script).group(1)
        path = r'C:\Users\user\Desktop\CampusOS\scripts\Run-CampusGigs-Daily.ps1'
        pattern = re.compile(prefix + re.escape(path) + r'"|' + re.escape(path) + r')\s*$', re.I)
        for args in (f'-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{path}"', f'-File "{path}"', f'-NoLogo -File "{path}"'):
            self.assertIsNotNone(pattern.fullmatch(args))
        self.assertIsNone(pattern.fullmatch(f'-NoProfile -File "{path}" -Other'))
        self.assertIsNone(pattern.fullmatch('-NoProfile -File "C:\\other.ps1"'))

    def test_all_installer_django_suites_select_isolated_runner(self):
        script = (ROOT / "scripts/Install-CampusWalk-05611B.ps1").read_text(encoding="utf-8")
        invocations = [line for line in script.splitlines() if "@('manage.py','test'," in line]
        self.assertEqual(len(invocations), 3)
        for line in invocations:
            self.assertIn("'--testrunner','config.isolated_test_runner05611b.InstallationTestRunner'", line)
            self.assertIn("'--parallel','1'", line)
        runner = (ROOT / "backend/config/isolated_test_runner05611b.py").read_text(encoding="utf-8")
        self.assertIn("connection.vendor != 'sqlite'", runner)
        self.assertIn("file:memorydb_default?mode=memory&cache=shared", runner)
        self.assertIn("with patch('accounts.worker_run056y.maintenance_lock_path'", runner)
        self.assertIn("with patch.dict(os.environ, {'CAMPUSOS_TEST_EMAIL_FALLBACK': '1'})", runner)
        self.assertIn("settings.EMAIL_BACKEND != 'django.core.mail.backends.locmem.EmailBackend'", runner)
        self.assertIn("os.environ.get('BREVO_API_KEY', '').strip()", runner)
        self.assertLess(runner.index("connection.vendor != 'sqlite'"), runner.index("with patch.dict(os.environ"))
        checkpoint = (ROOT / "backend/accounts/worker_run056y.py").read_text(encoding="utf-8")
        self.assertIn("lock.is_file()", checkpoint)
        self.assertIn("if stop_pending(run):raise WorkerStop", checkpoint)

    def test_test_environment_clears_live_flags_and_credentials(self):
        script = (ROOT / "scripts/Install-CampusWalk-05611B.ps1").read_text(encoding="utf-8")
        for token in ("$TestEnvironmentPattern", "Get-ChildItem Env:", "CW_REQUEST_PROOF_REQUIRED = '0'", "CW_SUBSCRIPTION_STRICT = '0'", "locmem.EmailBackend", "SetEnvironmentVariable($key, $null, 'Process')", "CW_MEDIA_ROOT", "CW_STATE_DIR"):
            self.assertIn(token, script)
        self.assertIn("Save-Environment\n    $testEnvironmentSaved = $true\n    Set-TestEnvironment", script)

    def test_resume_verifies_fresh_run_and_waits(self):
        script = (ROOT / "scripts/CampusWalk-WorkerGuard056y.ps1").read_text(encoding="utf-8")
        self.assertIn("$lastRuns[$prior.Key]", script)
        self.assertIn("AddSeconds(45)", script)
        self.assertIn("$info.LastRunTime -gt $lastRuns[$prior.Key]", script)
        self.assertIn("@('Running','Queued')", script)
        self.assertNotIn("$resumeBoundary", script)

    def test_guard_uses_atomic_owned_lock(self):
        script = (ROOT / "scripts/CampusWalk-WorkerGuard056y.ps1").read_text(encoding="utf-8")
        self.assertIn("[IO.FileMode]::CreateNew", script)
        self.assertIn("Write-MaintenanceLock 'installation' -CreateNew", script)
        self.assertIn("[string]$owner.state_file -ne $StatePath", script)

    def test_native_command_output_is_saved_and_exit_code_checked(self):
        script = (ROOT / "scripts/Install-CampusWalk-05611B.ps1").read_text(encoding="utf-8")
        function = script.split("function Invoke-Checked", 1)[1].split("function Save-Environment", 1)[0]
        for token in ("2>&1", "Tee-Object -FilePath $NativeLogPath -Append", "$code = $LASTEXITCODE", "EXIT CODE: $code", "if ($code -ne 0)", "$ErrorActionPreference = $previousPreference"):
            self.assertIn(token, function)
        self.assertIn("'CAMPUSOS_TEST_EMAIL_FALLBACK'", script)
        self.assertNotIn("$env:CAMPUSOS_TEST_EMAIL_FALLBACK =", script)

    def test_trust_integration_profile_matches_reviewed_synthetic_ci(self):
        spec = importlib.util.spec_from_file_location('ci_rules_contract', ROOT / 'backend/cwic/ci_rules056.py')
        rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rules)
        env = rules.synthetic_environment({'CW_CI_SYNTHETIC': '1', 'DJANGO_DEBUG': '1', 'DJANGO_SETTINGS_MODULE': 'config.settings'})
        script = (ROOT / 'scripts/Install-CampusWalk-05611B.ps1').read_text(encoding='utf-8')
        self.assertIn("$env:CW_TRUST_ENABLED = '" + env['CW_TRUST_ENABLED'] + "'", script)
        self.assertIn("$env:CW_TRUST_REQUIRED = '" + env['CW_TRUST_REQUIRED'] + "'", script)
        main = script.index("'Complete Django backend test suite'")
        enable = script.index("$env:CW_TRUST_ENABLED = '1'")
        preflight = script.index("'Trust integration startup route preflight'")
        integration = script.index("'CWIC and trust integration suites'")
        restore = script.index('finally { $env:CW_TRUST_ENABLED = $previousTestTrust }')
        self.assertTrue(main < enable < preflight < integration < restore)
        self.assertLess(restore, script.index("'Resolved Flutter lock verification'"))
        for module in ('integration_checks','integration052','integration053','integration054','integration055d','integration055e','integration055f','integration055g','integration055h'):
            self.assertIn("'cwic." + module + "'", script)

    def test_trust_route_probe_covers_security_routes_without_modifying_them(self):
        script = (ROOT / 'scripts/Install-CampusWalk-05611B.ps1').read_text(encoding='utf-8')
        probe = next(line for line in script.splitlines() if '$trustRouteProbe = ' in line).split('"', 1)[1].rsplit('"', 1)[0]
        import ast
        ast.parse(probe)
        for token in ('settings.CW_TRUST_ENABLED', 'not settings.CW_TRUST_REQUIRED', 'SessionAuthentication in api_settings.DEFAULT_AUTHENTICATION_CLASSES', "resolve('/api/v1/auth/trust/' + route)", "'device-retire/'", "'browser/google/callback/'", "'recovery/finish/'", "'refresh/'"):
            self.assertIn(token, probe)
        self.assertIn("@('manage.py','shell','-c',$trustRouteProbe)", script)


if __name__ == "__main__":
    unittest.main()
