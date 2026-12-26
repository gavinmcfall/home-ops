# Private Play Lab

Flux adopts the existing raw resources in place. The node device plugin stays in kube-system. Workload, monitor and storage resources live in home. Keep the explicit namespaces. A target namespace override would move the plugin. The pinned device plugin and the Recreate workload must each have a single owner.

## Private prerequisites

The scanner ConfigMap comes from apk-integrity. Its separate download schedule remains suspended. The Android volume holds the installed SDK, dedicated emulator profile and account state, market/metadata.json.gz, market/priority.json, market/apps.json, queue.sqlite, reports and history. Restore the existing volume before starting the workload. Never commit these files. Preserve the original claim and verify the volume identity before every restore. A fresh emulator requires separate license acceptance and interactive sign-in.

The baseline contains the five controls. Dashboard approvals supplement it. The weekly job sees only the published watch list and its staging directory. It stages US free charts for review and checks the first 30 approved US listings. It never changes approvals or installs apps. An operator must independently verify any changed publishers and promote the reviewed source snapshot. Category suggestions cannot stand in for national ranks.

## Operations

Open the private Play Lab host at /catalogue/. Generate a five-minute code in a trusted terminal.

```sh
kubectl -n home exec deploy/android-lab -c android -- python3 /lab/manager.py code
kubectl -n home exec deploy/android-lab -c android -- python3 /lab/manager.py status
kubectl -n home get replicationsource android-lab
kubectl -n home logs deploy/android-lab -c android --tail=12
```

Verify title, publisher and package before approval. Select up to five packages per action. Approval and installation require separate confirmations. Pause stops the next job. Resolve ambiguous listings and low space before resuming. Never accept payment, sign in to test apps or infer compatibility from marker absence. Inspect Versions to compare evidence and scanner revisions.

## Unattended catalogue pass

Run `python3 /lab/manager.py start-catalogue` once inside the Android container after the operator authorizes the current catalogue. This freezes the remaining package IDs and listing identities in queue.sqlite. Later catalogue changes and prior jobs stay outside this pass. No PC process is required. The same Pause and Resume controls govern manual and automatic work. Pause takes effect before the next install. Check the dashboard counter and Needs attention filter for exceptions.

The worker checks current US Play title, developer, identifier and zero price, then looks for a package association or Play link on the listed publisher site over HTTPS. This checks listing consistency and does not authenticate the publisher's legal identity. Only a stable matching on-device listing gets an install tap. Each install appears on the signed-in account. Keep the emulator idle. App-specific skips advance the queue. An account prompt, interrupted install, low storage or archive failure can stop the pass for review. Play lookup outages trigger a 15-minute delay. A finished pass can include deferred apps.

Inspect per-package outcomes, publisher links, timestamps and job IDs in the campaign table. The queue and reports persist on the state claim. Restore them together to avoid reprocessing earlier installs.

## Evidence retention

Only new successful queue installs qualify for automatic removal. Leave the emulator idle. The worker checks Play provenance, job timing, Android launch flags, current APK hashes and SDK 35 signatures. Baseline controls, system apps, used apps and partial scans stay installed. A verification failure pauses further installs. Check the archive and device before resuming.

The private /state/evidence.sqlite database contains builds, artifacts, permissions, matches and removals. Each build includes the original report, listing snapshot, SDK levels and certificate fingerprint. APK files are temporary. Requested permissions do not imply grants. Static findings cannot establish runtime enforcement. The worker verifies a copy on a second Ceph claim at /archive/evidence.sqlite before removal. Both claims share the same cluster. Keep the scheduled backup of /state.

For authorized historical jobs, pause the idle queue and run `python3 /lab/evidence.py preview` in the android container. Review the candidates and snapshot the volume first. Use `python3 /lab/evidence.py cleanup PACKAGE` for one candidate or omit PACKAGE for all eligible jobs. Removal deletes local app data.

Check Prometheus for playlab_last_success_seconds, playlab_available_bytes, playlab_paused and playlab_oldest_request_seconds. Backups use the existing Kopia repository. Confirm lastSyncTime advances. Test a restored clone read-only under deny-all network policy, without mounting KVM or booting Android. Verify SQLite integrity, the evidence files, the SDK and the emulator disk.

## Rollback

Suspend the android-lab reconciliation in home. Pause jobs and scale the deployment to zero. Preserve the claim and snapshot it. Revert the change in Git, inspect the Flux diff and resume after checking the PVC and device plugin. If the disk itself is damaged, restore into a different claim, verify in isolation and point the stopped workload at the verified claim. Never run two copies of the signed-in profile.
