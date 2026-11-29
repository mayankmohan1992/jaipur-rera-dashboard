#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# publish.sh — push site/ to the branch GitHub Pages serves.
#
# Shared by scripts/refresh.sh and both workflows so that the cache-busting,
# the .nojekyll marker and the credential handling live in one place. The push
# target comes from PUBLISH_URL when set (Actions passes a tokenised URL through
# the environment, never through the workflow file) and otherwise from origin.
#
#   ./scripts/publish.sh
#   PUBLISH_BRANCH=gh-pages PUBLISH_URL=https://… ./scripts/publish.sh
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
BRANCH=${PUBLISH_BRANCH:-gh-pages}
REMOTE=${PUBLISH_URL:-$(git -C "$ROOT" remote get-url origin)}

[ -f "$ROOT/site/index.html" ] || { echo "publish: site/index.html missing" >&2; exit 1; }
[ -f "$ROOT/site/data/meta.json" ] || {
  echo "publish: no payload in site/data — run the pipeline first" >&2
  exit 1
}

stamp=$(date -u +%Y%m%d%H%M)
pub=$(mktemp -d)
trap 'rm -rf "$pub"' EXIT
cp -r "$ROOT/site/." "$pub"/
touch "$pub/.nojekyll"                    # no Jekyll pass, files serve as-is

# Pages caches css/js at the edge for ten minutes, so a deploy can look like a
# no-op. Stamp the asset URLs with the publish time and the cache follows.
sed -i \
  -e "s|href=\"style.css\"|href=\"style.css?v=$stamp\"|" \
  -e "s|src=\"theme.js\"|src=\"theme.js?v=$stamp\"|" \
  -e "s|src=\"app.js\"|src=\"app.js?v=$stamp\"|" \
  "$pub/index.html"
for asset in style.css theme.js app.js; do
  grep -q "$asset?v=$stamp" "$pub/index.html" || {
    echo "publish: asset cache-bust failed for $asset" >&2
    exit 1
  }
done

(
  cd "$pub"
  git init -q
  git config user.name  "${PUBLISH_NAME:-$(git -C "$ROOT" config user.name || echo 'Mayank Mohan')}"
  git config user.email "${PUBLISH_EMAIL:-$(git -C "$ROOT" config user.email || echo 'er.mayankmohan@gmail.com')}"
  # A named remote rather than a URL argument keeps a tokenised URL out of the
  # process list; the copy is removed with $pub on exit.
  git remote add origin "$REMOTE"
  git checkout -q -b "$BRANCH"
  git add -A
  git commit -qm "publish $(date -u +%FT%TZ) from $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
  git push -f origin "HEAD:$BRANCH"
)

echo "published $BRANCH"
