# SSB-Lab development rules

## Commit accepted research and engineering decisions immediately

When the project owner accepts a new method, algorithm, filter sequence, parameter value, preset, or other engineering decision, capture it in GitHub during the same working session, before moving on to the next experiment. Do not wait for a separate request to update GitHub.

- Record the exact accepted settings (units, model/version, mode, dependencies and scope), the rationale, supporting measurements, limitations and reproducibility instructions under the relevant experiment directory. Preserve original source and result files where practicable. Inventory larger artifacts that cannot be transferred and explicitly report the omission.
- Implement accepted production-ready changes in their owning modular source files, not solely in a generated worklet or documentation. Rebuild generated assets, add or update regression tests, run available checks and record their actual outcomes. Keep unrelated modules unchanged.
- Acceptance of an experimental method or candidate setting is not evidence of production readiness. When live integration, timing, intelligibility, or regression validation is outstanding, commit the candidate code/configuration and evidence with an explicit experimental status; keep it disabled or on a clearly named feature/experiment branch as appropriate. Do not silently promote provisional settings into defaults.
- Use small, descriptive commits; push to the appropriate branch and verify the resulting remote commit. Report the commit link, changed modules, settings, test outcomes and whether the change is active, staged, or documentation only. Never claim a commit, upload, test or deployment succeeded without verification.
- Treat GitHub as the durable project record. If access or transfer fails, report the precise blocker and preserve available work without claiming synchronization. Do not overwrite newer code or merge unrelated experimental branches simply to archive results.

## Project constraints

Prioritize speech intelligibility (WER/WRR and listening tests), not noise suppression alone. Preserve low latency in Contest mode. Keep receiver, suppression, VAD, output control and digital-mode modules separate. Document the distinction between offline experiments, synthetic regression tests and live application validation.
