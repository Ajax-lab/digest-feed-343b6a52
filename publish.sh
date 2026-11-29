#!/usr/bin/env bash
# Publish an episode to the Newsman Daily Digest feed, prune anything older
# than 7 days, commit and push to GitHub Pages.
#
# Usage:
#   ./publish.sh <mp3-path> <title> <description> [date]
#
# date is optional (YYYY-MM-DD, "YYYY-MM-DD HH:MM", or ISO 8601).
# If omitted, the current time in Europe/London is used.
# Re-running with the same title and date replaces the existing episode
# in place (idempotent) and does not create a duplicate. If nothing in
# the working tree changed, no commit is created.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [[ $# -lt 3 ]]; then
  echo "Usage: $0 <mp3-path> <title> <description> [date]" >&2
  exit 2
fi

python3 "$ROOT/publish.py" "$@"

# Stage feed artefacts only; do not accidentally commit scratch files.
git add -A -- episodes.json feed.xml episodes .nojekyll cover.jpg config.json generate_feed.py publish.py publish.sh

# Remove deleted MP3s from the index as well as the working tree (git add -A
# already does this for tracked files).
if git diff --cached --quiet && git diff --quiet; then
  echo "No changes to publish (already up to date)."
  exit 0
fi

# If only unstaged leftovers exist outside our paths, still commit the index.
if git diff --cached --quiet; then
  echo "No staged changes to publish (already up to date)."
  exit 0
fi

git commit -m "Update podcast feed"

# Prefer the already-configured remote; fall back to origin/main.
branch="$(git rev-parse --abbrev-ref HEAD)"
remote="$(git remote 2>/dev/null | head -n1)"
remote="${remote:-origin}"
git push "$remote" "$branch"
echo "Pushed to $remote/$branch"
