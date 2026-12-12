#!/bin/bash
# Merge a batch of pull requests one after another (squash), stopping at the
# first one that is not safe to merge.
#
# For each PR, in the order given:
#   - waits while GitHub reports mergeability UNKNOWN (it does for a while
#     after every merge to main)
#   - skips it if it is already merged or closed
#   - stops the whole batch if it is CONFLICTING or its checks are not all green
#   - squash-merges it
#
# It does not run the cluster gate. Run scripts/cluster-gate.sh after the batch.
#
# Usage:
#   merge-batch.sh [--dry-run] <pr-number> [<pr-number> ...]
#
# Exit status: 0 if every PR was merged or skipped, 1 if the batch stopped early.
#
# Needs: gh, authenticated, run from inside the repository.

set -uo pipefail

DRY=0
PRS=()
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY=1 ;;
        -h | --help) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *[!0-9]* | '') echo "not a PR number: $arg" >&2; exit 2 ;;
        *) PRS+=("$arg") ;;
    esac
done
if [ "${#PRS[@]}" -eq 0 ]; then
    echo "usage: merge-batch.sh [--dry-run] <pr-number> [<pr-number> ...]" >&2
    exit 2
fi

MERGED=()
SKIPPED=()
summary() {
    echo "== merged: ${MERGED[*]:-none}"
    echo "== skipped: ${SKIPPED[*]:-none}"
}
stop() {
    echo "STOP  #$1 -> $2"
    summary
    exit 1
}

for pr in "${PRS[@]}"; do
    STATE='' MERGEABLE='' TITLE=''
    for _ in $(seq 1 24); do
        INFO="$(gh pr view "$pr" --json state,mergeable,title --jq '[.state, .mergeable, .title] | @tsv')" \
            || stop "$pr" "gh pr view failed"
        IFS=$'\t' read -r STATE MERGEABLE TITLE <<<"$INFO"
        [ "$STATE" != OPEN ] && break
        [ "$MERGEABLE" != UNKNOWN ] && break
        sleep 5
    done

    if [ "$STATE" != OPEN ]; then
        echo "SKIP  #$pr already $STATE: $TITLE"
        SKIPPED+=("$pr")
        continue
    fi
    [ "$MERGEABLE" = MERGEABLE ] || stop "$pr" "mergeable=$MERGEABLE: $TITLE"

    CHECKS="$(gh pr checks "$pr" 2>&1)"
    RC=$?
    if [ "$RC" -ne 0 ]; then
        echo "$CHECKS" | grep -vE '\b(pass|skipping)\b' | sed 's/^/      /'
        stop "$pr" "checks not green (gh pr checks exit $RC): $TITLE"
    fi

    if [ "$DRY" = 1 ]; then
        echo "WOULD #$pr $TITLE"
        MERGED+=("$pr")
        continue
    fi
    gh pr merge "$pr" --squash || stop "$pr" "merge failed: $TITLE"
    echo "MERGED #$pr $TITLE"
    MERGED+=("$pr")
done

summary
