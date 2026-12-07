#!/usr/bin/env bash
# Open a GitHub issue when a scheduled run fails or looks wrong. If an alert issue for the
# same job is already open, add a comment to it instead of opening another one.
set -euo pipefail
job="$1"
log="${2:-run.log}"
run_url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
title="Collector alert: $job"
tail_log=$(tail -n 40 "$log" 2>/dev/null || echo "(no log: the job failed before the collector ran)")
body=$(printf '`%s` failed or collected far less than usual.\n\nRun: %s\n\n```\n%s\n```\n' \
  "$job" "$run_url" "$tail_log")

gh label create collector-alert --color B60205 \
  --description "A scheduled collection failed" --force >/dev/null
existing=$(gh issue list --label collector-alert --state open --json number,title \
  --jq "map(select(.title == \"$title\")) | .[0].number // empty")
if [ -n "$existing" ]; then
  gh issue comment "$existing" --body "$body"
else
  gh issue create --title "$title" --label collector-alert --body "$body"
fi
