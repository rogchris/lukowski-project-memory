#!/usr/bin/env bash
set -euo pipefail

stable=https://dl-cdn.alpinelinux.org/alpine/v3.25/main
upstream_fix=65be0b20fddbd3df668814d2bddc8c95e0c4d570
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

for arch in x86_64 aarch64; do
  curl -fsS --retry 3 "$stable/$arch/APKINDEX.tar.gz" -o "$tmp/$arch.tar.gz"
  tar -xOzf "$tmp/$arch.tar.gz" APKINDEX |
    awk -F: '$0 == "P:sqlite-libs" { found=1; next }
      found && /^V:/ { print $2; found=0 }' > "$tmp/$arch.version"
done

amd64="$(cat "$tmp/x86_64.version")"
arm64="$(cat "$tmp/aarch64.version")"
pattern='^([0-9]+\.[0-9]+\.[0-9]+)-r[0-9]+$'
[[ "$amd64" =~ $pattern && "$arm64" =~ $pattern ]]
printf 'Alpine Stable sqlite-libs: AMD64 %s, ARM64 %s\n' "$amd64" "$arm64"

if [[ "$amd64" != "$arm64" ]]; then
  echo "Awaiting the same official release on both platforms."
  exit 0
fi
version="$amd64"
upstream="${version%-r*}"
if [[ "$(printf '%s\n' 3.55.0 "$upstream" | sort -V | head -n 1)" != 3.55.0 ]]; then
  echo "No qualifying upstream release. Vendor backports require manual provenance review."
  exit 0
fi
if grep -Fq "sqlite-libs=$version'" Dockerfile; then
  echo "This SQLite package is already pinned."
  exit 0
fi

# Check upstream patch ancestry and the source ID published for the official release.
status="$(curl -fsS --retry 3 "https://api.github.com/repos/sqlite/sqlite/compare/$upstream_fix...version-$upstream" |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["status"])')"
[[ "$status" == ahead || "$status" == identical ]]
release="${upstream//./_}"
curl -fsS --retry 3 "https://www.sqlite.org/releaselog/$release.html" -o "$tmp/upstream.html"
source_id="$(grep -oE 'SQLITE_SOURCE_ID: [0-9-]+ [0-9:]+ [a-f0-9]{64}' "$tmp/upstream.html" |
  cut -d' ' -f4)"
[[ "$source_id" =~ ^[a-f0-9]{64}$ ]]
printf 'version=%s\nsource_id=%s\n' "$version" "$source_id" >> "$GITHUB_OUTPUT"
