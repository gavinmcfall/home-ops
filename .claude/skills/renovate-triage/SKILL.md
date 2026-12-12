---
name: renovate-triage
description: Triage, review and merge the open Renovate PRs in home-ops. Use when Gavin asks to review, triage, clear, merge or "do a round of" Renovate PRs, asks what is safe to merge, or the Renovate backlog needs working through. Sorts PRs into piles by blast radius, reads changelogs against our manifests, and merges in gated batches with Gavin's go per pile.
zones: { knowledge: 35, process: 40, constraint: 20, wisdom: 5 }
audience: { human: 20, agent: 80 }
purpose: { low-agency-process: 65, reference: 35 }
---

# renovate-triage

Merging a Renovate PR in this repo is a production deploy: Flux applies it within minutes. Renovate's labels describe the semver distance, not what the change restarts or migrates. This skill sorts the backlog by **blast radius**, reads what needs reading, and merges in small batches with the cluster gate between them.

The idea to hold on to: **the version bump is often the smallest part of the change.** A patch to an operator chart can roll every database; a digest PR can hide a major.

## Hard rules

- **Gavin's go per pile.** Report the piles, then wait. A yes for one pile is not a yes for the next. Triage and changelog reading need no permission; merging does.
- **Gate before the first merge and between batches.** `bash scripts/cluster-gate.sh` must print `VERDICT: ALL-PASS`. Never start a round on an unhealthy cluster.
- **CI green or no merge.** `Flate - Success` must pass on the PR.
- **Merge-alone means alone.** One PR, verify the app with evidence, gate, then the next.
- **Never in any batch:** `cloudnative-pg` chart (concept `CnpgBumpRollsPostgresAndDriftsSuperuser`), `ghcr.io/siderolabs/installer` (merging starts a tuppr Talos rollout), the rook-ceph group. Rook-Ceph and Talos work must never overlap.
- **A major is HOLD until read.** If `docs/upgrades/` has a plan for it, the plan governs, not this skill.
- **Do not close a Renovate PR by hand to "tidy up".** Renovate treats a closed PR as "ignore this version". Let Renovate close superseded ones itself; close by hand only when Gavin decides to skip that version.
- **Config changes go in their own fix PR on main**, never pushed onto a Renovate branch.
- Commit and working-tree rules from the global CLAUDE.md apply (other sessions may have unstaged changes here: `git fetch && git merge --ff-only origin/main`, not `git pull`).

## Procedure

Turn these steps into the task list. Order matters.

### 1. Preconditions

- Gate is ALL-PASS (or only fails on a backup mid-run; see Backup windows).
- Read `docs/upgrades/README.md` (what is deliberately deferred) and the `packageRules` in `.renovaterc.json5` (holds and why).
- Read `references/traps.md`. It is the memory of previous rounds.

### 2. List

```bash
gh pr list --state open --author "app/nerdz-bot" --limit 200 \
  --json number,title,labels,mergeable,files \
  --jq '.[] | [.number, (.labels|map(.name)|join(",")), .mergeable, (.files|map(.path)|join(" ")), .title] | @tsv'
```

Also list non-Renovate open PRs separately. They are Gavin's or another session's; report them, never merge them as part of a round.

`.renovate/autoMerge.json5` automerges some things (home-operations digests, kube-prometheus-stack minor/patch, GitHub Actions). If one of those is still open, something stopped it: find out what before touching it.

### 3. Sort into piles

Classify by what the change does to the running cluster, using the files it touches, not the label.

| Pile | What belongs | Treatment |
|---|---|---|
| **SAFE** | Digest bumps of a versioned tag; patch bumps of leaf apps with no database and nothing depending on them | Batch |
| **NEEDS-READING** | Every minor; any patch on a `0.x` version; any app with a database or migrations; charts; digest bumps of `latest`/unversioned tags; anything where label and title disagree | Read changelog (step 4), then re-sort |
| **MERGE-ALONE** | Operators, CRDs and platform (flux, cilium, envoy-gateway, external-secrets, cert-manager, dragonfly, kube-prometheus-stack, cni-plugins, app-template chart); auth (pocket-id, oauth2-proxy); ingress (cloudflared); anything with a one-way migration; anything many apps depend on | One at a time, evidence after each |
| **NEEDS-FIX-FIRST** | The new version breaks on our current config | Fix PR on main, merge it, `gh pr update-branch <n>` on the Renovate PR, then re-sort |
| **HOLD** | Majors not yet read; upstream prereleases; anything with a plan in `docs/upgrades/`; Talos installer; anything Gavin must decide or prepare (set a password, accept a licence, take a backup) | Report with the reason and what would unblock it |

