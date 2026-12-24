# Campus Walk installation policy — mandatory

Every future Campus Walk integration, repair, upgrade, and release installer must invoke `CampusWalk-WorkerGuard056y.ps1`.

1. Validate package and target fingerprints before touching the project.
2. Run read-only prerequisites before opening a maintenance window; keep live workers paused during staging tests. Explicitly select the isolated Django test runner for all installer Django test invocations. Never delete or bypass the live maintenance lock.
3. Snapshot the exact Campus Walk worker tasks and live runtime.
4. Create `CampusWalk-LiveRuntime\maintenance.lock` before disabling schedules.
5. Pause only the verified Campus Gigs Daily, Campus Gigs Weekly, and CWIC Autopilot worker identities. Never stop unrelated processes or services.
6. Prefer cooperative database stop requests; if the runtime/database identity is not proven local, wait for the exact worker process/task to complete naturally. Abort safely on timeout.
7. Keep workers paused through source integration, migrations, tests, and APK build.
8. Back up source and local database before applying changes. Do not run migrations against a remote/live database without a separately approved migration plan.
9. On success, restore previously enabled schedules and restart only workers that were previously running. Previously disabled schedules remain disabled.
10. On failure, roll back and verify source/database state before resuming workers. If rollback is uncertain, retain the maintenance lock and leave workers paused.
11. Never use broad process termination, never start duplicate workers, and never ask the owner to type `finally` or manually clean up a failed installer.
12. A successful build is not production authorization; physical-device upgrade testing is mandatory.
