#!/usr/bin/env bash
set -euo pipefail
latest="${1:-$(git ls-remote https://github.com/tianxiao996/tianxiao-app.git refs/heads/main | cut -f1)}"
[[ "$latest" =~ ^[0-9a-f]{40}$ ]]
previous=$(tr -d '\r\n' < mirror/.mirror-sync/upstream)
[[ "$previous" =~ ^[0-9a-f]{40}$ ]]
if [[ "$latest" != "$previous" ]]; then
  git init --quiet upstream
  git -C upstream remote add origin https://github.com/tianxiao996/tianxiao-app.git
  git -C upstream config remote.origin.promisor true
  git -C upstream fetch -q --no-tags --filter=blob:none --depth=1 origin "$previous" "$latest"
  python3 -B control/.github/mirror/sync_client.py upstream mirror "$latest"
fi
git -C mirror add -A
tree=$(git -C mirror write-tree)
base=$(git -C mirror rev-parse HEAD)
changed=false
if ! git -C mirror diff --cached --quiet; then changed=true; fi
printf 'source=%s\nbase=%s\ntree=%s\nchanged=%s\n' "$latest" "$base" "$tree" "$changed" >> "$GITHUB_OUTPUT"
printf 'Upstream %s; mirror base %s; tested tree %s; changes %s\n' "$latest" "$base" "$tree" "$changed"
