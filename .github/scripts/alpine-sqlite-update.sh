#!/usr/bin/env bash
set -euo pipefail

version="$1"
source_id="$2"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+-r[0-9]+$ ]]
[[ "$source_id" =~ ^[a-f0-9]{64}$ ]]
branch="automation/alpine-sqlite-$version"
repo="$GITHUB_REPOSITORY"

existing="$(gh pr list --repo "$repo" --head "$branch" --state all --json number --jq '.[0].number // empty')"
if [[ -n "$existing" ]]; then
  echo "PR #$existing already covers $version."
  state="$(gh pr view "$existing" --repo "$repo" --json state --jq .state)"
  runs="$(gh run list --repo "$repo" --workflow container-qualification.yml --branch "$branch" \
    --limit 1 --json databaseId --jq '.[0].databaseId // empty')"
  if [[ "$state" == OPEN && -z "$runs" ]]; then
    gh workflow run container-qualification.yml --repo "$repo" --ref "$branch"
  fi
  exit 0
fi

# Pin the signed Stable APK in the shared Python base, covering build and runtime.
VERSION="$version" SOURCE_ID="$source_id" python3 - <<'PY'
import os
import re
from pathlib import Path

path = Path("Dockerfile")
old = path.read_text()
version, source_id = os.environ["VERSION"], os.environ["SOURCE_ID"]
pin = (
    "RUN apk --repositories-file /dev/null "
    "--repository https://dl-cdn.alpinelinux.org/alpine/v3.25/main "
    f"add --no-cache 'sqlite-libs={version}'\n"
    f"# Approved upstream SQLite source ID: {source_id}\n"
)
new, count = re.subn(
    r"(^FROM python:[^\n]+ AS python\n)"
    r"(?:RUN apk --repositories-file [^\n]+sqlite-libs=[^\n]+\n"
    r"# Approved upstream SQLite source ID: [a-f0-9]+\n)?",
    lambda match: match.group(1) + pin,
    old,
    flags=re.M,
)
if count != 1 or new == old:
    raise SystemExit("Cannot update the unique Alpine Python stage")
path.write_text(new)
PY

# Use CLI-backed Git credentials for this checkout only.
gh auth setup-git
if git ls-remote --exit-code origin "refs/heads/$branch" >/dev/null; then
  # A retry can reuse a previously pushed branch only if it matches these inputs.
  git fetch --no-tags origin "refs/heads/$branch"
  expected="$(git hash-object Dockerfile)"
  actual="$(git rev-parse FETCH_HEAD:Dockerfile)"
  [[ "$actual" == "$expected" ]]
else
  git switch -c "$branch"
  git -c user.name='github-actions[bot]' \
      -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
      commit -m "Pin Alpine Stable sqlite-libs $version" -- Dockerfile
  git push origin "HEAD:refs/heads/$branch"
fi
gh pr create --repo "$repo" --draft --base main --head "$branch" \
  --title "Qualify Alpine Stable sqlite-libs $version" \
  --body "Both official Stable indexes list $version. Upstream patch ancestry and source ID $source_id were verified. The dispatched qualification checks the loaded library, tests, recovery, scans and per-platform SBOMs. Review the matching APK source and redistribution material before clearing the container gate. No registry upload is authorized."
gh workflow run container-qualification.yml --repo "$repo" --ref "$branch"
