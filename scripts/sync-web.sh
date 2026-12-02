#!/usr/bin/env bash
# Copy the shared web game (repo root) into the native apps so the copies never drift.
#
#   scripts/sync-web.sh          copy root web files -> ios/MasalaMayhem/web
#   scripts/sync-web.sh --check  exit 1 if the iOS copy differs from the root (for CI / pre-commit)
#
# Android does not need this: android/app/build.gradle.kts copies the same files into the
# APK's assets on every build (task :app:syncWebAssets), so there is no Android copy to commit.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FILES=(index.html game.js levels.js style.css favicon.svg)
TARGETS=("$ROOT/ios/MasalaMayhem/web")

if [[ "${1:-}" == "--check" ]]; then
  status=0
  for t in "${TARGETS[@]}"; do
    for f in "${FILES[@]}"; do
      if ! cmp -s "$ROOT/$f" "$t/$f"; then echo "out of date: ${t#$ROOT/}/$f"; status=1; fi
    done
  done
  [[ $status -eq 0 ]] && echo "web copies are in sync"
  exit $status
fi

for t in "${TARGETS[@]}"; do
  mkdir -p "$t"
  for f in "${FILES[@]}"; do cp "$ROOT/$f" "$t/$f"; done
  echo "synced ${#FILES[@]} files -> ${t#$ROOT/}"
done
echo "Android picks up the root files automatically at build time."
