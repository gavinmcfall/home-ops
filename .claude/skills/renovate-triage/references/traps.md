---
description: Traps and gate noise learned from past Renovate rounds in home-ops; read before classifying, extend after every round.
tags: [renovate, triage, traps, gate, lessons]
audience: { human: 20, agent: 80 }
purpose: { reference: 80, concepts: 20 }
---

# Renovate traps

Each entry is something a past round got burned by or narrowly caught. The PR number is the evidence. Add to this file at the end of every round; remove an entry only when its cause is gone.

## Labels and versions lie

| Trap | How it showed up | What to do |
|---|---|---|
| A digest PR on a `latest`/unversioned tag is a real code change | paperless-ai digest PR #3044 was 3.0.9 → 4.0.0, a major | Resolve both digests to a version tag. Pin `version@sha256:…` so future bumps are honest. Never SAFE |
| Docker tags carry no prerelease flag | n8n 2.48.4 (#2936) and 2.45.3 were GitHub prereleases; home-operations sonarr/radarr/prowlarr build the develop channel | Check the GitHub release for every app that has a "stable" channel. A prerelease is HOLD. For n8n a downgrade after start is not possible |
| `type/patch` on an operator says nothing about blast radius | cloudnative-pg patch rolled every Postgres and broke six apps | Concept `CnpgBumpRollsPostgresAndDriftsSuperuser`. Classify by what restarts |
| Label and title can disagree | PRs labelled `type/patch` whose title is `feat(...)` and whose version moves a minor | Trust the version numbers in the title; treat as NEEDS-READING |
| The bump may be a no-op | otel collector #2949: HelmRelease pinned `image.digest`, so the tag bump changed nothing at runtime | Read the HelmRelease for a separate digest pin before believing the PR does anything |
| Renovate may find only one of two references | cloudnative-pg Postgres image digest #2831 | Grep the repo for the old value; a half-moved pair is NEEDS-FIX-FIRST |
| A bump can jump past the platform | alpine/k8s #2990 proposed a kubectl three minors ahead of the apiserver; spegel 0.8.0 needed a newer Kubernetes and stalled its HelmRelease (#2825, reverted by #2828) | Check "requires Kubernetes ≥" and client/server skew. Add an `allowedVersions` hold with the reason and removal condition |
| Two tracks for one image | tdarr has both a minor and a major PR open for server and node | Server and node must move together; decide the track once, hold the rest |
| Each tdarr PR moves half the pair | #3011/#3012 move the server (and anime-english-default), #3306/#3307 move `tdarr_node`; none moves both | No single Renovate PR is mergeable. Write one fix PR moving all three image lines; a Renovate group for the two images would stop this |
| Renovate never raises immich-server | ghcr answers 429 while Renovate pages that repo's ~35k tags, so the server drops out of the immich monorepo group. #3410 moved machine learning to 3.4.3 while the server's critical exiftool RCE fix sat unmerged | Every immich PR is machine-learning only: move the server line by hand in a fix PR (digests read from ghcr), as #3446 did. Renovate then autocloses its PR |
| home-operations arr images build the develop channel | radarr 7.1.1, prowlarr 3.2.0 and lidarr 4.0.0 are all GitHub prereleases (#3399, #3326, #3335). Radarr has been on develop since #3223; prowlarr's current 3.1.0 is stable | Waiting does not bring a stable PR: the bake follows servarr-develop. Gavin decides the channel per app |
| Image labels can name the wrong source | Pelican's weekly rebuild of `v1.0.0` (#3381) is labelled `version=latest` and main's HEAD revision, but the run log checks out the tag | Read the publish workflow's run log for the ref it built, not the labels |

## PRs that are not independent

| Trap | How it showed up | What to do |
|---|---|---|
| Several PRs touch one HelmRelease and each restarts the pod | Home Assistant image, its code-server sidecar and its git init container had a PR each (#3295, #3329, #3314) | Treat as one unit; merge back to back so the app restarts as few times as possible |
| Two PRs must land together | Tdarr server and node; dragonfly operator image and its CRD URL (#3339, #3340); Intel device-plugin operator and GPU plugin (#3259, #3258) | Report and merge as a pair, never split across batches |
| One PR supersedes another | A chart major carrying the same app patch as the patch PR (loki #3341 vs #3255); a tag bump and a digest bump on the same line (#3314 vs #3269) | Merge the one that carries more; leave the other for Renovate to close |
| A skipped upstream version was the broken one | Intel device plugins 0.37.2 zeroed GPU allocatable; 0.37.3 is the fix | Reading every release between current and target is what finds this |
| Red CI that is not the PR's fault | `Flate - Test` fails the whole PR when any chart download hiccups, or when a chart index lags its release (rook-ceph #3334, shelfmark #3284) | Read the failed log; if another app's chart fetch failed, `gh pr update-branch <n>` and wait for green |
| Renovate raises PRs for retired apps | `home/development-container` is commented out of its kustomization but still gets bumps (#3328) | Harmless to merge; the real fix is removing the directory |

## New versions that broke on our config

These are examples of the kind of thing only reading the changelog *against our manifest* finds.

| App | What changed | Fix that unblocked it |
|---|---|---|
| ntfy ≥ 2.36 (#2924) | Refuses to start with login/reservation env vars set and no auth file | Dropped the env vars in a fix PR first |
| smartctl-exporter (#2955) | New temperature-limit series tripped an existing alert expression | Added `{temperature_type="current"}` to the rule first |
| shelfmark (#2983) | New default sweep deletes stale torrents | Set `STALE_TORRENT_HOURS: "0"` first |
| tautulli 2.19 (#3048) | Generates a random admin password if none is set | Gavin set a password first |
| loki chart ≥ 20 (#3016) | Rejects `defaultPodOptions` injected by a shared component | Removed the component from that kustomization first |
| app-template 4.6.2 (#3095) | Stricter schema: a route port given as a string | Made it an integer first |
| dragonfly-operator CRD bump | New CRD default `imagePullPolicy: Always` would roll the data pods | Set the old value explicitly |
| dragonfly 2.1 (#3014) | Licence change; must follow the operator bump, not precede it | Gavin's decision; operator PR first |
| recyclarr 9.2 (#3264) | A new migration needs a SQLite temp directory. With a read-only root and no `/tmp` it died with `SQLite Error 10: 'disk I/O error'` and Helm rolled back | emptyDir at `/tmp` (#3447), merged after the fact: it went out in the SAFE pile |
| sabnzbd 5.2.0 (#3400) | Refuses any request carrying `X-Forwarded-For` while `verify_xff_header = 0`. Ours is 0 (read from `sabnzbd.ini`) and Envoy adds the header | `SABNZBD__VERIFY_XFF_HEADER: "1"`; the home-operations entrypoint maps it. Sab is on the internal route, so LAN clients stay local |
| audiobookshelf 3.0 (#3441) | Crash-loops under `readOnlyRootFilesystem` (rewrites `/app/client-react/.next`, upstream #5876); removes the legacy user tokens three nerdz-reading tools use | Held: wait for upstream #5877 or copy `.next` into an emptyDir, and move the tools to API keys |
| cloudnative-pg chart 0.30 (#3344) | Operator 1.31 rolls every instance, and recovery no longer runs in the `full-recovery` Job the dalibo pgBackRest plugin hooks into | Held until the plugin supports 1.31 or a scratch restore on 1.31 works |
| bindery 1.57 (#3366) | Before it listens it runs `PRAGMA quick_check` (about 3 min on our 1.7 GB database), then writes a backup to `/config/backups` (71 s), then migrates. The liveness probe killed it about 20 s into the backup, twice, and Helm rolled back each time. No migration had been applied, so the old version restarted cleanly | Startup probe allowing 30 min plus HelmRelease `timeout: 30m` (#3451), then resume. Migrations 144–148 then took 0.2 s |

**The SAFE pile gets no spot-check, and that is how #3264 slipped through.** Before merging it, list the SAFE apps that run SQLite under `readOnlyRootFilesystem` with no `/tmp` mount and whose bump crosses a migration (concept `SqliteUnderReadOnlyRootNeedsTmp`). Each one is NEEDS-FIX-FIRST.

## State and rollback

- Arr apps, n8n, bookorbit and others keep state in CloudNative-PG, not their config PVC. A VolSync snapshot does not protect them. The protective artefact is a fresh CNPG backup.
- Every HelmRelease has `remediation.strategy: rollback`. After a one-way migration an automatic rollback starts the old binary on the new schema. For a one-way migration: back up first, consider suspending remediation, canary one instance where several exist.
- An app with SQLite on a volume that has no VolSync (bindery `/config` at the time) needs a hand copy of the database before a migrating bump. The pod is distroless: copy via `kubectl debug --target` and `/proc/1/root/`.
- Changing the image string restarts the pod even when the digest is identical (`latest@sha256:x` → `3.0.9@sha256:x`).
- **`flux suspend helmrelease` does not stop a Helm upgrade already running.** Its retry carries on, times out and rolls back, and the rollback replaces anything patched by hand meanwhile (bindery #3366: a startup probe patched live was rolled away mid-backup). To change a release that is mid-upgrade, merge the fix PR and resume; do not patch the Deployment.
- **Compare an app's probe budget with its last start before merging a migrating bump.** Last start = Ready `lastTransitionTime` minus `status.startTime`. Budget = liveness `initialDelaySeconds + periodSeconds × failureThreshold`, or the startup probe's `periodSeconds × failureThreshold` if there is one. bookorbit's last start used 1m55s of a 2m budget, so its 3.13 bump went out inside a fix PR that added a startup probe and a HelmRelease timeout (#3452). kavita has no probes, so nothing can kill it mid-migration.
- **Apps that copy their database before migrating**: bindery ≥ 1.57 (`/config/backups`, a full copy each time, 1.7 GB on ours) and qui ≥ 1.39 (`/config/qui-<date>.db`, 74 MB, half a second). Both add to PVC usage; neither cleans old copies up as far as we know.

## Gate noise

Failures that have been seen after a merge and were not faults. Wait and re-run before concluding anything; anything not on this list is real until proven otherwise.

| Symptom | Cause | Clears |
|---|---|---|
| Dozens of Flux kustomizations "dependency not ready" | Reconcile wave right after a merge to main (also after another session's push) | About a minute |
| suwayomi / jelu not ready | 60 s readiness delay | About 90 s |
| dev-box `1/2`, its HelmRelease not ready | Slow start after an image change (`strategy: Recreate`) | About two minutes |
| `home-ops-runner-runner-*` in `ContainerCreating` | Runner pod pulling a new image | Under a minute |
| `TargetDown` for `jetkvm-power` firing | Predates the rounds; not caused by merges | Not ours |
| `no volsync backup running` fails, `volsync-src-*` pods | Backup window | See Backup windows in SKILL.md |
| volsync mover stuck `Init:0/1` for minutes | The `jitter` init container | By itself |
| plex-exporter crash-looping | It exits whenever Plex restarts | `kubectl rollout restart` it |
| A few redis errors in app logs during a dragonfly roll | Master failover | Apps reconnect; confirm they did |
| `cnpg-superuser-probe`, `rom-ingest`, `tqm`, `truenas-capacity` pods `ContainerCreating` at :00 | Hourly CronJob wave | A minute or two |
| `InfoInhibitor` for `flux-system`, from `CPUThrottlingHigh` on the Flux controllers | A run of merges plus forced `flux reconcile` calls | Info level; drops by itself |
| An `envoy-network-*` pod `Terminating` for minutes after an envoy-gateway bump | Old proxy draining connections | About five minutes |
| `HEALTH_WARN 1 osds down`, objects degraded, right after a Rook bump | Rook restarts mgr, mds, rgw and then each OSD in turn | About three minutes for a patch; wait for HEALTH_OK |
| Rook operator log errors `failed to get OSD status` / `failed to reconcile` | All logged in the operator's first seconds after restart | Check the timestamp of the last one; none after startup means noise |
| Rook operator `ceph-bucket-notification ... failed to create or retrieve rgw admin ops user` for the influxdb3 and zot claims, and `ceph-fs-subvolumegroup-controller ... failed to retrieve current ceph "osd" version` | The same startup window (1.21.5, #3432): the controllers start before the operator can reach Ceph | `successfully fetched ceph user` for each claim within about 15 s; claims stay `Bound` |
| `cluster-apps` "Reconciliation in progress" | Gate ran in the seconds after a merge | Re-run the gate |
| cert-manager `ACME client for issuer not initialised` | Logged once while the controller starts (v1.22.0, #3421) | None after startup |
| keda gRPC connection warnings | The operator and metrics server start in parallel (2.21.2, #3415) | Within a minute |
| loki `memberlist fast-join` and `empty ring` errors | Single `loki-0` starting (chart 22.6.0, #3389) | Within a minute |
| `cilium-health status` shows 2/3 reachable, `HTTP to agent ... connection refused` | A result stamped the second another node's agent restarted; `--probe` does not force a new round | Next probe round, about two minutes after the last |
| kavita `[Fatal]` lines during start | Kavita logs each migration at Fatal level and says "This is not an error" | Look for `Running Migrations - complete` |

## What a bump really restarts

Predictions from reading are often wrong here; watch the rollout rather than trusting the forecast.

- **envoy-gateway, even a patch, rolls both proxy Deployments.** The proxies carry a shutdown-manager sidecar that uses the gateway image, so the data plane restarts although the Envoy image is unchanged (#3337). New pods come up before old ones drain; routes stayed up.
- **A Rook patch can re-roll every Ceph daemon, or almost none.** 1.21.x (#3334) restarted each OSD in turn, so the whole replica margin was in use for a few minutes. 1.21.5 (#3432) restarted only the operator, both mgrs, the crash collectors and the exporters: the mon, OSD, MDS and RGW Deployments got the new `rook-version` label but no pod-template change, so their pods kept running. Ceph stayed HEALTH_OK throughout and the operator logged `done reconciling` about 2.5 minutes after the merge. Assume the full roll anyway: keep it clear of backup windows and of any Talos work, then compare pod start times to learn which it was.
- **The CSI line in Rook's release notes may not happen.** Rook 1.21.5 bumped its ceph-csi-operator subchart to 1.1.1 for cephcsi 3.18.2, but that chart still defaults its image tag to `v1.1.0` (upstream `deploy/charts/ceph-csi-operator/values.yaml`). The operator, and with it the built-in cephcsi image (`rook-csi-operator-image-set-configmap` is empty), stayed on 1.1.0 / 3.18.1, and no CSI pod restarted. Read the images actually running, not the notes.
- **app-template chart bumps:** render before and after to know whether pods restart; do not assume either way. 5.3.0 → 5.4.0 (#3333, #3332) rendered as label-only and a pod-UID snapshot before and after confirmed zero restarts across 120 releases; the Helm upgrades took about two minutes. `ipmi-exporter` pins its chart outside Renovate's reach and stays behind.
- **tailscale-operator** (#3296): the operator and every `ts-*` proxy pod restart once; the subnet router was back advertising its routes in under 30 s.
- **flux-operator** (#3321): the FluxInstance moves the controllers a minute or so after the operator itself is ready. Let it finish before merging anything that triggers many Helm upgrades.
- **cni-plugins digest** (#3282, #3411): multus DaemonSet rolls one node at a time, under a minute in total. No pod uses a multus secondary network, but multus is in every pod's CNI path, so the proof is a pod created after the roll getting an IP (the :15 CronJob wave does).
- **coredns chart patch** (#3388): same CoreDNS image, but both pods roll because `checksum/config` hashes a ConfigMap that carries the chart label. Resolution from a pod was uninterrupted.
- **cilium patch** (#3419): agents roll two nodes at a time (chart default `maxUnavailable: 2`), plus operator, hubble-relay and hubble-ui; under a minute, no agent errors. Check `cilium status` and wait one health round before trusting `cilium-health status` (see Gate noise).
- **external-secrets 3.0** (#3428): no stored v1beta1 objects and no ClusterExternalSecrets, so nothing to migrate here. Prove it with a server-side dry-run create against the webhook and a force-sync. It still runs two replicas without leader election.
- **Intel device plugins** (#3259, #3258): operator then GPU plugin, back to back; GPU allocatable never dropped.
- **dragonfly operator** (#3340 CRD, #3339 image): the operator restarts, the dragonfly pods do not.
- **dragonfly image** (#3330, 2.1 → 2.2): replicas roll one by one, then the master fails over (about two minutes). Clients log connection and `BusyLoading` errors for roughly ten seconds and reconnect on their own; errors confined to the failover second are noise.
- **kube-prometheus-stack major** (#3351, 94 → 96): prometheus-operator version unchanged, so no CRD work; only Alertmanager restarted. Compare `appVersion` across the chart versions before worrying about CRDs.
- **loki chart major** (#3341): single `loki-0` restart; three startup errors (WAL replay, empty ring, memberlist fast-join) are normal for one replica. Verify with a fresh query and one over yesterday's data.
- **cloudflared**: new pod registers four tunnel connections before the old one terminates. Test an external hostname with `curl --doh-url https://1.1.1.1/dns-query` so the request really goes through Cloudflare rather than LAN DNS.
- **paperless**: the login page returns 503 for about a minute while migrations run after the pod reports Ready. `mkdir: Permission denied` on `/documents` in the init log is root squash on NFS, not a fault; the paperless user can read the files.
- **NEEDS-FIX-FIRST pattern that worked** (wizarr #3286): fix PR adding the new setting on the old version (ignored there) → merge → verify the app still runs → `gh pr update-branch` on the Renovate PR → wait for CI → merge. Two restarts, each one verified separately.
- **An image that moves to s6-overlay needs `/run` owned by the app user** (romm 5.5, #3318). Upstream notes only said "mount `/run` with exec". Under `runAsUser: 568` with no privilege escalation, a plain emptyDir at `/run` (owned by root) dies in preinit with `/run belongs to uid 0 instead of 568`. Fix: an init container running as the app user creates `run` (mode 0755) inside an emptyDir, and the app mounts that subPath at `/run` (#3356). Expect the same from any image that adopts s6-overlay v3.
- **Test a new image in a throwaway pod before a fix PR** when release notes describe a start-up requirement: same image digest and securityContext, emptyDirs instead of PVCs, a bogus database host, `restartPolicy: Never`. It showed the `/run` failure in seconds without touching the live app. Delete the pod afterwards.
- **Before adding a "generous startup probe", check whether the release has probes at all** (`kubectl get deploy -o jsonpath` on the startupProbe). romm had none, so slow migrations could not trip one. Where probes do exist, remember the HelmRelease `upgrade.remediation: rollback` will roll back mid-migration if the pod is not Ready within the Helm timeout.
- **Size the migration risk from the database, not the release note**: romm's "long migrations" took about one second on 778 ROMs.
- **When the image bump and the config change cannot work apart, put the bump in the fix PR** (recyclarr 9, #3357 superseding #3264). Recyclarr 9 turned a one-shot CLI into a server: the old image cannot run as a Deployment and the new one cannot run as a cronjob, so "fix on main first, then rebase the Renovate PR" has no valid middle state. Leave the Renovate PR open; Renovate closes it itself once main carries the version.
- **recyclarr 9 specifics**: needs `RECYCLARR_API_KEY` (>= 32 chars, 1Password item `recyclarr`); health on port 7983 (`/livez`, `/readyz`); idle memory about 160Mi, so the old 128Mi limit would OOM; schedule is built in (midnight in `TZ`), no cronjob; it picked up the version 8 state on the PVC without complaint. Manual sync: `kubectl -n downloads exec deploy/recyclarr -- recyclarr sync` (`--preview` changes nothing).
- **Check a new 1Password item with a throwaway ExternalSecret before the real one depends on it**: `dataFrom.extract.key: <item>`, wait for Ready, print key names and lengths only, delete it. A wrong item or field name otherwise shows up as a pod that will not start.
- **A gate FAIL right after deleting a test pod is the pod still Terminating.** Delete throwaway pods with `--wait=true`, or re-run the gate.
- **The gate can stall on the client side.** Once `talosctl etcd status` hung for about five minutes and the gate reported `etcd: 0 members`; Prometheus showed no leader change and all API servers up. Before believing an etcd FAIL, run `talosctl -n <node> etcd status` by hand and check `increase(etcd_server_leader_changes_seen_total[30m])`. Wrap the gate in `timeout 240`.
- **A CNPG on-demand Backup CR reports `completed` minutes after pgBackRest finished** (pre-tranga: ran 00:47–00:51Z, CR flipped about 00:57Z). Wait on the CR, but do not read the lag as a stuck backup; `status.stoppedAt` shows the real end.
- **bindery has no shell and no VolSync**: back it up with a VolumeSnapshot named `bindery-pre-renovate-<yyyymmdd-hhmm>` (class `csi-ceph-block`, PVC `bindery`), wait for `readyToUse`, then merge. Migrations are one-way; the log prints `applied migration` per version.
- **Flux kustomization names do not always match the app**: 1password-connect lives in `external-secrets/external-secrets-stores`. Find it by `spec.path`, not by guessing the name. After the bump, prove sync with `kubectl annotate externalsecret <x> force-sync=$(date +%s) --overwrite` and check `status.refreshTime` moved.
- **pocket-id 3 (HOLD, #3347) needs a fix PR first**: `/app/cache` must be writable and executable (we run a read-only root), `PUID`/`PGID` are gone, the first start downloads an upgrade tool from GitHub and answers 503 until done (our liveness probe allows 30 s), and there is no way back except restore. Our data is clean for it: 0 case-duplicate emails, 0 plain-http callbacks, 0 custom claims, 0 API keys, no SMTP.
- **pocket-id 3 rehearsal result (2026-12-12)**: against a copy of the database and a clone of the data volume, the v3 upgrade finished in about 2 s; `/healthz` answered 503 for 3 s then **204** (not 200); 19 users, 18 passkeys, 26 clients kept; issuer and signing key id unchanged. It also needs a writable `/tmp` (FIDO metadata download fails on a read-only root). Fix PR = emptyDir at `/app/cache` and `/tmp`, drop `PUID`/`PGID`, keep `MAXMIND_LICENSE_KEY`.
- **pocket-id 3 done (2026-12-12, #3361 then #3347)**: the live upgrade matched the rehearsal (about 2 s, 0 restarts, counts and signing key id unchanged, no warnings). v3 renames `oidc_clients` to `clients`, and the image has no shell, so check from Postgres and over HTTP, not `kubectl exec`. A login-protected app answering 302 to `/authorize`, which then lands on `/interaction` with 200, is the cheapest end-to-end sign.
- **An on-demand Backup queues behind a scheduled one.** At 03:00 UTC the daily B2 backup of `postgres18-cluster` runs first; an on-demand Backup stays `pending` until it ends (that day the daily took 20 minutes instead of the usual 8). Avoid starting prep in that window, or just wait: a `.backup` WAL file in the plugin log marks the end of the running one.
- **Rehearsing a one-way upgrade on a copy**: `create database <x>_test owner <appuser>`, then `pg_dump --format=custom <db> | pg_restore --dbname=<x>_test` inside the primary (use `--container=postgres`, not `-c postgres`: the safety hook reads `-c` as pg_dump `--clean`); VolumeSnapshot → PVC with `dataSource` for the data volume; throwaway pod with `$(VAR)` env expansion to build the connection string from the app's secret; a busybox sidecar polling the health path gives the probe timeline. The hook blocks `kubectl delete pvc` and `drop database`, so Gavin runs those two clean-ups by hand.
- **sonarr 5 (HOLD, #2819)**: still prerelease-only upstream as of 2026-12-12 (`main` channel is 4.0.20). Check `gh api repos/Sonarr/Sonarr/releases/latest`.
- **plex**: session count needs the Plex token, which is not ours to use. The pod's network send rate in Prometheus (under 0.1 Mbit/s means idle) answers "is anyone streaming". Restart `observability/plex-exporter` afterwards.

## Working notes

- One restart for several PRs on the same app: `flux suspend kustomization <app> -n <ns>`, merge them, `flux resume`, then reconcile. Confirm `spec.suspend` is empty afterwards. Home Assistant's three PRs (#3369, #3418, #3438) went out this way as one ReplicaSet; run `merge-batch.sh` directly while suspended, because `gated-batch.sh` would gate before the resume.
- `gh pr list` returns 30 PRs unless told otherwise. Pass `--limit 200` whenever counting, or the backlog appears to halve.
- Reading `sabnzbd.ini` or similar from Git Bash: `MSYS_NO_PATHCONV=1 kubectl exec ... -- grep <keys> /config/<file>` (grep the keys you need, never cat a file that holds API keys).
- After `flux reconcile kustomization`, a chart bump is not live yet: the HelmRelease upgrades a little later. Check `kubectl get hr <name> -o jsonpath='{.status.history[0].chartVersion}'` (or `flux reconcile helmrelease`) before verifying.
- Check a hostname against the HTTPRoute before testing it with curl; a wrong guess looks like an outage.
- An error seen after an upgrade is not proof the upgrade caused it. Query Loki for the same line before the merge time before blaming the PR (paperless-ai's "does not accept the host name" had been logging for 14 days).
- Fix PRs: work in a `git worktree` off `origin/main`, because the main checkout carries other sessions' changes. The commit hook needs `.claude/.verified` touched in a separate command before the commit. Local `kustomize build` fails on Windows paths; render with `helm template oci://...` and rely on Flate in CI.
- Postgres prep: an on-demand `Backup` (method `plugin`, `pgbackrest.dalibo.com`, `backupType: incr`) takes about five minutes on `postgres18-cluster`; its status lags a few minutes behind the real finish. Give it `target: primary` as the ScheduledBackups do; without it pgBackRest fails with `unable to find primary cluster`.
- **Redact before printing logs.** cloudflared logs request URLs, including Plex's `X-Plex-Token=` query string. Pipe log greps through `sed -E 's/(token|apikey|api_key|key|password)=[^ &"]*/\1=REDACTED/gi'`.
- pelican-dev redirects to `/installer`: its `.env` has said `APP_INSTALLED=false` since 2026-01-24. Not a regression.
- tranga logs a log4net `RollingLogFileAppender` error at every start, including before the 2026-12-22 bump. Not a regression.
- A PR with no CI checks at all (workflow-only changes) is merged by hand with `gh pr merge --squash`; `merge-batch.sh` stops on it.
- OCI-type `HelmRepository` objects never report a Ready condition. An empty status on one is normal, not a failure.
- `talosctl ... ls /opt/cni/bin` from Git Bash needs `MSYS_NO_PATHCONV=1`, or the path is rewritten to a Windows one and the listing comes back empty.
- A wait loop of the form "until everything is on the new version" never ends if one release is a known straggler. Bound it, or exclude the straggler.

- `gh pr update-branch <n>` re-runs CI on a Renovate PR after main was fixed; faster than waiting for Renovate.
- GitHub reports mergeability `UNKNOWN` for every open PR for a while after each merge; `merge-batch.sh` waits it out.
- Renovate closes superseded PRs itself once main carries a pin or a newer version.
- New Renovate PRs appear mid-round. Triage them; do not assume they match a pile already approved.
