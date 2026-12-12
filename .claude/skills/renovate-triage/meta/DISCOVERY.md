# Discovery

Working notes behind the skill. Messy on purpose; the skill is the selective version.

## Sources

- `.claude/session-journal.md`, the entries for the mid-November sweep (about 70 Renovate PRs merged in one day after a platform soak). This is where the pile names, the batch-and-gate rhythm, the per-PR findings and the gate noise come from.
- `scripts/cluster-gate.sh` — the gate, its flags (`--allow-backups`, `--allow-noout`) and its verdict line.
- `.renovaterc.json5` and `.renovate/autoMerge.json5` — holds with their reasons, and what automerges.
- `docs/upgrades/README.md` — the "version bump is the smallest part of the change" framing and the deferred plans.
- `.repoql/concepts/rule/` — the cloudnative-pg merge-alone rule and the Flux `${VAR}` rule.
- Live `gh pr list` at authoring time: 74 open Renovate PRs, author `app/nerdz-bot`, labels `type/{digest,patch,minor,major}` and `renovate/{container,helm,…}`. CI check that matters: `Flate - Success`.

## What the earlier round did that worked

- Platform soak verdict first, Renovate second.
- Three first-pass piles (safe / needs-reading / hold); reading the middle pile with four read-only agents split it further into safe, merge-alone and hold-needs-fix.
- Gavin gave a separate go for each pile, and for each decision PR.
- Fix PR on main first, then `gh pr update-branch` on the Renovate PR.
- A throwaway `merge-batch.sh` in a session scratchpad. It was not kept, so the skill carries a rewritten one.

## Not known

- The batch size used in November was not recorded. The skill says "about five" and marks it unmeasured.
- The old script's exact behaviour beyond "waits out UNKNOWN mergeability" is not recorded.
- Whether stale-green CI on a Renovate PR (green against an older main) has ever let a bad merge through. The script trusts the PR's checks as they stand.

## Zone assessment

Knowledge 35, Process 40, Constraint 20, Wisdom 5. Order is load-bearing (gate → list → sort → read → go → batch → gate), the traps are facts that cannot be derived, and a handful of rules are absolute. The one piece of wisdom is the blast-radius framing.
