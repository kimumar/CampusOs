# Campus Walk M06 — live discovery sources (004)

Three public employer Greenhouse board tokens are configured for **discovery only**: Moniepoint (`moniepoint`), Canonical (`canonical`), and Nysonian (`nysonian`). Their career boards were observed via public pages on 21 November 2026, but a direct scheduled API poll has **not** yet executed here. The boards may change or reject requests.

A source with `approved_for_discovery: true` is polled once weekly to produce a **private review artifact**. `approved_for_reuse: false` means collector strips job description and exposes only minimal private review metadata and employer's link. Public API availability does **not** imply permission to redistribute employer content within a paid Premium app. Do not set `approved_for_reuse` true without documented source permission or legal review.

## Before a vacancy reaches students

A reviewer must confirm the vacancy is paid, still open, beginner/undergraduate eligible, and accepts applicants from Nigeria or the selected Nigerian state; check application URL and compensation evidence. The existing importer creates unpublished candidates only, not student-facing jobs. This is intentional.

## Weekly operation

GitHub Actions uploads private `candidates.json` as a 14-day review artifact. On `main`, the workflow can execute weekly after committed/pushed and GitHub Actions enabled; it does not run from a local-only feature branch. There is **no automatic production DB import or publication**. To review on an isolated local backend, import using `python manage.py gigs_import_candidates candidates.json` after verifying the artifact.

## Coverage gaps

Three boards do not constitute statewide or cross-discipline coverage. Canonical's current jobs include senior-only roles that must not be shown to undergraduates. Expand approved sources deliberately to Nigerian health, agriculture, education, science, and NGO employer feeds; don't pretend these are included.
