#!/usr/bin/env bash
# Commit whatever the collector wrote under data/ and push it (git-scraping pattern).
set -euo pipefail
msg="$1"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add data
if git diff --cached --quiet; then
  echo "no data changes to commit"
  exit 0
fi
git commit -q -m "$msg"
# Lets the workflow redeploy the site only when there is new data.
if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "committed=true" >> "$GITHUB_OUTPUT"; fi
for attempt in 1 2 3; do
  if git push -q; then exit 0; fi
  echo "push rejected (attempt $attempt); rebasing on the remote"
  git pull --rebase -q
done
git push