When unsure between two piles, pick the more cautious one.

### 4. Read the NEEDS-READING pile

Fan out read-only subagents (several PRs each, grouped by namespace). Each PR gets the same questions:

1. Read every release note between the current and target version, not only the target's.
2. Read **our** manifest for the app (`kubernetes/apps/<ns>/<app>/`). Does anything changed, renamed, defaulted or removed touch an env var, flag, value, port or mount we actually set?
3. Is the target a prerelease on GitHub? Renovate's docker datasource cannot see that flag.
4. Does it migrate a database? One-way? Where does the state live (CNPG vs config PVC)?
5. Does the bump take effect at all (is the image pinned by digest elsewhere in the HelmRelease)?
6. What restarts, and does anything else depend on it?

Each agent returns per PR: pile, one-line reason, evidence (release-note link or manifest path:line). Spot-check every HOLD and NEEDS-FIX-FIRST verdict against the manifest yourself before reporting it; agents return wrong verdicts in the same confident voice as right ones.

### 5. Report and wait

One short message: counts per pile, PR numbers with a one-line reason each, decisions that are Gavin's listed separately, and your recommended first pile. Times in his local time, not UTC. Then stop for his go.

### 6. Merge the SAFE pile in batches

```bash
bash .claude/skills/renovate-triage/scripts/gated-batch.sh 3348 3323 3315
```

`gated-batch.sh` runs `merge-batch.sh`, waits for Flux, then retries the gate until it passes or gives up (exit 3). `merge-batch.sh` merges sequentially (squash), waits out GitHub's `UNKNOWN` mergeability after each merge, and stops at the first PR that is conflicting or not green; `--dry-run` shows what it would do.

- Batch size: five has worked (25 PRs in five batches, every gate passing within three tries).
- Order the pile so PRs with no runtime effect go first and anything that restarts something a person may be using goes last.
- After each batch:
  - ALL-PASS → next batch. A pass on the first try can mean Flux has not applied the merge yet; after the first batch confirm one new image is actually running before trusting the rhythm.
  - Exit 3 → check `references/traps.md` "Gate noise" first. If it is not listed noise, **stop merging**, find which PR in the batch did it, and tell Gavin. Fix forward or `git revert` in a PR; do not carry on with the batch.
- A PR with no CI checks at all (for example one touching only `requirements.txt`) stops `merge-batch.sh`. Confirm it has no cluster effect, then merge it by hand with `gh pr merge <n> --squash`.
- After the pile: confirm the new versions are running, and compare firing alerts with before. Note each alert's start time; one that predates the round is not yours.
- A PR that went `CONFLICTING` is skipped, not forced: Renovate rebases it on its next run (or apply the `renovate/force-rebase` label).

### 7. Merge-alone PRs

One at a time, each with Gavin's go (a single yes can cover a named list). For each:

1. Do the prep the reading turned up (CNPG backup, copy a SQLite file, a setting Gavin must change first).
2. Ask before restarting something in use (a Plex stream, a Tdarr transcode in progress).
3. Merge, watch the rollout.
4. Verify with evidence specific to that app: running the new version, migrations finished in the log, the endpoint answers, dependants reconnected. "Pod is Running" is not evidence.
5. Gate ALL-PASS before the next one.

### 8. Close out

- Recount open PRs; report merged / still open / held and why.
- Anything found but not fixed goes in the report as its own list.
- Update `.claude/session-journal.md`.
- **Add what this round taught to `references/traps.md`**: new traps, new gate noise, a pile rule that was wrong. That file is how the next round gets cheaper.
- A hold that needs more than a small fix gets a plan in `docs/upgrades/` (see its README), not a note here.

## Backup windows

The gate fails while a VolSync mover is running. Schedules are UTC cron in `kubernetes/components/volsync/*/replicationsource.yaml`; read them rather than trusting memory, and convert to Gavin's local time when talking to him.

- A few apps back up hourly, in the first ten minutes or so of the hour; most NFS backups run every six hours; the B2 batch runs once a day in the 00:00 UTC hour; Kopia maintenance in the 04:00 UTC hour.
- During a window either wait, or use `--allow-backups` **and** only merge PRs that do not restart a pod whose volume is being backed up.

## Not covered

- Talos, Kubernetes, Rook-Ceph and other platform upgrades → `docs/upgrades/` plans and `k8s-operator`.
- Writing the fix manifests themselves → `home-ops-deployer`.
- Postgres superuser drift after a CNPG roll → `powercut-recovery`.
- Changing Renovate's own config (groups, automerge, holds) except adding a hold that a round proved necessary.
