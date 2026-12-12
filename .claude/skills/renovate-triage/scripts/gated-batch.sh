#!/bin/bash
# Merge one batch with merge-batch.sh, wait for Flux to reconcile, then run the
# cluster gate until it passes or the retries run out.
#
# The gate is retried because the first minutes after a merge are noisy
# (reconcile wave, pods rolling, readiness delays). A gate that is still not
# ALL-PASS after the last try is a real stop: read its FAIL lines.
#
# Usage:
#   gated-batch.sh [--allow-backups] <pr-number> [<pr-number> ...]
#
# Environment:
#   SETTLE   seconds to wait after the merges before the first gate (default 75)
#   TRIES    gate attempts (default 8)
#   PAUSE    seconds between gate attempts (default 30)
#
# Exit status: 0 batch merged and gate ALL-PASS; 1 batch stopped early;
#              3 batch merged but the gate never passed.
#
# Run from the repository root.

set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
GATE_ARGS=()
PRS=()
for arg in "$@"; do
    case "$arg" in
        --allow-backups) GATE_ARGS+=("$arg") ;;
        -h | --help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) PRS+=("$arg") ;;
    esac
done

bash "$HERE/merge-batch.sh" "${PRS[@]}" || exit 1

sleep "${SETTLE:-75}"
TRIES="${TRIES:-8}"
for i in $(seq 1 "$TRIES"); do
    OUT="$(bash scripts/cluster-gate.sh "${GATE_ARGS[@]}" 2>&1)"
    if echo "$OUT" | grep -q 'VERDICT: ALL-PASS'; then
        echo "== gate ALL-PASS (attempt $i) $(date -u +%H:%M:%SZ)"
        exit 0
    fi
    echo "-- gate attempt $i not passing:"
    echo "$OUT" | grep '^FAIL' | cut -c1-400 | sed 's/^/   /'
    [ "$i" -lt "$TRIES" ] && sleep "${PAUSE:-30}"
done
echo "== gate NOT-HEALTHY after $TRIES attempts"
exit 3
