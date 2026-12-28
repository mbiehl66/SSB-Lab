# SSB-Lab development rules

## Commit accepted research and engineering decisions immediately

When the project owner accepts a new method, algorithm, filter sequence, parameter value, preset, or other engineering decision, capture it in GitHub during the same working session, before moving on to the next experiment. Do not wait for a separate request to update GitHub.

- Record the exact accepted settings (units, model/version, mode, dependencies and scope), the rationale, supporting measurements, limitations and reproducibility instructions under the relevant experiment directory. Preserve original source and result files where practicable. Inventory larger artifacts that cannot be transferred and explicitly report the omission.
- The entire application is an experimental research platform. The owner explicitly authorizes iterative changes to the working application and will provide practical feedback from live use. Implement promising and accepted methods and settings directly in the appropriate modular source files, including defaults where appropriate, without requiring separate approval or exhaustive production-readiness validation. Do not stop at a standalone prototype merely because broader validation remains outstanding.
- Preserve existing functionality: check affected interfaces, rebuild generated assets, add or update regression tests, and run available checks. Keep unrelated modules unchanged and preserve Contest-mode latency and digital-mode routing. If a known regression, missing dependency, incomplete integration, or credible risk of breaking another function prevents usable deployment, resolve it first or isolate the affected change behind an explicit experimental option or branch. Document the concrete blocker; do not use experimental status alone as a reason to defer integration.
- Record each change in GitHub with its rationale, exact parameters, affected modes, test results, outstanding limitations, and whether it is enabled in the working application. Keep changes reversible through focused commits and distinguish empirical findings from hypotheses. Owner feedback is part of the validation process; it supplements rather than replaces available regression checks.
- Use small, descriptive commits; push to the appropriate branch and verify the resulting remote commit. Report the commit link, changed modules, settings, test outcomes and whether the change is active, staged, or documentation only. Never claim a commit, upload, test or deployment succeeded without verification.
- Treat GitHub as the durable project record. If access or transfer fails, report the precise blocker and preserve available work without claiming synchronization. Do not overwrite newer code or merge unrelated experimental branches simply to archive results.

## Cross-project research access

Maintain [docs/CROSS_PROJECT_INDEX.md](docs/CROSS_PROJECT_INDEX.md) on main in the same session whenever an experiment, dataset or accepted software decision is recorded. Add the exact branch/ref, report and result-table paths, metric/protocol, archive locations and checksums where available. Use explicit GitHub refs for retrieval; preserve large or restricted data in the private personal Library when appropriate and record limitations. Do not merge experimental branches or make the repository public simply to share results. Never claim receiving-project access or binary materialization without verifying it in that context.

## Project constraints

Prioritize speech intelligibility (WER/WRR and listening tests), not noise suppression alone. Preserve low latency in Contest mode. Keep receiver, suppression, VAD, output control and digital-mode modules separate. Document the distinction between offline experiments, synthetic regression tests and live application validation.

## Application distribution

The working application version is in `app/SSB_Speech_Lab_v4_2_0/VERSION`. Every application-source update on main must trigger an application-only release; keep generated worklets current, update the application CHANGELOG.md with the rationale, settings, tests and limitations, and verify the resulting GitHub Actions build/release when accessible. The version in VERSION is the intentional user-facing feature version; unique automatic build tags identify subsequent iterations. Do not package research datasets, untracked models or local environments. Do not report a release as available until its asset is verified.

The only manual application download is `tools/distribution/download/SSB_Speech_Lab_Manager.zip`. Rebuild it from the tracked Manager sources when they change and verify its checksum and `build_manager.py --check`. Rebuild the Linux and Windows installers in the same folder with `build_platform_managers.py --output tools/distribution/download`. Include the Manager ZIP and checksum in release assets. Keep app-only synchronized to the current application/distribution source; do not instruct app users to download the full repository or separately fetch inference weights.
