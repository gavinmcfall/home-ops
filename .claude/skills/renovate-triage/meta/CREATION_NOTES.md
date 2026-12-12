# Creation notes

Rewrite this file when the skill is next maintained; do not append.

- **What helped:** the session journal held the whole process, including the user's exact approvals per pile. Without it the skill would have been generic advice.
- **What was awkward:** the journal lines are single very long lines, so search tools omit them; reading by line range was the only way in.
- **Deliberate choices:** the skill lives in the repo (`.claude/skills/`) because it depends on `scripts/cluster-gate.sh` and repo paths. Traps live in `references/traps.md` so that a round can extend them without touching the procedure.
- **Not yet tested with a subagent on real work.** `merge-batch.sh` was exercised with `--dry-run` only. The first real round is the test; expect to adjust pile rules, batch size and the reading questions.
- **For skill-builder:** a "first real use is the test" path would suit skills built immediately before the work they encode.
